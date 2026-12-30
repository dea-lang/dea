#!/usr/bin/env python3
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz

"""Check the same L0 inventory independently with the Python and native compilers."""

import shutil
import sys

from test_runner_common import MONOREPO_ROOT, REPO_ROOT, TESTS_DIR, require_repo_stage2_test_env, resolve_job_count

sys.path.insert(0, str(MONOREPO_ROOT / "scripts"))
sys.path.insert(0, str(TESTS_DIR))
from dea_tooling.cleanup_cases import cleanup_cases
from dea_tooling.native_fixtures import Target, run
from tool_test_common import detect_c_compiler, resolve_tool


def main() -> int:
    """Select both checkout compilers and their shared L0 runtime."""
    python, _, build, env = require_repo_stage2_test_env("run_native_fixtures.py")
    cc = shutil.which(detect_c_compiler() or "")
    if not cc:
        raise SystemExit("Set L0_CC to a C99 compiler")
    env["PYTHONIOENCODING"] = "utf-8"
    tools = [
        ("L0-stage1", [str(python), str(REPO_ROOT / "compiler/stage1_py/l0c.py")]),
        ("L0-stage2", [str(resolve_tool(build / "bin", "l0c-stage2"))]),
    ]
    targets = [
        Target(label, command, env, cc, env.get("L0_CFLAGS", "").split(), REPO_ROOT / "compiler/shared/runtime", [])
        for label, command in tools
    ]
    try:
        jobs = resolve_job_count()
    except ValueError as exc:
        print(f"run_native_fixtures.py: {exc}", file=sys.stderr)
        return 2
    return run(targets, TESTS_DIR / "fixtures", ".l0", jobs=jobs, generated=cleanup_cases(l1=False))


if __name__ == "__main__":
    sys.exit(main())
