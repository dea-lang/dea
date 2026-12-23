# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz

"""Exercise the shared native compiler gate with synthetic level-owned fixtures."""

from dataclasses import replace
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from scripts.dea_tooling import native_fixtures as native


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
            native.invoke(target, "example", "run", tmp_path, [sys.executable, "-c", script],
                          status=3, panic="division by zero")


@pytest.mark.parametrize(("options", "expected", "probes"), [
    ([], 3, False),
    (["--full"], 5, True),
    (["--fixture", "leaf"], 1, False),
    (["--full", "--fixture", "entry"], 3, False),
    (["--fixture", "runtime_checks"], 0, True),
])
def test_gate_scope(tree: Path, target: native.Target, monkeypatch, options, expected, probes) -> None:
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

    def record_runtime(tool, fixtures, scratch, suffix):
        """Record whether the separate behavioral suite ran."""
        runtime.append(tool.label)
        return 0

    monkeypatch.setattr(sys, "argv", ["native", *options])
    monkeypatch.setattr(native, "check_case", record_case)
    monkeypatch.setattr(native, "check_runtime", record_runtime)
    assert native.run([replace(target, cc=sys.executable)], tree, ".l1") == 0
    assert len(visited) == expected
    assert runtime == (["stage"] if probes else [])


def test_inventory_failure_context(tree: Path, target: native.Target, monkeypatch, capsys) -> None:
    """Name the selected target, inventory phase and offending path."""
    (tree / "typing/unlisted.l1").touch()
    monkeypatch.setattr(sys, "argv", ["native"])
    assert native.run([target], tree, ".l1") == 1
    error = capsys.readouterr().err
    assert "stage [inventory]" in error and "unlisted.l1" in error
