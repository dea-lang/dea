#!/usr/bin/env python3
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz

"""Validate the L1 semantic fixtures with the current checkout's compiler."""

import sys

from test_runner_common import MONOREPO_ROOT, TESTS_DIR, require_repo_test_env, resolve_job_count

sys.path.insert(0, str(MONOREPO_ROOT / "scripts"))
sys.path.insert(0, str(TESTS_DIR))
from dea_tooling.cleanup_cases import cleanup_cases
from dea_tooling.native_fixtures import Target, run
from l1c_compile_only_test import resolve_host_c_compiler, resolve_tool
from support.driver_inputs import native_driver_args


def main() -> int:
    """Select the canonical L1 launcher and matching development runtime."""
    _, _, build, env = require_repo_test_env("run_native_fixtures.py")
    compiler = resolve_tool(build / "bin/l1c")
    cc = resolve_host_c_compiler()
    target = Target("L1", [str(compiler)], env, cc, env.get("L1_CFLAGS", "").split(),
                    build / "include", native_driver_args(compiler, cc))
    try:
        jobs = resolve_job_count()
    except ValueError as exc:
        print(f"run_native_fixtures.py: {exc}", file=sys.stderr)
        return 2
    return run([target], TESTS_DIR / "fixtures", ".l1", jobs=jobs, generated=cleanup_cases(l1=True))


if __name__ == "__main__":
    sys.exit(main())
