#!/usr/bin/env python3
#
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz
#

"""Compare L0 semantic diagnostic counts and source locations against Stage 1."""

from __future__ import annotations

from collections import Counter
import os
from pathlib import Path
import re
import subprocess
import sys

from tool_test_common import REPO_ROOT, SCRIPT_DIR, STAGE_DIR, resolve_tool

sys.path.insert(0, str(STAGE_DIR / "scripts"))
from test_runner_common import source_tree_l0c_command

HEADER = re.compile(
    r"(?:(.+):(\d+):(\d+)(?:\([^)]*\))?: )?(error|warning|note): \[([A-Z]+-\d{4})\] .*"
)
Inventory = Counter[tuple[str, str, str, int, int, int]]


def inventory(stderr: str) -> Inventory:
    """Parse diagnostics, preserving repetitions and rendered underline widths.

    Args:
        stderr: Diagnostic output from one fixture check.

    Returns:
        Counts keyed by code, severity, file, line, column and caret width.

    Raises:
        ValueError: A header, source line or underline is missing or malformed.
    """
    counts = Counter()
    lines = iter(stderr.splitlines())
    for text in lines:
        header = HEADER.fullmatch(text)
        if not header:
            raise ValueError(f"Unexpected diagnostic header {text!r}")
        path, line, column, severity, code = header.groups()
        if path is None:
            counts[code, severity, "", 0, 0, 0] += 1
            continue
        source = next(lines, "")
        carets = re.fullmatch(r"\s*\|?\s*(\^+)", next(lines, ""))
        if not re.match(r"\s*\d+ \|", source) or not carets:
            raise ValueError(f"Unexpected snippet after {text!r}")
        counts[code, severity, path.replace(os.sep, "/"), int(line), int(column), len(carets[1])] += 1
    return counts


def check(command: list[str], fixture: Path) -> tuple[int, Inventory]:
    """Run one compiler with an absolute project root shared by both stages.

    Args:
        command: Compiler invocation.
        fixture: Top-level module to analyze.

    Returns:
        Compiler exit status and diagnostic counts.

    Raises:
        AssertionError: The compiler failed unexpectedly or emitted malformed output.
    """
    result = subprocess.run(
        [*command, "--check", "-Rp", str(fixture.parent), fixture.stem],
        cwd=REPO_ROOT, env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        capture_output=True, encoding="utf-8", check=False,
    )
    try:
        counts = inventory(result.stderr)
    except ValueError as exc:
        raise AssertionError(f"{command} on {fixture}: {exc}") from exc
    if result.returncode not in (0, 1) or bool(result.returncode) != any(key[1] == "error" for key in counts):
        raise AssertionError(f"{command} on {fixture} exited {result.returncode}\n{result.stderr}")
    return result.returncode, counts


def main() -> int:
    """Compare every top-level typing and semantics fixture.

    Returns:
        A nonzero status if either stage disagrees with the other.

    Raises:
        AssertionError: A fixture group is empty or a compiler check failed unexpectedly.
    """
    build_dir = REPO_ROOT / os.environ.get("DEA_BUILD_DIR", "build/dea")
    stage1 = source_tree_l0c_command()
    stage2 = [str(resolve_tool(build_dir / "bin", "l0c-stage2"))]
    failures = 0
    total = 0
    for group in ("typing", "semantics"):
        fixtures = sorted((SCRIPT_DIR / "fixtures" / group).glob("*.l0"))
        if not fixtures:
            raise AssertionError(f"No {group} fixtures found")
        for fixture in fixtures:
            total += 1
            expected_status, expected = check(stage1, fixture)
            actual_status, actual = check(stage2, fixture)
            if expected_status != actual_status or expected != actual:
                failures += 1
                print(f"{fixture.name}: Stage 1 exit {expected_status}, Stage 2 exit {actual_status}")
                print(f"  Missing from Stage 2: {expected - actual}")
                print(f"  Extra in Stage 2: {actual - expected}")
    print(f"L0 diagnostic inventories: {total} fixtures, {failures} differences")
    return int(failures != 0)


if __name__ == "__main__":
    raise SystemExit(main())
