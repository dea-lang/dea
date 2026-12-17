#!/usr/bin/env python3
#
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz
#

"""Shared helpers for L1 test runners."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import threading
from contextlib import ExitStack
from dataclasses import dataclass
from typing import BinaryIO, Iterable

MONOREPO_SCRIPTS_ROOT = Path(__file__).resolve().parents[3] / "scripts"
L1_SCRIPTS_ROOT = Path(__file__).resolve().parents[2] / "scripts"
for scripts_root in (MONOREPO_SCRIPTS_ROOT, L1_SCRIPTS_ROOT):
    if str(scripts_root) not in sys.path:
        sys.path.insert(0, str(scripts_root))

from dea_tooling.bootstrap import resolve_bootstrap_compiler, wrapper_command
from build_l1c import compiler_support_args, compiler_support_build_env


DEFAULT_MAX_JOBS = 12
CAPTURE_CHUNK_SIZE = 64 * 1024
SCRIPT_DIR = Path(__file__).resolve().parent
COMPILER_DIR = SCRIPT_DIR.parent
REPO_ROOT = COMPILER_DIR.parent
MONOREPO_ROOT = REPO_ROOT.parent
TESTS_DIR = COMPILER_DIR / "tests"
L1_BUILD_DIR_ENV = "L1_BUILD_DIR"
DEFAULT_L1_BUILD_DIR = "build/dea"
L1_BOOTSTRAP_L0C_ENV = "L1_BOOTSTRAP_L0C"
TRACE_EXCLUDED_TESTS: set[str] = set()
TRACE_SLOW_TESTS: set[str] = {"math_runtime_compile_test"}
CI_ONLY_NORMAL_TESTS = frozenset(
    {
        "l1c_arc_trace_regression_test.py",
        "l1c_installed_preparation_test.py",
        "l1c_preparation_test.py",
        "preparation_ownership_test.py",
        "slice_trace_test",
        "math_runtime_compile_test",
        "mul_runtime_compile_test",
        "preparation_identity_test.py",
    }
)
MATH_RUNTIME_FIXTURE_DIR = TESTS_DIR / "fixtures" / "math_runtime"
# Tests whose imported implementation modules require the preparation C ABI.
# A new dependency must be listed here; omitting one fails at native linking.
PREPARATION_SUPPORT_TESTS = frozenset({
    "l1c_lib_test", "link_driver_test", "math_runtime_compile_test",
    "mul_runtime_compile_test", "preparation_test", "slice_trace_test",
    "filesystem_runtime_test", "directory_runtime_test", "dependency_report_test", "format_test",
})


def repo_venv_bin_dir() -> Path:
    """Return the repo-local virtualenv executable directory for the host platform."""

    candidates = [
        MONOREPO_ROOT / ".venv" / "bin",
        MONOREPO_ROOT / ".venv" / "Scripts",
    ]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return candidates[1] if os.name == "nt" else candidates[0]


REPO_VENV_BIN = repo_venv_bin_dir()


def _repo_venv_python() -> Path:
    """Return the Python executable inside the repo-local virtualenv."""

    if REPO_VENV_BIN.name == "Scripts":
        return REPO_VENV_BIN / "python.exe"
    exe = REPO_VENV_BIN / "python.exe"
    if exe.is_file():
        return exe
    return REPO_VENV_BIN / "python"


REPO_VENV_PYTHON = _repo_venv_python()


@dataclass(frozen=True)
class TestCase:
    """One discovered L1 test case."""

    index: int
    name: str
    path: Path
    kind: str


@dataclass(frozen=True)
class ChildTraceFixture:
    """One opt-in child executable with required trace event families."""

    index: int
    name: str
    path: Path
    parent_test: str
    required_families: frozenset[str]


CHILD_TRACE_FIXTURES = (
    ChildTraceFixture(
        0, "math_int_trace_main", MATH_RUNTIME_FIXTURE_DIR / "math_int_trace_main.l1",
        "math_runtime_compile_test", frozenset({"mem", "arc"}),
    ),
    ChildTraceFixture(
        1, "wide_math_main", MATH_RUNTIME_FIXTURE_DIR / "wide_math_main.l1",
        "math_runtime_compile_test", frozenset({"arc"}),
    ),
    ChildTraceFixture(
        2, "os_error_main", TESTS_DIR / "fixtures/os_runtime/os_error_main.l1",
        "os_runtime_test.py", frozenset({"mem", "arc"}),
    ),
    ChildTraceFixture(
        3, "filesystem_main", TESTS_DIR / "fixtures/filesystem_runtime/filesystem_main.l1",
        "filesystem_runtime_test", frozenset({"mem", "arc"}),
    ),
    ChildTraceFixture(
        4, "directory_main", TESTS_DIR / "fixtures/filesystem_runtime/directory_main.l1",
        "directory_runtime_test", frozenset({"mem", "arc"}),
    ),
    ChildTraceFixture(
        5, "bytes_main", TESTS_DIR / "fixtures/bytes/bytes_main.l1",
        "bytes_test.py", frozenset({"mem", "arc"}),
    ),
    ChildTraceFixture(
        6, "format_main", TESTS_DIR / "fixtures/driver/format_main.l1",
        "format_test", frozenset({"mem", "arc"}),
    ),
    ChildTraceFixture(
        7, "file_main", TESTS_DIR / "fixtures/file_runtime/file_main.l1",
        "file_runtime_test.py", frozenset({"mem", "arc"}),
    ),
    ChildTraceFixture(
        8, "range_action_main", TESTS_DIR / "fixtures/bytes/range_action_main.l1",
        "byte_buffer_range_action_test.py", frozenset({"mem", "arc"}),
    ),
    ChildTraceFixture(
        9, "entropy_main", TESTS_DIR / "fixtures/entropy_runtime/entropy_main.l1",
        "entropy_runtime_test.py", frozenset({"mem", "arc"}),
    ),
    ChildTraceFixture(
        10, "temp_main", TESTS_DIR / "fixtures/temp_runtime/temp_main.l1",
        "temp_runtime_test.py", frozenset({"mem", "arc"}),
    ),
    ChildTraceFixture(
        11, "pipe_main", TESTS_DIR / "fixtures/process_runtime/pipe_main.l1",
        "process_runtime_test.py", frozenset({"mem", "arc"}),
    ),
    ChildTraceFixture(
        12, "process_main", TESTS_DIR / "fixtures/process_runtime/process_main.l1",
        "process_runtime_test.py", frozenset({"mem", "arc"}),
    ),
    ChildTraceFixture(
        13, "source_indexer", TESTS_DIR / "fixtures/stabilization/source_indexer.l1",
        "stabilization_test.py", frozenset({"mem", "arc"}),
    ),
    ChildTraceFixture(
        14, "binary_copier", TESTS_DIR / "fixtures/stabilization/binary_copier.l1",
        "stabilization_test.py", frozenset({"mem", "arc"}),
    ),
)


@dataclass(frozen=True)
class CommandResult:
    """Captured subprocess result."""

    returncode: int
    output: str


@dataclass(frozen=True)
class CapturedProcessResult:
    """Result of a subprocess streamed directly into artifact files."""

    args: list[str]
    returncode: int
    stdout_path: Path | None
    stderr_path: Path | None
    stdout_bytes: int
    stderr_bytes: int


def prepend_path(existing_path: str, entries: list[Path]) -> str:
    """Return `existing_path` with `entries` prepended once each."""

    ordered: list[str] = []
    seen: set[str] = set()

    for entry in entries:
        text = str(entry)
        if text and text not in seen:
            ordered.append(text)
            seen.add(text)

    for entry in existing_path.split(os.pathsep):
        if entry and entry not in seen:
            ordered.append(entry)
            seen.add(entry)

    return os.pathsep.join(ordered)


def resolve_l1_build_dir_text() -> str:
    """Return the effective repo-local L1 build directory text."""

    from_env = os.environ.get(L1_BUILD_DIR_ENV, "").strip()
    if from_env:
        return from_env
    return DEFAULT_L1_BUILD_DIR


def resolve_repo_path(path_text: str) -> Path:
    """Resolve one repo-relative or absolute path text against the repo root."""

    raw_path = Path(path_text)
    if raw_path.is_absolute():
        return raw_path.resolve(strict=False)
    return (REPO_ROOT / raw_path).resolve(strict=False)


def resolve_l1_build_dir() -> tuple[str, Path]:
    """Return the effective `L1_BUILD_DIR` text plus resolved path."""

    build_dir_text = resolve_l1_build_dir_text()
    return build_dir_text, resolve_repo_path(build_dir_text)


def bootstrap_command() -> list[str]:
    """Return the command used to invoke the upstream `l0c` bootstrap compiler for implementation tests."""

    _, command = resolve_bootstrap_compiler(
        override_text=os.environ.get(L1_BOOTSTRAP_L0C_ENV),
        default_path=MONOREPO_ROOT / "l0" / "build" / "dea" / "bin" / "l0c-stage2",
        env_var_name=L1_BOOTSTRAP_L0C_ENV,
        setup_hint="run `make -C l0 use-dev-stage2`",
    )
    return command


def build_repo_test_env(build_dir_text: str, build_dir: Path) -> dict[str, str]:
    """Return the sanitized repo-local environment for L1 implementation tests."""

    env = os.environ.copy()
    env.pop("L1_TEST_COMPILER", None)
    env[L1_BUILD_DIR_ENV] = build_dir_text
    env.pop("L0_HOME", None)
    env.pop("L0_SYSTEM", None)
    env.pop("L0_RUNTIME_INCLUDE", None)
    env.pop("L0_RUNTIME_LIB", None)
    env["L1_HOME"] = str(REPO_ROOT / "compiler")
    env.pop("L1_SYSTEM", None)
    env.pop("L1_RUNTIME_INCLUDE", None)
    env.pop("L1_RUNTIME_LIB", None)
    env["PATH"] = prepend_path(env.get("PATH", ""), [REPO_VENV_BIN, build_dir / "bin"])
    return compiler_support_build_env(env)


def require_repo_test_env(entrypoint_name: str) -> tuple[Path, str, Path, dict[str, str]]:
    """Return the repo-local Python path, build dir, and sanitized env."""

    if not REPO_VENV_PYTHON.is_file():
        raise RuntimeError(
            f"{entrypoint_name}: missing repo virtual environment at {REPO_VENV_PYTHON}; run `make venv`"
        )

    build_dir_text, build_dir = resolve_l1_build_dir()
    compiler_wrapper = build_dir / "bin" / "l1c"
    env_script = build_dir / "bin" / "l1-env.sh"
    if not compiler_wrapper.is_file() or not env_script.is_file():
        raise RuntimeError(
            f"{entrypoint_name}: missing repo-local L1 tools under {build_dir}; "
            f"run `make L1_BUILD_DIR={build_dir_text} build`"
        )

    return (
        REPO_VENV_PYTHON,
        build_dir_text,
        build_dir,
        build_repo_test_env(build_dir_text, build_dir),
    )


def discover_compiler_tests() -> list[TestCase]:
    """Return discovered L1 implementation tests in deterministic order."""

    cases: list[TestCase] = []
    index = 0
    for path in sorted(TESTS_DIR.glob("*.l0")):
        cases.append(TestCase(index=index, name=path.stem, path=path, kind="l0"))
        index += 1
    for path in sorted(TESTS_DIR.glob("*_test.py")):
        cases.append(TestCase(index=index, name=path.name, path=path, kind="python"))
        index += 1
    return cases


def discover_trace_l0_tests(*, include_slow: bool = False) -> list[TestCase]:
    """Return trace-eligible `.l0` L1 implementation tests in deterministic order."""

    filtered = [
        case
        for case in discover_compiler_tests()
        if case.kind == "l0"
        and case.name not in TRACE_EXCLUDED_TESTS
        and (include_slow or case.name not in TRACE_SLOW_TESTS)
    ]
    return [
        TestCase(index=index, name=case.name, path=case.path, kind=case.kind)
        for index, case in enumerate(filtered)
    ]


def resolve_job_count() -> int:
    """Return the worker count for the normal L1 test runner."""

    jobs_text = os.environ.get("L1_TEST_JOBS", "").strip()
    if jobs_text:
        try:
            jobs = int(jobs_text)
        except ValueError as exc:
            raise ValueError(f"L1_TEST_JOBS must be a positive integer, got {jobs_text!r}") from exc
        if jobs < 1:
            raise ValueError(f"L1_TEST_JOBS must be a positive integer, got {jobs_text!r}")
        return jobs

    cpu_count = os.cpu_count() or 1
    return max(1, min(cpu_count, DEFAULT_MAX_JOBS))


def resolve_trace_job_count() -> int:
    """Return the worker count for the L1 trace runner."""

    jobs_text = os.environ.get("L1_TRACE_TEST_JOBS", "").strip()
    if jobs_text:
        try:
            jobs = int(jobs_text)
        except ValueError as exc:
            raise ValueError(f"L1_TRACE_TEST_JOBS must be a positive integer, got {jobs_text!r}") from exc
        if jobs < 1:
            raise ValueError(f"L1_TRACE_TEST_JOBS must be a positive integer, got {jobs_text!r}")
        return jobs
    return resolve_job_count()


def compiler_test_support_args(test_path: Path) -> list[str]:
    """Return the declared native support dependencies of an implementation test.

    Args:
        test_path: Top-level implementation test selected by a runner.

    Returns:
        Structured C source arguments shared by normal and trace invocations.
    """

    return compiler_support_args(preparation=test_path.stem in PREPARATION_SUPPORT_TESTS)


def build_normal_test_command(case: TestCase, build_dir: Path) -> list[str]:
    """Return the subprocess command for one normal L1 implementation test."""

    if case.kind == "l0":
        return [
            *bootstrap_command(),
            "--project-root",
            "compiler/src",
            "--run",
            *compiler_test_support_args(case.path),
            str(case.path),
        ]
    if case.kind == "python":
        return [str(REPO_VENV_PYTHON), str(case.path)]
    raise ValueError(f"Unsupported test kind: {case.kind}")


def run_combined_output(command: list[str], *, env: dict[str, str] | None = None) -> CommandResult:
    """Run one subprocess and capture stdout/stderr as one stream."""

    completed = subprocess.run(
        command,
        cwd=REPO_ROOT,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return CommandResult(returncode=completed.returncode, output=completed.stdout)


def run_captured_binary_output(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str] | None = None,
    stdout_path: Path | None = None,
    stderr_path: Path | None = None,
) -> CapturedProcessResult:
    """Run one subprocess and stream its binary output into final artifacts."""

    for artifact_path in (stdout_path, stderr_path):
        if artifact_path is not None:
            artifact_path.parent.mkdir(parents=True, exist_ok=True)

    byte_counts = [0, 0]
    drain_errors: list[BaseException] = []

    def drain(stream: BinaryIO, artifact_file: BinaryIO, count_index: int) -> None:
        try:
            with stream:
                while chunk := stream.read(CAPTURE_CHUNK_SIZE):
                    artifact_file.write(chunk)
                    byte_counts[count_index] += len(chunk)
        except BaseException as exc:  # Propagate drainer failures on the caller thread.
            drain_errors.append(exc)

    with ExitStack() as stack:
        stdout_file = stack.enter_context(stdout_path.open("wb")) if stdout_path is not None else None
        stderr_file = stack.enter_context(stderr_path.open("wb")) if stderr_path is not None else None
        process = subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE if stdout_file is not None else subprocess.DEVNULL,
            stderr=subprocess.PIPE if stderr_file is not None else subprocess.DEVNULL,
        )

        drainers: list[threading.Thread] = []
        for stream, artifact_file, count_index in (
            (process.stdout, stdout_file, 0),
            (process.stderr, stderr_file, 1),
        ):
            if stream is None or artifact_file is None:
                continue
            drainer = threading.Thread(target=drain, args=(stream, artifact_file, count_index))
            drainer.start()
            drainers.append(drainer)

        returncode = process.wait()
        for drainer in drainers:
            drainer.join()
        if drain_errors:
            raise OSError(f"failed to drain captured process output: {drain_errors[0]}")

    return CapturedProcessResult(
        args=command,
        returncode=returncode,
        stdout_path=stdout_path,
        stderr_path=stderr_path,
        stdout_bytes=byte_counts[0],
        stderr_bytes=byte_counts[1],
    )


def print_output_block(text: str) -> None:
    """Print captured output without losing the final line."""

    if not text:
        return

    sys.stdout.write(text)
    if not text.endswith("\n"):
        sys.stdout.write("\n")


def first_lines(text: str, limit: int) -> str:
    """Return at most `limit` lines from `text`."""

    lines = text.splitlines()
    if len(lines) <= limit:
        return text
    return "\n".join(lines[:limit]) + "\n"


def summarize_failures(results: Iterable[TestCase]) -> str:
    """Return a stable one-line failed-test summary."""

    names = [result.name for result in results]
    if not names:
        return ""
    return " ".join(names)
