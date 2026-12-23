# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz

"""Run native vector regression programs with both checkout compilers."""

from collections.abc import Sequence
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from test_runner_common import REPO_ROOT, require_repo_stage2_test_env, source_tree_l0c_command
from tool_test_common import resolve_tool


def check_vector_program(
    module: str,
    source: str,
    options: Sequence[str],
    failure: str | None = None,
) -> None:
    """Check a valid vector operation or a specific logical failure on both stages.

    Args:
        module: Temporary source module name.
        source: Complete test program.
        options: Mode, support source and search root options.
        failure: Required runtime error text, or None for successful execution.

    Raises:
        AssertionError: A compiler returned an unexpected result.
    """
    _, _, build, env = require_repo_stage2_test_env("vector_test_support.py")
    compilers = [source_tree_l0c_command(), [str(resolve_tool(build / "bin", "l0c-stage2"))]]
    for stage, compiler in enumerate(compilers, start=1):
        with tempfile.TemporaryDirectory(prefix="l0_vector.") as directory:
            (Path(directory) / f"{module}.l0").write_text(textwrap.dedent(source), encoding="utf-8")
            result = subprocess.run(
                [*compiler, "--project-root", directory, *options, "--run", module],
                cwd=REPO_ROOT, env=env, text=True, encoding="utf-8", capture_output=True,
            )
            output = result.stdout + result.stderr
            if (result.returncode == 0) != (failure is None) or (failure and failure not in output):
                raise AssertionError(
                    f"L0 Stage {stage} {module} expected {failure or 'success'}, "
                    f"got status {result.returncode}: {result.args}\n{output}"
                )
