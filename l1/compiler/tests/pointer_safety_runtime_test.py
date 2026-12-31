#!/usr/bin/env python3
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz

"""Native and interface regressions for raw contracts and optional construction."""

from pathlib import Path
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


def main() -> int:
    """Check real L1 library programs, raw API markers and imported contracts."""
    compiler = stage1_compiler()
    cc = real_c_compiler()
    native = native_driver_args(compiler, cc)
    for mode in ([], ["--check-basic"], ["--unchecked"]):
        for fixture in ("optional_unwrap_cast/nested_optional", "linear_map/raw_map"):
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
        for imports in ([], ["-I", str(interfaces)]):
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
        invoke(compiler, ["--gen", "--no-managed-stdlib", "-I", str(interfaces), str(good)])
        for mode in ([], ["--check-basic"], ["--unchecked"]):
            for key, value, capacity in (
                (-1, 1, 1), (1, -1, 1), (2147483647, 0, 1), (2147483639, 1, 1),
                (1, 1, -1), (1, 1, 2147483647),
            ):
                invalid = root / "invalid.l1"
                invalid.write_text(
                    f"module invalid; import std.linear_map; func main() {{ lm_create({key}, {value}, {capacity}); }}",
                    encoding="utf-8",
                )
                result = invoke(compiler, ["--run", "--c-compiler", cc, *native, *mode, str(invalid)], None)
                assert result.returncode != 0 and "linear map:" in result.stderr, result.stderr
    print("pointer_safety_runtime_test: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
