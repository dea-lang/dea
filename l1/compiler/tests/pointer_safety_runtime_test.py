#!/usr/bin/env python3
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz

"""Native and interface regressions for raw contracts and optional construction."""

from pathlib import Path
import os
import subprocess
import tempfile

from l1c_build_run_multi_cu_test import real_c_compiler, stage1_compiler
from support.driver_inputs import native_driver_args


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"


def invoke(compiler: Path, args: list[str], expected: int | None = 0) -> subprocess.CompletedProcess[str]:
    """Invoke the selected compiler and require its expected status.

    Args:
        compiler: Selected canonical compiler.
        args: Complete invocation arguments.
        expected: Required status, or None to inspect a failing runtime.

    Returns:
        Captured compiler and child output.
    """
    result = subprocess.run([str(compiler), *args], capture_output=True, text=True, check=False)
    if expected is not None:
        assert result.returncode == expected, result.stdout + result.stderr
    return result


def check_separate_wrapper_identities(compiler: Path, cc: str, root: Path, interfaces: Path,
                                      empty_sources: Path) -> None:
    """Consume case-distinct wrappers and nested callbacks using only provider artifacts.

    Args:
        compiler: Selected canonical compiler.
        cc: Explicit host compiler.
        root: Private provider and client source directory.
        interfaces: Verified bundled semantic interfaces.
        empty_sources: Empty directory excluding bundled source fallback.
    """
    provider = root / "guards.l1"
    provider.write_text("""module guards;
export Box, BOX, A, B, make_a, make_b, Binary, Higher, provide, apply;
struct Box { text: string; }
struct BOX { text: string; }
type A = Box?;
type B = BOX?;
func make_a() -> A? { return Box("lower"); }
func make_b() -> B? { return BOX("upper"); }
type Binary = func(int, int) -> int;
type Higher = func(func(int) -> int) -> int;
func add(x: int, y: int) -> int { return x + y; }
func provide() -> Binary { return add; }
func apply(op: func(int) -> int) -> int { return op(41); }
""", encoding="utf-8")
    compile_args = ["--compile", "--c-compiler", cc, "--no-managed-stdlib", "--sys-root", str(empty_sources),
                    "--runtime-include", str(compiler.parent.parent / "include"), "-I", str(interfaces)]
    client = root / "guard_client.l1"
    client.write_text("""module guard_client;
import guards;
func lower(value: A?) -> string? { let original = value?; let box = original?; return box.text; }
func upper(value: B?) -> string? { let original = value?; let box = original?; return box.text; }
func inc(x: int) -> int { return x + 1; }
func main() -> int {
    let a = lower(make_a());
    let b = upper(make_b());
    if (a == null || b == null) return 1;
    if ((a as string) != "lower" || (b as string) != "upper") return 2;
    let binary: Binary = provide();
    let higher: Higher = apply;
    if (binary(19, 23) != 42 || higher(inc) != 42) return 3;
    return 0;
}
""", encoding="utf-8")
    client_args = [*compile_args, "-I", str(root), "-o", str(root / "guard_client.o"), str(client)]
    # Compile-only must reject a missing interface even while provider source is available.
    missing = invoke(compiler, client_args, 1)
    assert "[DRV-0074]" in missing.stderr and "'guards'" in missing.stderr, missing.stderr
    assert not (root / "guard_client.o").exists()
    invoke(compiler, [*compile_args, "-o", str(root / "guards.o"), str(provider)])
    provider.unlink()
    invoke(compiler, client_args)
    executable = root / ("guard-program.exe" if os.name == "nt" else "guard-program")
    invoke(compiler, ["--link", "--c-compiler", cc, "--runtime-lib", str(compiler.parent.parent / "lib"),
                      "--runtime-include", str(compiler.parent.parent / "include"), "--no-auto-prepare",
                      "-I", str(interfaces), "-I", str(root), str(root / "guards.o"),
                      str(root / "guard_client.o"), "-o", str(executable)])
    result = subprocess.run([str(executable)], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stdout + result.stderr


def main() -> int:
    """Check real L1 library programs, raw API markers and imported contracts."""
    compiler = stage1_compiler()
    cc = real_c_compiler()
    native = native_driver_args(compiler, cc)
    # Direct, aliased and nested uses must all request the same typedef once.
    callable_args = ["--gen", str(FIXTURES / "callable_identities/main.l1")]
    generated = invoke(compiler, callable_args).stdout
    assert generated == invoke(compiler, callable_args).stdout
    for key in ("fn_1_3_int_3_int", "fn_2_3_int_3_int_3_int", "fn_1_3_int_16_fn_1_3_int_3_int"):
        assert generated.count(f"(*dea_func_{key})(") == 1, key
    for mode in ([], ["--check-basic"], ["--unchecked"]):
        for fixture in ("optional_unwrap_cast/nested_optional", "optional_unwrap_cast/implicit_nested",
                        "optional_unwrap_cast/nested_layout", "optional_unwrap_cast/static_nested",
                        "optional_unwrap_cast/case_guards", "callable_identities/main", "linear_map/raw_map"):
            invoke(compiler, ["--run", "--c-compiler", cc, *native, *mode, str(FIXTURES / f"{fixture}.l1")])
    with tempfile.TemporaryDirectory(prefix="l1-pointer-safety-") as temporary:
        root = Path(temporary)
        bad = root / "bad.l1"
        bad.write_text("""module bad;
import std.string as strings;
import sys.rt as rt;
import sys.hash as hash;
func bad(p: byte*) {
    strings::bytes_to_s(p, 32);
    rt::rt_string_from_byte_array(p, 1);
    hash::rt_hash_data(p, 1);
    let cb = strings::bytes_to_s;
    cb(p, 1);
    let raw = rt::rt_string_from_byte_array;
    raw(p, 1);
    let digest = hash::rt_hash_data;
    digest(p, 1);
}
""", encoding="utf-8")
        interfaces = compiler.parent.parent / "interfaces"
        empty_sources = root / "empty-sources"
        empty_sources.mkdir()
        empty_interfaces = root / "empty-interfaces"
        empty_interfaces.mkdir()
        check_separate_wrapper_identities(compiler, cc, root, interfaces, empty_sources)
        interface_args = ["-I", str(interfaces), "--sys-root", str(empty_sources)]
        for imports in ([], interface_args):
            for mode in (("--gen",) if imports else ("--check", "--gen")):
                result = invoke(compiler, [mode, "--no-managed-stdlib", *imports, str(bad)], 1)
                assert result.stderr.count("[TYP-0782]") == 6, result.stderr
                assert not result.stdout, result.stdout
            mismatch = root / "mismatch.l1"
            mismatch.write_text("""module mismatch;
import std.string;
func main() { let cb: func(byte*, int) -> string = bytes_to_s; }
""", encoding="utf-8")
            result = invoke(compiler, ["--gen", "--no-managed-stdlib", *imports, str(mismatch)], 1)
            assert "[TYP-0780]" in result.stderr, result.stderr
            assert not result.stdout, result.stdout
        good = root / "good.l1"
        good.write_text("""module good;
import std.string;
import sys.rt;
import sys.hash;
import std.assert;
unsafe func read(p: byte*) -> string { return rt_string_from_byte_array(p, 1); }
func main() -> int {
    let p = new byte('A');
    let other = new byte('B');
    unsafe {
        let cb: unsafe func(byte*, int) -> string = bytes_to_s;
        assert(cb(p, 1) == "A" && read(p) == "A", "raw conversions");
        assert(cb(p, 0) == "" && rt_string_from_byte_array(p, 0) == "", "empty raw conversions");
        assert(rt_hash_data(p, 0) == rt_hash_data(other, 0), "empty data hash");
    }
    drop other;
    drop p;
    return 0;
}
""", encoding="utf-8")
        invoke(compiler, ["--run", "--c-compiler", cc, *native, str(good)])
        invoke(compiler, ["--gen", "--no-managed-stdlib", *interface_args, str(good)])
        for client in (bad, mismatch, good):
            result = invoke(compiler, ["--gen", "--no-managed-stdlib", "--sys-root", str(empty_sources),
                                       "-I", str(empty_interfaces), str(client)], 1)
            assert "[DRV-0010]" in result.stderr and "[TYP-078" not in result.stderr, result.stderr
            assert not result.stdout, result.stdout
        for mode in ([], ["--check-basic"], ["--unchecked"]):
            for key, value, capacity in (
                (-1, 1, 1), (1, -1, 1), (2147483647, 0, 1), (2147483639, 1, 1),
                (1, 1, -1), (1, 1, 2147483647),
                ("2147483647 - sizeof(LinearMapEntryBase) - 1", 1, 1),
                ("2147483647 - sizeof(LinearMapEntryBase)", 0, 1),
            ):
                invalid = root / "invalid.l1"
                invalid.write_text(
                    f"module invalid; import std.linear_map; func main() {{ lm_create({key}, {value}, {capacity}); }}",
                    encoding="utf-8",
                )
                result = invoke(compiler, ["--run", "--c-compiler", cc, *native, *mode, str(invalid)], None)
                assert result.returncode != 0 and "linear map:" in result.stderr, result.stderr
                if isinstance(key, str):
                    expected = "aligned entry size overflow" if key.endswith(" - 1") else "entry size overflow"
                    assert expected in result.stderr, result.stderr
    print("pointer_safety_runtime_test: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
