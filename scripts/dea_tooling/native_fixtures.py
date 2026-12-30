# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz

"""Check a level-owned semantic inventory and compile its positive cases as C99."""

from __future__ import annotations

import argparse
from collections import Counter, deque
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, replace
from graphlib import TopologicalSorter
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys
import tempfile
from time import perf_counter
import tomllib

from .cleanup_cases import CleanupCase, program

CODE = re.compile(r"[A-Z]+-\d{4}")
DIAGNOSTIC = re.compile(r"^(?:.+:\d+:\d+(?:\([^)]*\))?: )?(warning|error): (?:\[([A-Z]+-\d{4})\])?", re.M)
MODULE = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*")
ROOTS = ("semantics", "typing")
MODES = (("checked", []), ("basic", ["--check-basic"]), ("unchecked", ["--unchecked"]))
PROBE_MODES = (*MODES, ("trace", ["--trace-memory", "--trace-arc"]))


@dataclass(frozen=True)
class Case:
    """One source module with an independent acceptance or error expectation."""

    path: Path
    name: str
    root: Path
    expect: str
    imports: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    support: bool = False
    sample: bool = False
    compile: bool = False
    exit: int | None = None

    @property
    def key(self) -> str:
        """Return the portable, inventory-relative fixture path."""
        return self.path.relative_to(self.root.parent).as_posix()

    @property
    def providers(self) -> tuple[str, ...]:
        """Return local imports, excluding the prelude and standard library."""
        return tuple(dep for dep in self.imports if dep != "dea" and not dep.startswith(("std.", "sys.")))


def read_case(root: Path, name: str, suffix: str, entry: object) -> Case:
    """Decode a reviewed expectation and verify its module declaration and imports.

    Args:
        root: Source search root for this group.
        name: Canonical module name.
        suffix: Level's source extension including the dot.
        entry: Acceptance string, error code or expanded table.

    Returns:
        Validated fixture description.

    Raises:
        ValueError: The record is invalid or no longer matches the source.
    """
    if not MODULE.fullmatch(name):
        raise ValueError(f"{root.name}/{name}: invalid module name")
    path = root.joinpath(*name.split(".")).with_suffix(suffix)
    fields = {"expect": entry} if isinstance(entry, str) else entry
    if not isinstance(fields, dict) or set(fields) - {
        "expect", "imports", "warnings", "sample", "compile", "support", "exit"
    }:
        raise ValueError(f"{path}: invalid fixture fields {entry!r}")
    fields = fields.copy()
    expect = fields.get("expect")
    if not isinstance(expect, str) or not (expect == "accept" or CODE.fullmatch(expect)):
        raise ValueError(f"{path}: expected 'accept' or an error code")
    for flag in ("sample", "compile", "support"):
        if flag in fields and type(fields[flag]) is not bool:
            raise ValueError(f"{path}: invalid {flag} flag")
    for field, pattern in (("warnings", CODE), ("imports", MODULE)):
        items = fields.get(field, [])
        if not isinstance(items, list) or not all(isinstance(s, str) and pattern.fullmatch(s) for s in items):
            raise ValueError(f"{path}: invalid {field}")
        fields[field] = tuple(items)
    if "exit" in fields and (type(fields["exit"]) is not int or not 0 <= fields["exit"] <= 255):
        raise ValueError(f"{path}: invalid exit status")
    case = Case(path, name, root, **fields)
    if case.compile and suffix != ".l1":
        raise ValueError(f"{path}: compile-only expectations require L1")
    if expect != "accept" and (case.compile or case.exit is not None or case.warnings):
        raise ValueError(f"{path}: rejected case has positive expectations")
    if not path.is_file():
        raise ValueError(f"{case.key}: stale inventory entry")
    # These fixtures use one module/import declaration per line. Preserve duplicate
    # imports and source order, including selective and aliased imports.
    source = path.read_text(encoding="utf-8")
    declarations = re.findall(r"^\s*module\s+([\w.]+)\s*;", source, re.M)
    imports = re.findall(r"^\s*import\s+(?:[^;]+?\s+from\s+)?([\w.]+)", source, re.M)
    if declarations != [name] or tuple(imports) != case.imports:
        raise ValueError(f"{case.key}: stale inventory, found modules {declarations}, imports {imports}")
    return case


def inventory(fixtures: Path, suffix: str) -> list[Case]:
    """Validate both fixture trees and order each group with providers first.

    Args:
        fixtures: Directory holding native.toml and both fixture trees.
        suffix: Source extension of the owning level.

    Returns:
        All cases, including independently checked support modules.

    Raises:
        ValueError: Duplicate, unclassified, missing or inconsistent entries.
    """
    manifest = (fixtures / "native.toml").read_text(encoding="utf-8")
    try:
        groups = tomllib.loads(manifest)
    except tomllib.TOMLDecodeError as exc:
        lines = manifest.splitlines()
        line = lines[exc.lineno - 1] if exc.lineno <= len(lines) else ""
        raise ValueError(f"native.toml: {exc}: {line}") from exc
    if set(groups) != set(ROOTS):
        raise ValueError(f"native.toml must define exactly {ROOTS}")
    ordered = []
    for group in ROOTS:
        root = fixtures / group
        entries = groups[group]
        if not isinstance(entries, dict) or not entries:
            raise ValueError(f"{group}: empty or invalid inventory")
        cases = {name: read_case(root, name, suffix, entry) for name, entry in entries.items()}
        missing = set(root.rglob("*" + suffix)) - {case.path for case in cases.values()}
        if missing:
            raise ValueError(f"unclassified fixtures: {', '.join(sorted(p.as_posix() for p in missing))}")
        graph = TopologicalSorter()
        used = set()
        for case in cases.values():
            for dep in case.providers:
                if dep not in cases or (case.expect == "accept" and cases[dep].expect != "accept"):
                    raise ValueError(f"{case.key}: invalid provider {dep}")
                used.add(dep)
            graph.add(case.name, *case.providers)
        for case in cases.values():
            if case.support and case.name not in used:
                raise ValueError(f"{case.key}: unreferenced support module")
        # A provider selected by itself must reproduce a failed strict compilation
        # even if the original consumer isn't part of the focused run.
        order = list(graph.static_order())
        for name in reversed(order):
            if cases[name].compile:
                for dep in cases[name].providers:
                    cases[dep] = replace(cases[dep], compile=True)
        ordered.extend(cases[name] for name in order)
    return ordered


def select(cases: list[Case], full: bool, fixture: str | None) -> list[Case]:
    """Select a sample, full inventory or focused case and its provider closure.

    Args:
        cases: The complete inventory in dependency order.
        full: Include all fixtures.
        fixture: Optional module name or relative source path.

    Returns:
        Selected cases, with compile-only coverage extended to their providers.

    Raises:
        ValueError: A selector is ambiguous, unknown or empty.
    """
    if fixture:
        key = Path(fixture).as_posix()
        chosen = [c for c in cases if key in (c.key, c.name, c.path.name, c.path.stem)]
        if len(chosen) != 1:
            raise ValueError(f"expected exactly one fixture for {fixture!r}, found {len(chosen)}")
    else:
        chosen = [c for c in cases if full or c.sample]
    if not chosen:
        raise ValueError("empty fixture selection")
    required = {(c.root, c.name) for c in chosen}
    result = []
    for case in reversed(cases):
        if (case.root, case.name) in required:
            result.append(case)
            required.update((case.root, dep) for dep in case.providers)
    return list(reversed(result))


@dataclass(frozen=True)
class Target:
    """Checkout-local compiler and matching host inputs supplied by its level."""

    label: str
    compiler: list[str]
    env: dict[str, str]
    cc: str
    cflags: list[str]
    include: Path
    build_args: list[str]
    return_flags: tuple[str, ...] = ()


class Failure(RuntimeError):
    """A validation phase failed for one fixture."""

    def __init__(self, message: str, *, phase: str = "", status: int | None = None):
        super().__init__(message)
        self.phase = phase
        self.status = status


def fail_phase(target: Target, key: str, phase: str, proc: subprocess.CompletedProcess, reason: str) -> Failure:
    """Include the original command and diagnostics when a result violates its contract."""
    return Failure(
        f"{target.label} {key} [{phase}]\n$ {shlex.join(proc.args)}\nstatus {proc.returncode}: {reason}\n"
        f"{proc.stderr.decode('utf-8', 'replace')}\n{proc.stdout[:1024].decode('utf-8', 'replace')}",
        phase=phase, status=proc.returncode,
    )


def invoke(target: Target, key: str, phase: str, cwd: Path, args: list, *,
           status: int = 0, outputs: tuple[Path, ...] = (), diagnostics: Case | None = None,
           stdout: bytes | None = None, panic: str | None = None,
           access: tuple[str, int] | None = None) -> subprocess.CompletedProcess:
    """Run one isolated phase, keeping host warnings separate from Dea diagnostics.

    Args:
        target: Toolchain under test.
        key: Fixture path relative to the inventory.
        phase: Named phase for focused failure reports.
        cwd: Private scratch directory.
        args: Command and literal arguments.
        status: Required exit code for invocations without an expected panic.
        outputs: Files that must be newly created and nonempty.
        diagnostics: Optional semantic expectation to match.
        stdout: Optional exact expected program output.
        panic: Require an abort with this runtime failure category.
        access: Expected source basename and line of the failing access.

    Returns:
        Captured binary process output.

    Raises:
        Failure: An invocation, diagnostic, artifact or result violates the contract.
    """
    command = [str(arg) for arg in args]
    context = f"{target.label} {key} [{phase}]\n$ {shlex.join(command)}"
    for path in outputs:
        if path.exists():
            raise Failure(f"{context}\nstale output {path}")
    try:
        proc = subprocess.run(command, cwd=cwd, env=target.env, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Failure(f"{context}\n{exc}") from exc
    stderr = proc.stderr.decode("utf-8", "replace")
    errors = []
    expected = (status,)
    if panic is not None:
        # Windows UCRT abort() can exit with 3 or terminate via __fastfail.
        expected = (3, 0xC0000409) if os.name == "nt" else (-signal.SIGABRT,)
    if proc.returncode not in expected:
        errors.append("expected status " + " or ".join(map(str, expected)))
    reason = stderr.partition("\n")[0] if access is not None else stderr
    if panic is not None and (not stderr.startswith("Software Failure:") or panic not in reason):
        errors.append(f"expected Software Failure: {panic}")
    if access is not None:
        match = re.search(r"^  accessed at: (.+):([0-9]+)\r?$", stderr, re.MULTILINE)
        if not match or (os.path.basename(match[1]), int(match[2])) != access:
            errors.append(f"expected access at {access[0]}:{access[1]}")
    if stdout is not None and proc.stdout != stdout:
        errors.append(f"expected stdout {stdout!r}")
    for path in outputs:
        if not path.is_file() or not path.stat().st_size:
            errors.append(f"missing or empty output {path}")
    if diagnostics:
        messages = DIAGNOSTIC.findall(stderr)
        if diagnostics.expect == "accept":
            if Counter(messages) != Counter(("warning", code) for code in diagnostics.warnings):
                errors.append(f"expected warnings {diagnostics.warnings}, got {messages}")
        elif ("error", diagnostics.expect) not in messages:
            errors.append(f"expected error {diagnostics.expect}")
    if errors:
        raise fail_phase(target, key, phase, proc, ", ".join(errors))
    return proc


def check_case(target: Target, case: Case, scratch: Path, full: bool) -> int:
    """Check a case and compile each accepted translation unit without linking.

    Args:
        target: Selected compiler, host tool and runtime inputs.
        case: A reviewed entry in provider order.
        scratch: Private per-target root for this invocation.
        full: Exercise all runtime modes on runnable cases.

    Returns:
        Number of programs executed.

    Raises:
        Failure: An acceptance, artifact or runtime assertion failed.
    """
    work = scratch / case.root.name / case.name
    work.mkdir(parents=True)
    inputs = ["-Rp", case.root, case.name]
    accepted = case.expect == "accept"
    invoke(target, case.key, "check", work, [*target.compiler, "--check", *inputs],
           status=0 if accepted else 1, diagnostics=case)
    if not accepted:
        return 0

    source = work / "module.c"
    generated = invoke(target, case.key, "gen", work, [*target.compiler, "--gen", "-o", source, *inputs],
                       diagnostics=case, outputs=(source,))
    if not source.read_bytes().strip():
        raise fail_phase(target, case.key, "gen", generated, "blank C output")
    obj = work / "module.o"
    invoke(target, case.key, "C99", work, [
        target.cc, *target.cflags, "-std=c99", "-I", target.include, "-c", source, "-o", obj,
    ], outputs=(obj,))

    if case.compile:
        # Only previously compiled providers are visible to strict L1 compilation.
        interfaces = scratch / "interfaces" / case.root.name
        output = interfaces.joinpath(*case.name.split(".")).with_suffix(".o")
        output.parent.mkdir(exist_ok=True, parents=True)
        retained = output.with_suffix(".c")
        compiled = invoke(target, case.key, "compile", work, [
            *target.compiler, "--compile", "--keep-c", "--c-compiler", target.cc,
            "-I", interfaces, "-o", output, *inputs,
        ], outputs=(output, output.with_suffix(".l1m"), retained))
        if retained.read_bytes() != source.read_bytes():
            raise fail_phase(target, case.key, "compile", compiled, "retained C differs from --gen")

    if case.exit is None:
        return 0
    modes = MODES if full else MODES[:1]
    for name, options in modes:
        exe = work / (name + (".exe" if os.name == "nt" else ""))
        invoke(target, case.key, "build/" + name, work, [
            *target.compiler, "--build", *target.build_args, "--c-compiler", target.cc,
            *options, "-o", exe, *inputs,
        ], outputs=(exe,))
        invoke(target, case.key, "run/" + name, work, [exe], status=case.exit, stdout=b"")
    return len(modes)


def submit_runtime(pool: ThreadPoolExecutor, target: Target, fixtures: Path, scratch: Path,
                   suffix: str) -> list[Future[int]]:
    """Prepare shared inputs once and schedule one isolated job per runtime mode.

    Args:
        pool: The current target's bounded worker pool.
        target: Selected compiler and host toolchain.
        fixtures: Owning level's fixture root.
        scratch: Private per-target output directory.
        suffix: Level's source extension.

    Returns:
        Futures reporting execution counts in mode order, including the traced control.

    Raises:
        Failure: The host compiler failed to produce the foreign object.
        ValueError: A mode or probe name in the inventory is invalid.
    """
    root = fixtures / "native"
    key = "native/runtime_checks" + suffix
    with (root / "failures.toml").open("rb") as stream:
        groups = tomllib.load(stream)
    # Simple cases need only a category. Competing failures must also prove the
    # exact flushed operand sequence and the line of the access, independent of
    # where the storage was allocated or released.
    lines = None
    locations = {}
    markers = {}
    for group in groups.values():
        if not isinstance(group, dict):
            raise ValueError(f"{key}: invalid runtime failure groups")
        for name, spec in group.items():
            if not isinstance(spec, dict):
                continue
            if set(spec) != {"panic", "events"} or not isinstance(spec["events"], str):
                raise ValueError(f"{key}: invalid runtime failure {name}")
            if lines is None:
                lines = (fixtures / key).read_text(encoding="utf-8").splitlines()
            sites = [i for i, line in enumerate(lines, 1) if line.rstrip().endswith(f"// access: {name}")]
            if len(sites) != 1:
                raise ValueError(f"{key}: expected one access marker for {name}")
            locations[name] = (Path(key).name, sites[0])
            markers[name] = spec["events"].encode("ascii")
            group[name] = spec["panic"]
    if set(groups) != {"all", "tracked", "checked"} or not all(
        isinstance(group, dict) and group and all(isinstance(reason, str) and reason.strip() for reason in group.values())
        for group in groups.values()
    ):
        raise ValueError(f"{key}: invalid runtime failure groups")
    names = [name for group in groups.values() for name in group]
    if len(set(names)) != len(names) or "valid" in names:
        raise ValueError(f"{key}: duplicate or reserved probe name")
    runtime = scratch / "runtime"
    runtime.mkdir()
    foreign = root / "foreign.c"
    support = ["--c-source", foreign]
    if suffix == ".l1":
        obj = runtime / "foreign.o"
        invoke(target, key, "foreign", runtime, [
            target.cc, *target.cflags, "-std=c99", "-c", foreign, "-o", obj,
        ], outputs=(obj,))
        support = ["--foreign-object", obj]

    def check_mode(mode: str, flags: list[str]) -> int:
        """Run the valid control and only the failures guaranteed in this mode."""
        work = runtime / mode
        work.mkdir()
        exe = work / (mode + (".exe" if os.name == "nt" else ""))
        invoke(target, key, f"build/{mode}", work, [
            *target.compiler, "--build", *target.build_args, "--c-compiler", target.cc,
            *flags, *support, "-o", exe, "-Rp", root, "runtime_checks",
        ], outputs=(exe,))
        valid = invoke(target, key, f"run/{mode}/valid", work, [exe, "valid"], stdout=b"")
        if mode == "trace":
            log = work / "trace.log"
            log.write_bytes(valid.stderr)
            checker = fixtures.parent.parent / "scripts/check_trace_log.py"
            report = invoke(target, key, "triage", work, [sys.executable, checker, "--triage", log])
            allocations = re.findall(rb"op=new_alloc bytes=\d+ ptr=(\S+) action=ok", valid.stderr)
            drops = re.findall(rb"op=drop ptr=(\S+) action=free", valid.stderr)
            # The last two live allocations are the child and its parent.
            if (len(allocations) < 2 or drops[-2:] != allocations[-2:][::-1]
                    or len(drops) != len(allocations) or not all(
                        field in report.stdout for field in (b"errors=0", b"leaked_string_ptrs=0", b"leaked_object_ptrs=0")
                    )):
                raise Failure(f"{target.label} {key} [triage] {report.args} status {report.returncode}\n"
                              f"{report.stdout.decode(errors='replace')}\n{valid.stderr.decode(errors='replace')}")
            return 1

        failures = dict(groups["all"])
        if mode != "unchecked":
            failures.update(groups["tracked"])
        if mode == "checked":
            failures.update(groups["checked"])
        for name, reason in failures.items():
            invoke(target, key, f"run/{mode}/{name}", work, [exe, name], panic=reason,
                   stdout=markers.get(name), access=locations.get(name))
        return 1 + len(failures)

    return [pool.submit(check_mode, mode, flags) for mode, flags in PROBE_MODES]


def sweep(pool: ThreadPoolExecutor, target: Target, cases: list[Case], scratch: Path,
          full: bool, workers: int) -> dict[Case, Future[int]]:
    """Run independent modules concurrently, publishing providers before consumers.

    Args:
        pool: The current target's bounded worker pool.
        target: Compiler and native toolchain for every job.
        cases: Selected modules including the transitive provider closure.
        scratch: Private per-target root containing one directory per module.
        full: Exercise all modes on runnable cases.
        workers: Maximum number of outstanding module jobs.

    Returns:
        Completed futures keyed by case for reporting in inventory order.
    """
    by_name = {(case.root, case.name): case for case in cases}
    graph = TopologicalSorter()
    for case in cases:
        graph.add(case, *(by_name[case.root, dep] for dep in case.providers))
    graph.prepare()

    results = {}
    pending = {}
    ready = deque()
    while graph.is_active():
        # Give newly unblocked consumers a chance to start before the entire
        # independent backlog has been submitted.
        ready.extendleft(reversed(graph.get_ready()))
        while ready and len(pending) < workers:
            case = ready.popleft()
            future = pool.submit(check_case, target, case, scratch, full)
            pending[future] = case
            results[case] = future
        # Only the coordinator waits. A failed provider still releases its consumers
        # for independent diagnostics, just as in the serial sweep.
        finished, _ = wait(pending, return_when=FIRST_COMPLETED)
        graph.done(*(pending.pop(future) for future in finished))
    return results


def select_cleanup(cases: list[CleanupCase], full: bool, fixture: str | None) -> list[CleanupCase]:
    """Include the generated groups only in a full sweep or an explicit reproduction."""
    if not fixture:
        return cases if full else []
    if fixture == "cleanup_matrix":
        return cases
    if not fixture.startswith("cleanup_matrix/"):
        return []
    for case in cases:
        if fixture == "cleanup_matrix/" + case.name:
            return [case]
    raise ValueError(f"unknown generated case {fixture}")


def check_growth(code: str, cases: list[CleanupCase]) -> None:
    """Check individual generated C bodies before invoking the host compiler.

    Args:
        code: Generated translation unit without line directives.
        cases: Controls in this batch.

    Raises:
        Failure: Missing function, duplicated operands or multiple terminal transfers.
    """
    for case in cases:
        if not case.depth:
            continue
        match = re.search(rf"\b\w*{case.name}\w*\(void\)\s*\{{(.*?)^\}}", code, re.S | re.M)
        if not match:
            raise Failure(f"{case.name}: missing generated definition")
        calls = len(re.findall(r"\b\w*mark\w*\(", match[1]))
        returns = len(re.findall(r"\breturn\b", match[1]))
        if calls != case.depth + 1 or returns != 1:
            raise Failure(f"{case.name}: expected {case.depth + 1} marks and 1 return, got {calls} and {returns}")


def probe_return_flags(target: Target, scratch: Path, banner: str) -> tuple[str, ...]:
    """Require a working return diagnostic from Clang and GCC.

    Args:
        target: Selected C toolchain.
        scratch: Private directory for the two translation units.
        banner: Compiler version text, including vendor identification.

    Returns:
        Strict flags for the generated C check, or none on an unsupported host.

    Raises:
        Failure: A required toolchain failed either control.
    """
    flags = ("-O0", "-Werror=return-type")
    try:
        for name, body in (("complete", "return x;"), ("incomplete", "if (x) return x;")):
            path = scratch / f"{name}.c"
            obj = path.with_suffix(".o")
            path.write_text(f"int probe(int x) {{ {body} }}\n", encoding="utf-8")
            complete = name == "complete"
            proc = invoke(target, "host", name, scratch, [
                target.cc, *target.cflags, "-std=c99", *flags, "-c", path, "-o", obj,
            ], status=0 if complete else 1, outputs=(obj,) if complete else ())
            if not complete and b"return-type" not in proc.stderr:
                raise fail_phase(target, "host", name, proc, "expected a missing-return diagnostic")
    except Failure as exc:
        if re.search(r"clang|gcc|Free Software Foundation", banner, re.I):
            raise
        print(f"{target.label} strict return check unsupported on {target.cc}: {exc}", flush=True)
        return ()
    return flags


def check_cleanup(target: Target, fixtures: Path, scratch: Path, suffix: str, cases: list[CleanupCase]) -> int:
    """Check a batch of positive controls or a single marked diagnostic in isolation.

    Args:
        target: Level-specific toolchain and environment.
        fixtures: Fixture directory identifying the owning trace checker.
        scratch: Temporary directory private to this compiler.
        suffix: Language extension.
        cases: Compatible generated cases.

    Returns:
        Number of controls executed.

    Raises:
        Failure: A semantic, lowering, runtime or ownership assertion failed.
    """
    name = cases[0].name if len(cases) == 1 else "accepted_" + cases[0].name
    work = scratch / "cleanup_matrix" / name
    work.mkdir(parents=True)
    source = program(cases)
    (work / ("matrix" + suffix)).write_text(source.replace("@", ""), encoding="utf-8")
    inputs = ["-Rp", work, "matrix"]
    key = "cleanup_matrix/" + name
    rerun = key if len(cases) == 1 else "cleanup_matrix"
    try:
        if cases[0].error:
            before, _ = source.split("@")
            site = (before.count("\n") + 1, len(before.rsplit("\n", 1)[-1]) + 1)
            proc = invoke(target, key, "check", work, [*target.compiler, "--check", *inputs], status=1)
            errors = re.findall(r":(\d+):(\d+)(?:\([^)]*\))?: error: \[([A-Z]+-\d{4})\]",
                                proc.stderr.decode("utf-8", "replace"))
            expected = [(str(site[0]), str(site[1]), cases[0].error)]
            diagnostics = DIAGNOSTIC.findall(proc.stderr.decode("utf-8", "replace"))
            if errors != expected or [code for level, code in diagnostics if level == "error"] != [cases[0].error]:
                raise fail_phase(target, key, "check", proc, f"expected {expected}, got {errors}")
            return 0
        if cases[0].check_only:
            invoke(target, key, "check", work, [*target.compiler, "--check", *inputs])
            return 0
        if any(case.depth or case.strict or case.impossible for case in cases):
            path = work / "matrix.c"
            gen = invoke(target, key, "gen", work, [
                *target.compiler, "--gen", "--no-line-directives", "-o", path, *inputs,
            ], outputs=(path,))
            check_growth(path.read_text(encoding="utf-8"), cases)
            expected_warnings = sum(case.impossible for case in cases)
            if gen.stderr.count(b"[TYP-0111]") != expected_warnings:
                raise fail_phase(target, key, "gen", gen, f"expected {expected_warnings} impossible arms")
            obj = work / "matrix.o"
            invoke(target, key, "C99", work, [
                target.cc, *target.cflags, "-std=c99", *target.return_flags, "-I", target.include, "-c", path, "-o", obj,
            ], outputs=(obj,))
        exe = work / ("run.exe" if os.name == "nt" else "run")
        invoke(target, key, "build", work, [
            *target.compiler, "--build", *target.build_args, "--c-compiler", target.cc,
            "--trace-arc", "--trace-memory", "-o", exe, *inputs,
        ], outputs=(exe,))
        proc = invoke(target, key, "run", work, [exe], stdout=b"")
        trace = work / "matrix.log"
        trace.write_bytes(proc.stderr)
        checker = fixtures.parent.parent / "scripts/check_trace_log.py"
        report = invoke(target, key, "triage", work, [sys.executable, checker, "--triage", trace])
        if not all(token in report.stdout for token in (b"errors=0", b"leaked_string_ptrs=0", b"leaked_object_ptrs=0")):
            raise fail_phase(target, key, "triage", report, "expected balanced ownership")
        return len(cases)
    except Failure as exc:
        # Positive programs report the first failing control by its one-based index.
        if exc.phase == "run" and exc.status is not None and 1 <= exc.status <= len(cases):
            rerun = "cleanup_matrix/" + cases[exc.status - 1].name
        for case in cases:
            if str(exc).startswith(case.name + ":"):
                rerun = "cleanup_matrix/" + case.name
        raise Failure(f"{target.label} {rerun}\n{exc}\n{source.replace('@', '')}\n"
                      f"Rerun with --target {target.label} --fixture {rerun}") from exc


def run(targets: list[Target], fixtures: Path, suffix: str, *, jobs: int = 1,
        generated: list[CleanupCase] | None = None) -> int:
    """Drive fast, full and focused selections without sharing target artifacts.

    Args:
        targets: Independently configured compiler implementations.
        fixtures: Owning level's fixture directory.
        suffix: Level's source extension.
        jobs: Owning level's normal test concurrency limit.
        generated: Optional cleanup controls supplied by the owning level.

    Returns:
        Nonzero if the inventory or any selected target fails.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="check the entire inventory and all runtime modes")
    parser.add_argument("--fixture", help="module name or path relative to fixtures")
    parser.add_argument("--target", choices=[t.label for t in targets])
    args = parser.parse_args()
    try:
        cases = inventory(fixtures, suffix)
        runtime_only = args.fixture in ("runtime_checks", "runtime_checks" + suffix, "native/runtime_checks" + suffix)
        controls = select_cleanup(generated or [], args.full, args.fixture)
        selected = [] if runtime_only or (controls and args.fixture) else select(cases, args.full, args.fixture)
        batches = [[case] for case in controls if case.error or case.check_only]
        accepted = [case for case in controls if not case.error and not case.check_only]
        # A nonzero process status selects one case within this batch, even
        # on hosts that preserve only the low byte. Keep signal codes clear.
        batches.extend(accepted[start:start + 100] for start in range(0, len(accepted), 100))
        include_runtime = runtime_only or (args.full and not args.fixture)
        workers = min(jobs, len(selected) + len(batches) + (len(PROBE_MODES) if include_runtime else 0))
    except (OSError, ValueError) as exc:
        labels = args.target or ", ".join(target.label for target in targets)
        print(f"{labels} [inventory] {exc}", file=sys.stderr)
        return 1

    failed = False
    for target in targets:
        if args.target and target.label != args.target:
            continue
        start = perf_counter()
        compiled = executed = rejected = 0
        with tempfile.TemporaryDirectory(prefix="dea-native-") as directory:
            scratch = Path(directory)
            version_option = "-v" if Path(target.cc).stem.lower() == "tcc" else "--version"
            try:
                version = invoke(target, "host", "version", scratch, [target.cc, version_option])
            except Failure as exc:
                print(exc, file=sys.stderr)
                failed = True
                continue
            banner = (version.stdout + version.stderr).decode("utf-8", "replace").splitlines()
            print(f"{target.label} host: {target.cc} ({banner[0] if banner else 'unknown version'}) "
                  f"jobs={workers}", flush=True)
            if any(case.strict for case in controls):
                try:
                    target = replace(target, return_flags=probe_return_flags(target, scratch, "\n".join(banner)))
                except Failure as exc:
                    print(exc, file=sys.stderr)
                    failed = True
            with ThreadPoolExecutor(max_workers=workers) as pool:
                if batches:
                    started = perf_counter()
                    checks = [pool.submit(check_cleanup, target, fixtures, scratch, suffix, batch) for batch in batches]
                    for check in checks:
                        try:
                            executed += check.result()
                        except (Failure, OSError, ValueError) as exc:
                            print(exc, file=sys.stderr)
                            failed = True
                    print(f"{target.label} cleanup_matrix: cases={len(controls)} "
                          f"elapsed={perf_counter() - started:.2f}s", flush=True)
                runtime = []
                if include_runtime:
                    try:
                        runtime = submit_runtime(pool, target, fixtures, scratch, suffix)
                    except (Failure, OSError, ValueError) as exc:
                        print(f"{exc}\nRerun with --target {target.label} --fixture runtime_checks", file=sys.stderr)
                        failed = True
                results = sweep(pool, target, selected, scratch, args.full, workers)
            for case in selected:
                try:
                    executed += results[case].result()
                    if case.expect == "accept":
                        compiled += 1
                    else:
                        rejected += 1
                except (Failure, OSError) as exc:
                    flags = "--full " if args.full else ""
                    print(f"{exc}\nRerun with --target {target.label} {flags}--fixture {case.key}", file=sys.stderr)
                    failed = True
            for mode in runtime:
                try:
                    executed += mode.result()
                except (Failure, OSError, ValueError) as exc:
                    print(f"{exc}\nRerun with --target {target.label} --fixture runtime_checks", file=sys.stderr)
                    failed = True
        print(f"{target.label}: discovered={len(cases)} selected={len(selected)} "
              f"compiled={compiled} rejected={rejected} executed={executed} "
              f"elapsed={perf_counter() - start:.2f}s", flush=True)
    return int(failed)
