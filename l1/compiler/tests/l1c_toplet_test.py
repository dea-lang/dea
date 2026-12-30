#!/usr/bin/env python3
#
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz
#

"""Stage 1 regressions for top-level let behavior."""

from __future__ import annotations

import os
from pathlib import Path
from support.compiler_subject import selected_compiler
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap

from support.driver_inputs import native_driver_args

REPO_ROOT = Path(__file__).resolve().parents[3]
L1_ROOT = REPO_ROOT / "l1"
TRACE_CHECKER = L1_ROOT / "compiler" / "scripts" / "check_trace_log.py"
_ARC_LINE_RE = re.compile(r"^\[l0\]\[arc\] (.+)$")
_KV_RE = re.compile(r"(\w+)=(\S+)")


class TopletFailure(RuntimeError):
    """Raised when one Stage 1 toplet regression fails."""


def resolve_tool(base: Path) -> Path:
    """Return a host-compatible launcher path for one tool base path."""

    if os.name == "nt":
        for candidate in (base.with_suffix(".cmd"), base.with_suffix(".exe"), base):
            if candidate.is_file():
                return candidate
        return base.with_suffix(".cmd")
    return base


def read_text(path: Path) -> str:
    """Read one text file with replacement for invalid bytes."""

    return path.read_text(encoding="utf-8", errors="replace")


def stage1_compiler() -> Path:
    """Return the repo-local Stage 1 compiler path."""

    build_dir = Path(os.environ.get("L1_BUILD_DIR", "build/dea"))
    if not build_dir.is_absolute():
        build_dir = L1_ROOT / build_dir
    return resolve_tool(selected_compiler(build_dir / "bin" / "l1c"))


def parse_arc_lines(stderr: str) -> list[dict[str, str]]:
    """Extract structured ARC events from trace stderr."""

    results: list[dict[str, str]] = []
    for line in stderr.splitlines():
        match = _ARC_LINE_RE.match(line)
        if match is None:
            continue
        results.append(dict(_KV_RE.findall(match.group(1))))
    return results


def fail(message: str, artifact_dir: Path) -> None:
    """Abort the test and keep artifacts."""

    raise TopletFailure(f"{message}\nartifacts={artifact_dir}")


def assert_true(condition: bool, message: str, artifact_dir: Path) -> None:
    """Abort with artifacts when `condition` is false."""

    if not condition:
        fail(message, artifact_dir)


def write_case_source(artifact_dir: Path, case_name: str, source: str) -> Path:
    """Write one temporary L1 source file for one regression case."""

    case_dir = artifact_dir / case_name
    case_dir.mkdir(parents=True, exist_ok=True)
    source_path = case_dir / "main.l1"
    source_path.write_text(textwrap.dedent(source).lstrip(), encoding="utf-8")
    return source_path


def run_compiler(
    case_name: str,
    source: str,
    artifact_dir: Path,
    *args: str,
) -> tuple[int, str, str]:
    """Run the Stage 1 compiler for one temporary case."""

    compiler = stage1_compiler()
    assert_true(compiler.is_file(), f"missing repo-local Stage 1 compiler: {compiler}", artifact_dir)

    source_path = write_case_source(artifact_dir, case_name, source)
    stdout_path = artifact_dir / f"{case_name}.stdout.log"
    stderr_path = artifact_dir / f"{case_name}.stderr.log"

    run_result = subprocess.run(
        [str(compiler), *(native_driver_args(compiler) if "--run" in args else []),
         *args, str(source_path)],
        cwd=REPO_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    stdout_path.write_bytes(run_result.stdout if run_result.stdout is not None else b"")
    stderr_path.write_bytes(run_result.stderr if run_result.stderr is not None else b"")
    return run_result.returncode, read_text(stdout_path), read_text(stderr_path)


def run_ok(case_name: str, expected_rc: int, source: str, artifact_dir: Path) -> None:
    """Run one success case and assert the program exit code."""

    actual_rc, _stdout, stderr = run_compiler(case_name, source, artifact_dir, "--run")
    if actual_rc != expected_rc:
        fail(f"{case_name} expected exit code {expected_rc}, got {actual_rc}\nstderr={stderr}", artifact_dir)


def run_check_error(case_name: str, expected_code: str, source: str, artifact_dir: Path) -> None:
    """Run one type-checking failure case and assert the diagnostic code."""

    actual_rc, _stdout, stderr = run_compiler(case_name, source, artifact_dir, "--check")
    if actual_rc == 0:
        fail(f"{case_name} expected check failure with {expected_code}", artifact_dir)
    if expected_code not in stderr:
        fail(f"{case_name} missing expected diagnostic {expected_code}\nstderr={stderr}", artifact_dir)


def run_gen(case_name: str, source: str, artifact_dir: Path) -> str:
    """Generate C for one case and return the output."""

    actual_rc, stdout, stderr = run_compiler(case_name, source, artifact_dir, "--gen")
    if actual_rc != 0:
        fail(f"{case_name} expected code generation success\nstderr={stderr}", artifact_dir)
    return stdout


def run_trace_ok(case_name: str, expected_rc: int, source: str, artifact_dir: Path) -> list[dict[str, str]]:
    """Run one traced success case and assert leak-free ARC output."""

    source_path = write_case_source(artifact_dir, case_name, source)
    stdout_path = artifact_dir / f"{case_name}.stdout.log"
    stderr_path = artifact_dir / f"{case_name}.stderr.log"
    report_path = artifact_dir / f"{case_name}.trace_report.txt"
    compiler = stage1_compiler()

    run_result = subprocess.run(
        [str(compiler), *native_driver_args(compiler),
         "--run", "--trace-memory", "--trace-arc", str(source_path)],
        cwd=REPO_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    stdout_path.write_bytes(run_result.stdout if run_result.stdout is not None else b"")
    stderr_path.write_bytes(run_result.stderr if run_result.stderr is not None else b"")
    if run_result.returncode != expected_rc:
        fail(f"{case_name} expected traced exit code {expected_rc}, got {run_result.returncode}", artifact_dir)

    with report_path.open("w", encoding="utf-8") as report_file:
        analyzer_result = subprocess.run(
            [sys.executable, str(TRACE_CHECKER), "--triage", str(stderr_path)],
            cwd=REPO_ROOT,
            stdout=report_file,
            stderr=subprocess.STDOUT,
            check=False,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

    report_text = read_text(report_path)
    if analyzer_result.returncode != 0:
        fail(f"{case_name} trace triage failed (analyzer_rc={analyzer_result.returncode})", artifact_dir)
    assert_true("errors=0" in report_text, f"{case_name} trace report recorded errors", artifact_dir)
    assert_true("leaked_object_ptrs=0" in report_text, f"{case_name} trace report recorded object leaks", artifact_dir)
    assert_true("leaked_string_ptrs=0" in report_text, f"{case_name} trace report recorded string leaks", artifact_dir)
    return parse_arc_lines(read_text(stderr_path))


def test_execute_toplet_case_extended(artifact_dir: Path) -> None:
    """End-to-end integration test containing valid floating-point cases, unsigned comparisons, and a warning-checked out-of-bounds arm."""
    run_ok(
        "execute_toplet_case_extended",
        3,
        """
        module main;

        func check_float(f: float) -> int {
            case (f) {
                1.0 => { return 1; }
                -2.5 => { return 2; }
                _ => { return 3; }
            }
        }

        func check_uint(u: uint) -> int {
            case (u) {
                0 => { return 0; }
                -1 => { return 1; }
                _ => { return 2; }
            }
        }

        func check_ulong(u: ulong) -> int {
            case (u) {
                -4294967296 => { return 1; }
                _ => { return 2; }
            }
        }

        func main() -> int {
            let rc1 = check_float(-2.5f); // 2
            let rc2 = check_uint(4294967295); // 2
            let rc3 = check_ulong(18446744069414584320); // 2
            return rc1 + rc2 + rc3 - 3; // 2 + 2 + 2 - 3 = 3
        }
        """,
        artifact_dir,
    )


def test_reject_toplet_case_real_integer_arm(artifact_dir: Path) -> None:
    """A real scrutinee must follow existing real equality and reject integer arm literals."""
    run_check_error(
        "reject_toplet_case_real_integer_arm",
        "TYP-0107",
        """
        module main;

        func check_double(d: double) -> int {
            case (d) {
                1 => { return 1; }
                _ => { return 2; }
            }
        }

        func main() -> int {
            return check_double(1.0);
        }
        """,
        artifact_dir,
    )


def test_generate_toplet_case_always_false_unsigned(artifact_dir: Path) -> None:
    """Always-false unsigned case arms must not lower as wrapping C labels or comparisons."""
    c_code = run_gen(
        "generate_toplet_case_always_false_unsigned",
        """
        module main;

        func check_uint(u: uint) -> int {
            case (u) {
                -1 => { return 1; }
                _ => { return 2; }
            }
        }

        func check_ulong(u: ulong) -> int {
            case (u) {
                -4294967296 => { return 3; }
                _ => { return 4; }
            }
        }

        func main() -> int {
            return check_uint(0) + check_ulong(0);
        }
        """,
        artifact_dir,
    )
    assert_true("case -1" not in c_code, "always-false uint arm must not lower as a switch label", artifact_dir)
    assert_true(
        "_scrutinee == -4294967296" not in c_code,
        "always-false ulong arm must not compare against a negative literal",
        artifact_dir,
    )
    assert_true("if (false)" not in c_code, "impossible unsigned arms must be omitted", artifact_dir)
    assert_true("return 2;" in c_code and "return 4;" in c_code, "both fallbacks must survive", artifact_dir)


def test_execute_toplet_primitives(artifact_dir: Path) -> None:
    """Mirror Stage 1 primitive top-level execution coverage."""

    run_ok(
        "execute_toplet_primitives",
        42,
        """
        module main;

        let result: int = 42;

        func main() -> int {
            return result;
        }
        """,
        artifact_dir,
    )


def test_execute_const_referenced_array_bound(artifact_dir: Path) -> None:
    """Scalar const references must lower before use as resolved array bounds."""

    source = """
        module main;

        const Z: ulong = 25;
        const I: int = Z as int;
        const J: int = (I + 5) / 3;
        const messages: string[I] = ["hello"];

        func classify(value: int) -> int {
            case (value) {
                I => { return 1; }
                J => { return 2; }
                _ => { return 0; }
            }
        }

        func main() -> int {
            return len(messages) - I + classify(J) - 2;
        }
    """
    run_ok(
        "execute_const_referenced_array_bound",
        0,
        source,
        artifact_dir,
    )
    c_code = run_gen("generate_const_referenced_array_bound", source, artifact_dir)
    assert_true("_rt_cast_dea_int_from_unsigned" not in c_code,
        "const cast must fold instead of using a runtime checked-cast helper", artifact_dir)
    assert_true("const dea_int __deaM4mainN1J = 10;" in c_code,
        "folded arithmetic const should lower to a static literal", artifact_dir)
    assert_true("const __deaA25_c __deaM4mainN8messages = {.data = {DEA_STRING_CONST(" in c_code,
        "const array should lower to a file-scope brace initializer", artifact_dir)


def test_execute_toplet_mutation(artifact_dir: Path) -> None:
    """Mirror Stage 1 mutable top-level execution coverage."""

    run_ok(
        "execute_toplet_mutation",
        3,
        """
        module main;

        let counter: int = 0;

        func increment() -> void {
            counter = counter + 1;
        }

        func main() -> int {
            increment();
            increment();
            increment();
            return counter;
        }
        """,
        artifact_dir,
    )


def test_execute_toplet_struct(artifact_dir: Path) -> None:
    """Mirror Stage 1 struct top-level execution coverage."""

    run_ok(
        "execute_toplet_struct",
        30,
        """
        module main;

        struct Point {
            x: int;
            y: int;
        }

        let position = Point(10, 20);

        func main() -> int {
            return position.x + position.y;
        }
        """,
        artifact_dir,
    )


def test_execute_toplet_nested_struct(artifact_dir: Path) -> None:
    """Mirror Stage 1 nested-struct top-level execution coverage."""

    run_ok(
        "execute_toplet_nested_struct",
        30,
        """
        module main;

        struct Point {
            x: int;
            y: int;
        }

        struct Rectangle {
            top_left: Point;
            bottom_right: Point;
        }

        let rect = Rectangle(Point(0, 0), Point(10, 20));

        func main() -> int {
            return rect.bottom_right.x + rect.bottom_right.y;
        }
        """,
        artifact_dir,
    )


def test_execute_toplet_intrinsic_initializers(artifact_dir: Path) -> None:
    """Top-level deferred initializers must carry intrinsic metadata into code generation."""

    run_ok(
        "execute_toplet_intrinsic_initializers",
        0,
        """
        module main;

        struct Point {
            x: int;
            y: int;
        }

        enum Color {
            Red;
            Blue;
        }

        let arr: int[3] = [1, 2, 3];
        let chosen: Color = Red;
        let string_len: int = len("abc");
        let arr_len: int = len(arr);
        let string_size: int = sizeof("abc");
        let point_size: int = sizeof(Point);
        let red_ord: int = ord(Red);
        let chosen_is_red: bool = is(chosen, Red);

        func main() -> int {
            if (string_len != 3) { return 1; }
            if (arr_len != 3) { return 2; }
            if (string_size <= 0) { return 3; }
            if (point_size <= 0) { return 4; }
            if (red_ord != 0) { return 5; }
            if (!chosen_is_red) { return 6; }
            return 0;
        }
        """,
        artifact_dir,
    )


def test_toplet_string_reassignment_arc(artifact_dir: Path) -> None:
    """Top-level string reassignment must release old values and stay leak-free."""

    source = """
        module main;
        import std.string;

        let greeting: string = "hi";

        func main() -> int {
            greeting = concat_s("a", "b");
            greeting = concat_s(greeting, "c");
            return len_s(greeting);
        }
    """

    c_code = run_gen("toplet_string_reassignment_gen", source, artifact_dir)
    assert_true("dea_string __deaM4mainN8greeting" in c_code, "missing top-level string declaration", artifact_dir)
    assert_true(
        c_code.count("rt_string_release(__deaM4mainN8greeting);") >= 2,
        "expected top-level string reassignment releases",
        artifact_dir,
    )

    arc = run_trace_ok("toplet_string_reassignment_trace", 3, source, artifact_dir)
    assert_true(
        any(event.get("kind") == "heap" and event.get("op") == "release" for event in arc),
        "expected heap ARC release during top-level string reassignment",
        artifact_dir,
    )


def test_drop_toplet_pointer_diagnostic(artifact_dir: Path) -> None:
    """Dropping a module-level let must raise the dedicated diagnostic."""

    run_check_error(
        "drop_toplet_pointer_diagnostic",
        "[TYP-0063]",
        """
        module main;

        struct Box {
            value: int;
        }

        let gp: Box*? = null;

        func main() -> int {
            drop gp;
            return 0;
        }
        """,
        artifact_dir,
    )


def test_startup_reads(artifact_dir: Path) -> None:
    """Check transitive reads before lowering, including both non-null pointer cases.

    Args:
        artifact_dir: Per-run source and diagnostic directory.

    Raises:
        TopletFailure: If an unsafe program passes or a control fails.
    """
    run_ok(
        "startup_named_static_aggregates",
        0,
        """
        module main;
        struct Bucket { data: int[2]; n: int; }
        enum Choice { Select(data: int[2], n: int); }
        let first: int = bucket.data[0] + read(choice);
        let bucket: Bucket = Bucket(n: 5, data: [6, 7]);
        let choice: Choice = Select(n: 8, data: [9, 10]);
        func read(c: Choice) -> int {
            match (c) { Select(data, n) => { return data[0] + n; } }
        }
        func main() -> int { return first - 23; }
        """,
        artifact_dir,
    )
    for name, ty, setup, maker, cleanup in [
        ("object", "Box*", "struct Box { x: int; }", "new Box(7)", "let owner = later; drop owner;"),
        ("function", "func() -> int", "func value() -> int { return 7; }", "value", ""),
    ]:
        optional = f"({ty})?" if name == "function" else f"{ty}?"
        first = f"let seen: {optional} = observe();"
        second = f"let later: {ty} = choose();"
        program = f"""
            module main;
            {setup}
            {first}
            {second}
            func choose() -> {ty} {{ return {maker}; }}
            func observe() -> {optional} {{ return later; }}
            func main() -> int {{
                let missing = seen == null;
                {cleanup}
                if (missing) {{ return 42; }}
                return 0;
            }}
        """
        for mode in ("--check", "--gen", "--compile"):
            case = f"{name}_{mode[2:]}"
            output = artifact_dir / f"{case}.o"
            args = ["-o", str(output), "--keep-c"] if mode == "--compile" else []
            rc, stdout, stderr = run_compiler(case, program, artifact_dir, mode, *args)
            assert_true(rc == 1 and "[TYP-0055]" in stderr and "seen -> observe -> later" in stderr,
                        f"{case}: wrong startup diagnostic\n{stderr}", artifact_dir)
            assert_true(not stdout and not any(output.with_suffix(suffix).exists() for suffix in (".c", ".o", ".l1m")),
                        f"{case}: premature read produced output", artifact_dir)
        run_ok(f"{name}_reordered", 0, program.replace(first, "").replace(second, second + first), artifact_dir)

    failures = {
        "self": ("let seen: int = seen;", "seen -> seen"),
        "forward": ("let seen: int = later;", "seen -> later"),
        "fits": ("let seen: bool = dea::fits(later, byte);", "seen -> later"),
        "try_cast": ("let seen: byte? = try_cast(read(), byte);", "seen -> read -> later"),
        "saturate": ("let seen: int = saturate(later, int);", "seen -> later"),
        "conversion_shadow": ("""let seen: int = invoke(read);
            func invoke(fits: func() -> int) -> int { return fits(); }""", "indirect call -> read -> later"),
        "cycle": ("""let seen: int = one(1);
                     func one(n: int) -> int { return two(n); }
                     func two(n: int) -> int { if (n == 0) { return later; } return one(n - 1); }""",
                  "seen -> one -> two -> later"),
        "reentry": ("""let seen: int = one();
                       func one() -> int { return two(); }
                       func two() -> int { return seen; }""", "seen -> one -> two -> seen"),
        "arg": ("""let seen: int = identity(read());
                   func identity(n: int) -> int { return n; }""", "seen -> read -> later"),
        "field": ("""struct Box { x: int; }
                     let seen: int = box.x;
                     let box: Box = Box(seed());""", "seen -> box"),
        "index": ("let seen: int = xs[0]; let xs: int[1] = [seed()];", "seen -> xs"),
        "store_read": ("""let seen: int = write();
                          func write() -> int { later = 1; return later; }""", "seen -> write -> later"),
        "update": ("""let seen: int = update();
                      func update() -> int { later = later + 1; return 0; }""", "seen -> update -> later"),
        "cleanup": ("""let seen: int = enter();
                       func touch(x: int) {}
                       func enter() -> int { with (let x = 1 => touch(later)) { return x; } }""",
                    "seen -> enter -> later"),
        "shadow_const": ("""const NEVER: bool = false;
                            let seen: bool = observe(true);
                            func observe(NEVER: bool) -> bool { return NEVER && later > 0; }""",
                         "seen -> observe -> later"),
        "indirect": ("""let seen: int = invoke(read);
                        func invoke(f: func() -> int) -> int { return f(); }""", "indirect call -> read -> later"),
        "mixed": ("""let seen: int = choose(true)();
                     func choose(ok: bool) -> func() -> int { if (ok) { return seed; } return read; }""",
                  "indirect call -> read -> later"),
        "foreign": ("""extern func invoke(f: func() -> int) -> int;
                       let seen: int = invoke(read);""", "invoke -> read -> later"),
        "unknown": ("""extern func unknown() -> func() -> int;
                       let unrelated: func() -> int = seed;
                       let seen: int = unknown()();""", "cannot prove indirect call safe"),
    }
    for case, (body, reason) in failures.items():
        program = f"""
            module main;
            {body}
            let later: int = seed();
            func seed() -> int {{ return 7; }}
            func read() -> int {{ return later; }}
            func main() -> int {{ return 0; }}
        """
        rc, _, stderr = run_compiler(case, program, artifact_dir, "--check")
        assert_true(rc == 1 and "[TYP-0055]" in stderr and reason in stderr, f"{case}: {stderr}", artifact_dir)


def test_startup_controls(artifact_dir: Path) -> None:
    """Exercise direct storage, lazy evaluation, address taking and ordinary calls.

    Args:
        artifact_dir: Per-run source and diagnostic directory.

    Raises:
        TopletFailure: If the accepted program fails to run or leaks resources.
    """
    source = """
        module main;
        import std.string;
        let calls: int = 0;
        let seen: int = prepare();
        let initial: int = recurse(2);
        func recurse(n: int) -> int {
            if (n == 0) { return seen; }
            return recurse(n - 1);
        }
        let saved: func() -> int = read;
        let size: int = sizeof(read());
        let length: int = len(values);
        let skipped: bool = false && read() > 0;
        let later: int = seed();
        let values: int[2] = [read(), 8];
        let earlier: int = invoke(saved);
        let text: string = concat_s("a", "b");
        let zero: int = 1 - 1;
        let empty: int? = null;
        func prepare() -> int {
            if (false) { return read(); }
            while (false) { return later; }
            for (let i = 0; false; i = later) { return later; }
            if (false && read() > 0) { return later; }
            later = 3;
            if (empty == null) { return zero; }
            return 1;
        }
        func seed() -> int { calls = calls + 1; return 7; }
        func read() -> int { return later; }
        func invoke(f: func() -> int) -> int { return f(); }
        func main() -> int {
            if (calls != 1 || initial != 0 || seen != 0 || size <= 0 || length != 2 || skipped) { return 1; }
            if (read() != 7 || values[0] != 7 || earlier != 7 || text != "ab") { return 2; }
            return 0;
        }
    """
    run_trace_ok("startup_controls", 0, source, artifact_dir)
    run_check_error("shadow_named_call", "[TYP-0760]", """
        module main;
        let seen: int = observe();
        func target(x: int) -> int { return x; }
        func other(y: int) -> int { return y; }
        func observe() -> int { let target = other; return target(x: 7); }
    """, artifact_dir)
    run_ok("startup_shadow", 7, """
        module main;
        let seen: int = observe();
        let later: int = seed();
        func seed() -> int { return 7; }
        func read() -> int { return later; }
        func observe() -> int { let read = seed; return read(); }
        func main() -> int { return seen; }
    """, artifact_dir)


def test_initializer_temporary_scopes(artifact_dir: Path) -> None:
    """Keep initializer temporaries local while transferring their result.

    Args:
        artifact_dir: Private source and trace directory.

    Raises:
        TopletFailure: Evaluation, transfer, cleanup or startup checking is wrong.
    """
    source = r"""
        module main;
        import sys.rt;
        let calls = 0;
        let seeded: int = seed();
        let text: string = first(["new" + " value"], ["second" + " value"]);
        let observed: int = observe();
        let count: int = size(1, 2);
        let nested: int = length(identity("nested" + " value"));
        let sliced: int = lengths(string[1]("slice" + " value"));
        let projected: string = Box("field" + " value").text;
        let skipped_and: bool = false && test("skipped" + " and");
        let skipped_or: bool = true || test("skipped" + " or");
        let evaluated_and: bool = true && test("evaluated" + " and");
        let evaluated_or: bool = false || test("evaluated" + " or");
        struct Box { text: string; }
        func first(xs: string[1]...) -> string { return xs[0][0]; }
        func size(xs: int...) -> int { return len(xs); }
        func identity(s: string) -> string { return s; }
        func length(s: string) -> int { return len(s); }
        func lengths(s: string[]) -> int { return len(s[0]); }
        func test(s: string) -> bool { calls = calls + 1; return len(s) > 0; }
        func seed() -> int { text = "old" + " value"; return 0; }
        func observe() -> int {
            rt_print_stderr("next initializer\n");
            if (text != "new value") return 99;
            return 0;
        }
        func main() -> int {
            rt_print_stderr("main\n");
            if (seeded != 0 || observed != 0 || text != "new value" || count != 2) return 1;
            if (calls != 2 || nested != 12 || sliced != 11 || projected != "field value") return 2;
            if (skipped_and || !skipped_or || !evaluated_and || !evaluated_or) return 3;
            let local = first(["local" + " value"], ["unused" + " row"]);
            if (local != "local value") return 4;
            return 0;
        }
    """
    generated = run_gen("initializer_scopes", source, artifact_dir)
    init = generated.split("void __deaM4mainI4init(void)\n{", 1)[1].split(
        "void __deaM4mainI4fini(void)\n{", 1
    )[0]
    incoming = init.find(" = __deaM4mainN5first")
    release = init.find("rt_string_release(__deaM4mainN4text);")
    store = init.find("__deaM4mainN4text = ", release)
    observe = init.find(" = __deaM4mainN7observe")
    assert_true(0 <= incoming < release < store < observe, "initializer replacement order changed", artifact_dir)
    run_trace_ok("initializer_scopes", 0, source, artifact_dir)
    stderr = read_text(artifact_dir / "initializer_scopes.stderr.log")
    before, after = stderr.split("next initializer\n", 1)
    frees_before = [event for event in parse_arc_lines(before)
                    if event.get("kind") == "heap" and event.get("action") == "free"]
    assert_true(len(frees_before) == 2, "old occupant and unused row must end before next initializer", artifact_dir)
    assert_true("main\n" in after, "stored result did not survive through startup", artifact_dir)
    run_check_error("initializer_pending_read", "[TYP-0055]", """
        module main;
        let first: int = read();
        let later: int = identity(7);
        func identity(n: int) -> int { return n; }
        func read() -> int { return later; }
        func main() -> int { return first; }
    """, artifact_dir)


def main() -> int:
    """Program entrypoint."""

    artifact_dir = Path(tempfile.mkdtemp(prefix="l1_toplet_test."))
    keep_artifacts = os.environ.get("KEEP_ARTIFACTS", "0") == "1"

    checks = [
        test_initializer_temporary_scopes,
        test_startup_reads,
        test_startup_controls,
        test_execute_toplet_case_extended,
        test_reject_toplet_case_real_integer_arm,
        test_generate_toplet_case_always_false_unsigned,
        test_execute_toplet_primitives,
        test_execute_const_referenced_array_bound,
        test_execute_toplet_mutation,
        test_execute_toplet_struct,
        test_execute_toplet_nested_struct,
        test_execute_toplet_intrinsic_initializers,
        test_toplet_string_reassignment_arc,
        test_drop_toplet_pointer_diagnostic,
    ]

    try:
        for check in checks:
            check(artifact_dir)
        print("l1c_toplet_test: PASS")
        return 0
    except TopletFailure as exc:
        keep_artifacts = True
        lines = str(exc).splitlines()
        if lines:
            print(f"l1c_toplet_test: FAIL: {lines[0]}")
        for line in lines[1:]:
            print(f"l1c_toplet_test: {line}")
        return 1
    finally:
        if not keep_artifacts:
            shutil.rmtree(artifact_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
