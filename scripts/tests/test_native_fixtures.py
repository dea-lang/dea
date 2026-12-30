# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz

"""Exercise the shared native compiler gate with synthetic level-owned fixtures."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import ntpath
import os
from pathlib import Path
import posixpath
import shutil
import signal
import subprocess
import sys
from threading import Barrier, Event
from types import SimpleNamespace

import pytest

from scripts.dea_tooling import native_fixtures as native
from scripts.dea_tooling.cleanup_cases import cleanup_cases


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    """Supply a nested provider, a runnable consumer, a warning and a rejection."""
    root = tmp_path / "source tree"
    for path, source in {
        "semantics/provider/leaf.l1": "module provider.leaf;",
        "semantics/facade.l1": "module facade;\nimport provider.leaf as leaf;",
        "semantics/entry.l1": "module entry;\nimport facade;",
        "typing/positive_err.l1": "module positive_err;",
        "typing/negative_ok.l1": "module negative_ok;",
    }.items():
        (root / path).parent.mkdir(exist_ok=True, parents=True)
        (root / path).write_text(source, encoding="utf-8")
    (root / "native.toml").write_text(
        """
[semantics]
entry = { expect = "accept", imports = ["facade"], exit = 1, compile = true, sample = true }
facade = { expect = "accept", imports = ["provider.leaf"], support = true }
"provider.leaf" = { expect = "accept", support = true }
[typing]
positive_err = { expect = "accept", warnings = ["TYP-0001"] }
negative_ok = "TYP-0002"
""", encoding="utf-8")
    return root


def test_selections(tree: Path) -> None:
    """Require a transitive provider closure and independent full coverage."""
    cases = native.inventory(tree, ".l1")
    sample = native.select(cases, False, None)
    assert [c.name for c in sample] == ["provider.leaf", "facade", "entry"]
    assert all(c.compile for c in sample)
    assert len(native.select(cases, True, None)) == 5
    assert native.select(cases, False, "entry") == sample
    assert native.select(cases, True, "semantics/entry.l1") == sample
    assert native.select(cases, False, "semantics/provider/leaf.l1") == [cases[0]]
    assert native.select(cases, False, "positive_err")[0].expect == "accept"
    assert native.select(cases, False, "negative_ok")[0].expect == "TYP-0002"
    with pytest.raises(ValueError, match="found 0"):
        native.select(cases, False, "unknown")


@pytest.mark.parametrize(("before", "after", "problem"), [
    ('negative_ok = "TYP-0002"', "", "unclassified.*negative_ok"),
    ('negative_ok = "TYP-0002"', 'missing = "accept"', "missing.l1: stale"),
    ('negative_ok = "TYP-0002"', 'negative_ok = "accept"\nnegative_ok = "accept"', "overwrite"),
    ('"TYP-0002"', '"skip"', "expected 'accept'"),
    ('"TYP-0002"', '{ expect = "TYP-0002", exit = 0 }', "rejected case"),
    ('warnings = ["TYP-0001"]', "support = true", "unreferenced support"),
    ('imports = ["facade"]', 'imports = []', "stale inventory"),
    ('exit = 1', 'exit = true', "invalid exit"),
    ('"provider.leaf" = { expect = "accept"', '"provider.leaf" = { expect = "TYP-0002"', "invalid provider"),
])
def test_bad_inventory(tree: Path, before: str, after: str, problem: str) -> None:
    """Fail before any native work if a reviewed expectation no longer holds."""
    manifest = tree / "native.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(before, after), encoding="utf-8")
    with pytest.raises(ValueError, match=problem):
        native.inventory(tree, ".l1")


@pytest.fixture
def target(tree: Path) -> native.Target:
    """Supply a stub Dea driver with independently controllable defects."""
    driver = tree / "fake compiler.py"
    driver.write_text(r'''
import os, sys
from pathlib import Path

mode = sys.argv[1]
defect = os.environ.get("DEFECT")
if defect == "reject" or sys.argv[-1] == "negative_ok":
    print("error: [TYP-0002] rejected", file=sys.stderr)
    sys.exit(1)
if sys.argv[-1] == "positive_err" and defect != "silent":
    print("source path:2:1: warning: [TYP-0001] expected", file=sys.stderr)
if mode == "--gen" and defect != "empty":
    text = "invalid C !" if defect == "malformed" else "int answer(void) { return 42; }"
    Path(sys.argv[sys.argv.index("-o") + 1]).write_text(text, encoding="utf-8")
''', encoding="utf-8")
    cc = next((path for name in ("cc", "gcc", "clang") if (path := shutil.which(name))), "")
    return native.Target("stage", [sys.executable, str(driver)], os.environ.copy(), cc, [], tree, [])


def test_compile_warning_and_reject_negative(tree: Path, target: native.Target, tmp_path: Path) -> None:
    """Compile real C without a main and stop after checking a required error."""
    if not target.cc:
        pytest.skip("requires a C99 compiler")
    positive, negative = native.inventory(tree, ".l1")[-2:]
    assert native.check_case(target, positive, tmp_path, False) == 0
    assert (tmp_path / "typing/positive_err/module.o").stat().st_size
    assert native.check_case(target, negative, tmp_path, False) == 0
    assert not (tmp_path / "typing/negative_ok/module.c").exists()


@pytest.mark.parametrize(("defect", "phase"), [
    ("reject", "check"), ("silent", "check"), ("empty", "gen"), ("malformed", "C99"),
])
def test_unexpected_failure(tree: Path, target: native.Target, tmp_path: Path, defect: str, phase: str) -> None:
    """Reject regressions with a target, fixture, phase, command and status."""
    if defect == "malformed" and not target.cc:
        pytest.skip("requires a C99 compiler")
    target.env["DEFECT"] = defect
    case = native.inventory(tree, ".l1")[-2]
    for label in ("first", "second"):
        with pytest.raises(native.Failure) as exc:
            native.check_case(replace(target, label=label), case, tmp_path / label, False)
        message = str(exc.value)
        assert f"{label} typing/positive_err.l1 [{phase}]" in message
        assert "status" in message and ("fake compiler.py" in message or "module.c" in message)


@pytest.mark.parametrize(("defect", "phase"), [
    ("missing", "C99"), ("empty", "C99"), ("retained", "compile"), ("wrong", "run/checked"),
])
def test_false_success(tree: Path, target: native.Target, tmp_path: Path, monkeypatch, defect: str, phase: str) -> None:
    """Status zero cannot replace a required output or an expected nonzero result."""
    def fake_run(command, **kwargs):
        """Create only the artifacts the simulated invocation promises."""
        assert kwargs["cwd"].is_dir()
        if "--gen" in command:
            Path(command[command.index("-o") + 1]).write_bytes(b"generated")
        if "-c" in command:
            assert "-std=c99" in command
            if defect != "missing":
                Path(command[command.index("-o") + 1]).write_bytes(b"" if defect == "empty" else b"object")
        if "--compile" in command:
            output = Path(command[command.index("-o") + 1])
            output.write_bytes(b"object")
            output.with_suffix(".l1m").write_bytes(b"interface")
            output.with_suffix(".c").write_bytes(b"different" if defect == "retained" else b"generated")
        if "--build" in command:
            Path(command[command.index("-o") + 1]).write_bytes(b"binary")
        return subprocess.CompletedProcess(command, 0, b"", b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    case = native.select(native.inventory(tree, ".l1"), False, "entry")[-1]
    with pytest.raises(native.Failure) as exc:
        native.check_case(target, case, tmp_path, False)
    assert f"stage semantics/entry.l1 [{phase}]" in str(exc.value)


def test_stale_object(target: native.Target, tmp_path: Path) -> None:
    """Reject prior outputs even if a command would otherwise succeed."""
    obj = tmp_path / "module.o"
    obj.write_bytes(b"old")
    with pytest.raises(native.Failure, match="stale output"):
        native.invoke(target, "example", "C99", tmp_path, [sys.executable, "-V"], outputs=(obj,))


def test_wrong_category_or_termination(target: native.Target, tmp_path: Path) -> None:
    """Require the named panic and the expected termination together."""
    for category, status in (("bad release", 3), ("division by zero", 0)):
        script = f"import sys; sys.stderr.write('Software Failure: {category}'); sys.exit({status})"
        with pytest.raises(native.Failure, match=r"stage example \[run\]"):
            native.invoke(target, "example", "run", tmp_path, [sys.executable, "-c", script], panic="division by zero")


@pytest.mark.parametrize(("platform", "returncode", "accepted"), [
    ("nt", 3, True),
    ("nt", 0xC0000409, True),
    ("nt", 0, False),
    ("nt", 0xC0000005, False),
    ("nt", -signal.SIGABRT, False),
    ("posix", -signal.SIGABRT, True),
    ("posix", -signal.SIGSEGV, False),
    ("posix", 3, False),
    ("posix", 0xC0000409, False),
])
def test_panic_termination(target: native.Target, tmp_path: Path, monkeypatch, platform, returncode, accepted) -> None:
    """Require a platform-specific abort and the expected Dea panic together."""
    monkeypatch.setattr(native, "os", SimpleNamespace(name=platform))
    result = subprocess.CompletedProcess(["probe"], returncode, b"", b"Software Failure: division by zero\r\n")
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: result)
    args = (target, "example", "run", tmp_path, ["probe"])
    if not accepted:
        with pytest.raises(native.Failure, match="expected status"):
            native.invoke(*args, panic="division by zero")
        return
    native.invoke(*args, panic="division by zero")
    with pytest.raises(native.Failure, match="expected Software Failure: modulo by zero"):
        native.invoke(*args, panic="modulo by zero")
    with pytest.raises(native.Failure, match="expected status 0"):
        native.invoke(*args)
    result.stderr = b"division by zero\r\n"
    with pytest.raises(native.Failure, match="expected Software Failure: division by zero"):
        native.invoke(*args, panic="division by zero")


@pytest.mark.parametrize(("platform", "path"), [
    ("posix", b"/dir with spaces/example.l1"),
    ("nt", rb"C:\dir with spaces/mixed\example.l1"),
    ("nt", rb"\\server\share\dir with spaces/example.l1"),
])
def test_runtime_failure_order_and_site(target: native.Target, tmp_path: Path, monkeypatch, platform, path):
    """Distinguish competing failures by operand markers and the actual access site."""
    result = subprocess.CompletedProcess(
        ["probe"], 3 if platform == "nt" else -signal.SIGABRT, b"12",
        b"Software Failure: assignment backing changed\n  released at: example.l1:7\n"
        b"  accessed at: " + path + b":11\r\n",
    )
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: result)
    monkeypatch.setattr(native, "os", SimpleNamespace(name=platform, path=ntpath if platform == "nt" else posixpath))
    args = (target, "example", "run", tmp_path, ["probe"])
    native.invoke(*args, panic="assignment backing changed", stdout=b"12", access=("example.l1", 11))
    with pytest.raises(native.Failure, match="expected access"):
        native.invoke(*args, panic="assignment backing changed", access=("example.l1", 7))
    with pytest.raises(native.Failure, match="expected access"):
        native.invoke(*args, panic="assignment backing changed", access=("other.l1", 11))
    with pytest.raises(native.Failure, match="expected stdout"):
        native.invoke(*args, panic="assignment backing changed", stdout=b"1")
    result.stderr = b"Software Failure: wrong first failure\n" + result.stderr
    with pytest.raises(native.Failure, match="expected Software Failure"):
        native.invoke(*args, panic="assignment backing changed", access=("example.l1", 11))


@pytest.mark.parametrize("jobs", [1, 3])
@pytest.mark.parametrize(("options", "expected", "probes"), [
    ([], 3, False),
    (["--full"], 5, True),
    (["--fixture", "leaf"], 1, False),
    (["--full", "--fixture", "entry"], 3, False),
    (["--fixture", "runtime_checks"], 0, True),
])
def test_gate_scope(tree: Path, target: native.Target, monkeypatch, options, expected, probes, jobs) -> None:
    """Keep the fast and focused selections independent of the exhaustive gate."""
    visited = []
    runtime = []

    def record_case(tool, case, scratch, full):
        """Record provider order and the actual runtime-mode selection."""
        assert full == ("--full" in options)
        if case.name == "provider.leaf":
            assert case.compile
        visited.append(case.name)
        return 0

    def record_runtime(pool, tool, fixtures, scratch, suffix):
        """Record whether the separate behavioral suite ran."""
        runtime.append(tool.label)
        return []

    monkeypatch.setattr(sys, "argv", ["native", *options])
    monkeypatch.setattr(native, "check_case", record_case)
    monkeypatch.setattr(native, "submit_runtime", record_runtime)
    assert native.run([replace(target, cc=sys.executable)], tree, ".l1", jobs=jobs) == 0
    assert len(set(visited)) == len(visited) == expected
    assert runtime == (["stage"] if probes else [])


def test_inventory_failure_context(tree: Path, target: native.Target, monkeypatch, capsys) -> None:
    """Name the selected target, inventory phase and offending path."""
    (tree / "typing/unlisted.l1").touch()
    monkeypatch.setattr(sys, "argv", ["native"])
    assert native.run([target], tree, ".l1") == 1
    error = capsys.readouterr().err
    assert "stage [inventory]" in error and "unlisted.l1" in error


def test_independent_cases_overlap_and_consumers_wait(tree: Path, target: native.Target, tmp_path: Path,
                                                     monkeypatch) -> None:
    """Require overlap without timing assumptions and check every provider edge."""
    cases = native.inventory(tree, ".l1")
    ready = Barrier(2, timeout=10)
    finished = set()

    def check(tool, case, scratch, full):
        """Hold the first provider until an unrelated module has started."""
        if case.name in {"provider.leaf", "positive_err"}:
            ready.wait()
        assert all((case.root, dep) in finished for dep in case.providers)
        finished.add((case.root, case.name))
        return 1

    monkeypatch.setattr(native, "check_case", check)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = native.sweep(pool, target, cases, tmp_path, False, workers=2)
    assert sum(results[case].result() for case in cases) == len(cases) == len(finished)


def test_failed_provider_keeps_coverage_and_report_order(tree: Path, target: native.Target,
                                                         monkeypatch, capsys) -> None:
    """Finish out of order and still report every failure in inventory order."""
    later = Event()
    visited = []

    def check(tool, case, scratch, full):
        """Fail the leaf after the independent warning fixture has run."""
        visited.append(case.name)
        if case.name == "provider.leaf":
            assert later.wait(timeout=10)
            raise native.Failure("provider failed")
        if case.name == "positive_err":
            later.set()
            raise native.Failure("warning failed")
        return int(case.exit is not None)

    monkeypatch.setattr(sys, "argv", ["native", "--full"])
    monkeypatch.setattr(native, "check_case", check)
    monkeypatch.setattr(native, "submit_runtime", lambda *args: [])
    assert native.run([replace(target, cc=sys.executable)], tree, ".l1", jobs=2) == 1
    assert sorted(visited) == sorted(case.name for case in native.inventory(tree, ".l1"))
    out, err = capsys.readouterr()
    assert "compiled=2 rejected=1 executed=1" in out
    assert err.index("provider failed") < err.index("warning failed")
    assert "--target stage --full --fixture semantics/provider/leaf.l1" in err
    assert "--target stage --full --fixture typing/positive_err.l1" in err


def test_runtime_modes_share_inputs_and_isolate_outputs(tree: Path, target: native.Target,
                                                       tmp_path: Path, monkeypatch) -> None:
    """Run mode builds together, using one foreign object and distinct workspaces."""
    (tree / "native").mkdir()
    (tree / "native/failures.toml").write_text(
        '[all]\nmath = "overflow"\n[tracked]\nwrite = "read only"\n[checked]\nrange = "bounds"\n',
        encoding="utf-8",
    )
    foreign = []
    directories = {}
    ready = Barrier(2, timeout=10)

    def invoke(tool, key, phase, cwd, args, **kwargs):
        """Model the controls and identify any failure sent to an unsupported mode."""
        if phase == "foreign":
            foreign.append(args[-1])
        if phase.startswith("build/"):
            assert foreign == [args[args.index("--foreign-object") + 1]]
            directories[phase] = cwd
            ready.wait()
        if phase == "run/trace/valid":
            return subprocess.CompletedProcess(args, 0, b"", (
                b"op=new_alloc bytes=4 ptr=child action=ok\nop=new_alloc bytes=8 ptr=parent action=ok\n"
                b"op=drop ptr=parent action=free\nop=drop ptr=child action=free\n"
            ))
        if phase.startswith("run/") and not phase.endswith("/valid"):
            _, mode, probe = phase.split("/")
            assert mode != "trace"
            assert probe == "math" or (probe == "write" and mode != "unchecked") or (
                probe == "range" and mode == "checked"
            )
        return subprocess.CompletedProcess(args, 0, b"errors=0 leaked_string_ptrs=0 leaked_object_ptrs=0", b"")

    monkeypatch.setattr(native, "invoke", invoke)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = native.submit_runtime(pool, target, tree, tmp_path, ".l1")
    assert [future.result() for future in futures] == [4, 3, 2, 1]
    assert len(set(directories.values())) == 4


@pytest.mark.parametrize(("l1", "total", "negative"), [(False, 173, 33), (True, 500, 61)])
def test_generated_selection(l1, total, negative):
    """Check the complete level-specific set and exact, bounded selectors."""
    cases = cleanup_cases(l1=l1)
    assert len(cases) == len({case.name for case in cases}) == total
    assert sum(bool(case.error) for case in cases) == negative
    assert all(case.source.count("@") == bool(case.error) for case in cases)
    assert any("direct" in case.name for case in cases) == l1
    assert sum(case.name.startswith("assign_") for case in cases) == (96 if l1 else 48)
    for prefix, count in (("exit_", 34), ("proof_", 32), ("branch_", 80 if l1 else 0),
                          ("query_", 72 if l1 else 0), ("named_rows_", 4 if l1 else 0)):
        assert sum(case.name.startswith(prefix) for case in cases) == count
    assert sum(case.check_only for case in cases) == (102 if l1 else 0)
    assert sum(case.error == "TYP-0055" for case in cases) == (13 if l1 else 0)
    assert native.select_cleanup(cases, False, None) == []
    assert native.select_cleanup(cases, True, "entry") == []
    assert native.select_cleanup(cases, True, None) == native.select_cleanup(cases, False, "cleanup_matrix") == cases
    assert native.select_cleanup(cases, True, "cleanup_matrix/" + cases[0].name) == cases[:1]
    with pytest.raises(ValueError, match="unknown generated case"):
        native.select_cleanup(cases, False, "cleanup_matrix/missing")


def test_generated_isolation(tree, target, monkeypatch):
    """Batch accepted cases per compiler and keep rejected programs isolated."""
    controls = cleanup_cases(l1=True)
    calls = []

    def record(tool, fixtures, scratch, suffix, cases):
        calls.append((tool.label, scratch, [case.name for case in cases]))
        return 0

    monkeypatch.setattr(sys, "argv", ["native", "--fixture", "cleanup_matrix"])
    monkeypatch.setattr(native, "check_cleanup", record)
    targets = [replace(target, cc=sys.executable, label=label) for label in ("one", "two")]
    assert native.run(targets, tree, ".l1", generated=controls, jobs=4) == 0
    assert len({path for _, path, _ in calls}) == 2
    for tool in targets:
        groups = [names for label, _, names in calls if label == tool.label]
        assert sorted(map(len, groups)) == [1] * 148 + [52, 100, 100, 100]
        assert len({group[0] for group in groups}) == len(groups)
        assert sorted(name for group in groups for name in group) == sorted(case.name for case in controls)


def test_generated_failure_identifies_control(tree, target, monkeypatch, tmp_path):
    """A failed executable names the matching control and includes reproducible source."""
    accepted = [c for c in cleanup_cases(l1=True) if not c.error and not c.check_only]
    cases = accepted[300:400]

    def fail_run(tool, key, phase, cwd, args, **kwargs):
        if phase == "gen":
            (cwd / "matrix.c").write_text("", encoding="utf-8")
            warnings = b"[TYP-0111]" * sum(case.impossible for case in cases)
            return subprocess.CompletedProcess(args, 0, b"", warnings)
        if phase == "run":
            raise native.fail_phase(tool, key, phase, subprocess.CompletedProcess(["run"], 2, b"", b""), "expected 0")

    monkeypatch.setattr(native, "invoke", fail_run)
    with pytest.raises(native.Failure) as failure:
        native.check_cleanup(target, tree, tmp_path, ".l0", cases)
    message = str(failure.value)
    assert "status 2: expected 0" in message
    assert cases[1].source in message
    assert f"--target {target.label} --fixture cleanup_matrix/{cases[1].name}" in message


def test_generated_growth_counts_function_body():
    """Exclude prototypes and unrelated functions and reject duplicated subtrees."""
    case = next(c for c in cleanup_cases(l1=False) if c.depth)
    header = f"int demo_{case.name}(void)"
    body = "\n".join(f"    demo_mark({i});" for i in range(case.depth + 1))
    code = f"{header};\n{header}\n{{\n{body}\n    return 1;\n}}\nint other(void) {{ return demo_mark(1); }}"
    native.check_growth(code, [case])
    with pytest.raises(native.Failure, match="expected 4 marks and 1 return, got 8 and 1"):
        native.check_growth(code.replace(body, body + body), [case])
    with pytest.raises(native.Failure, match="got 4 and 2"):
        native.check_growth(code.replace("return 1;", "return 1; return 2;"), [case])


@pytest.mark.parametrize("reason", [b"error: [-Werror=return-type]", b"unrelated failure", b""])
def test_return_probe(target, tmp_path, monkeypatch, capsys, reason):
    """Distinguish a working diagnostic from ignored flags and unrelated failures."""
    calls = []

    def compile_probe(command, **kwargs):
        calls.append(command)
        assert "-Werror=return-type" in command and "-O0" in command and "-std=c99" in command
        if reason and command[-3].endswith("incomplete.c"):
            return subprocess.CompletedProcess(command, 1, b"", reason)
        Path(command[-1]).write_bytes(b"object")
        return subprocess.CompletedProcess(command, 0, b"", b"")

    monkeypatch.setattr(subprocess, "run", compile_probe)
    if b"return-type" in reason:
        assert native.probe_return_flags(target, tmp_path, "clang") == ("-O0", "-Werror=return-type")
    else:
        assert not native.probe_return_flags(target, tmp_path, "tcc")
        assert "unsupported" in capsys.readouterr().out
        required = tmp_path / "required"
        required.mkdir()
        with pytest.raises(native.Failure):
            native.probe_return_flags(target, required, "gcc")
    assert len(calls) == (2 if b"return-type" in reason else 4)
    assert any(case.strict and not case.depth for case in cleanup_cases(l1=True))
