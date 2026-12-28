#!/usr/bin/env python3
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz

"""Replay the matched Stage 2 assignment benchmark in a temporary directory."""

from __future__ import annotations

import argparse
import concurrent.futures
import csv
import os
import random
import shutil
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]


def extract_baseline(directory: Path) -> Path:
    """Export the L0 inputs immediately preceding the prototype attachment.

    Args:
        directory: Scratch directory shared by both variants.

    Returns:
        The extracted L0 root, including the original workloads.

    Raises:
        RuntimeError: The experiment's introduction is missing from local history.
        subprocess.CalledProcessError: Git history lookup or export failed.
    """
    # The attachment left the compiler inputs unchanged. Use its parent so a
    # squash with the production implementation cannot change the stock build.
    parents = subprocess.check_output(
        ["git", "log", "-1", "--diff-filter=A", "--format=%P", "--",
         (HERE / "initial.patch").relative_to(ROOT)],
        cwd=ROOT, text=True,
    ).split()
    if not parents:
        raise RuntimeError("Replay needs Git history through the introduction of initial.patch and its parent")
    archive = directory / "baseline.tar"
    subprocess.run(
        ["git", "archive", "--output", archive, parents[0], "l0/compiler/stage1_py",
         "l0/compiler/shared", "l0/compiler/stage2_l0/src", "l0/compiler/stage2_l0/support", "l0/examples"],
        cwd=ROOT, check=True,
    )
    with tarfile.open(archive) as snapshot:
        snapshot.extractall(directory / "baseline", filter="data")
    return directory / "baseline/l0"


def prepare(directory: Path, variant: str, level: Path, env: dict[str, str]) -> tuple[Path, Path]:
    """Generate the unchanged Stage 2 program with a private Stage 1 and header.

    Args:
        directory: Empty scratch directory for this variant.
        variant: Stock, initial or optimized lowering.
        level: Shared L0 baseline extracted from the experiment tree.
        env: Compiler environment for that baseline.

    Returns:
        The generated C file and the matching runtime include directory.

    Raises:
        RuntimeError: The source snapshot no longer matches the experiment.
        subprocess.CalledProcessError: A patch or the compiler failed.
    """
    home = directory / "l0/compiler"
    stage1 = home / "stage1_py"
    runtime = home / "shared/runtime"
    for dest in (stage1, runtime):
        shutil.copytree(
            level / "compiler" / dest.relative_to(home),
            dest,
            ignore=shutil.ignore_patterns("tests", "__pycache__", ".pytest_cache"),
        )
    patches = {"stock": (), "initial": ("initial",), "optimized": ("initial", "optimize")}
    for name in patches[variant]:
        subprocess.run(
            [
                "git", "apply", "--no-index", "--include=l0/compiler/stage1_py/*",
                "--include=l0/compiler/shared/runtime/*", HERE / f"{name}.patch",
            ],
            cwd=directory,
            check=True,
        )

    # Recreate the matched out-of-line pointer checker and the shared initial guard helpers.
    header = runtime / "l0_runtime.h"
    text = header.read_text()
    helpers = [] if variant == "optimized" else ["void *_rt_check_ptr_site"]
    if variant == "initial":
        helpers.extend(["void *_tf_ptr", "void *_tf_index", "void *_tf_use", "void _tf_bind", "_tf_guard _tf_watch"])
    for helper in helpers:
        key = f"static inline {helper}("
        if text.count(key) != 1:
            raise RuntimeError(f"Expected exactly one definition of {helper}")
        text = text.replace(key, f"static __attribute__((noinline)) {helper}(")
    header.write_text(text)
    output = directory / "compiler.c"
    subprocess.run(
        [sys.executable, stage1 / "l0c.py", "-Rp", level / "compiler/stage2_l0/src",
         "-Rs", level / "compiler/shared/l0/stdlib", "--gen", "l0c", "-o", output],
        cwd=level,
        env=env,
        check=True,
    )
    count = output.read_bytes().count(b"_tf_bind(")
    print(f"{variant} generated {output.stat().st_size} bytes and {count} guards", file=sys.stderr)
    if count != {"stock": 0, "initial": 423, "optimized": 85}[variant]:
        raise RuntimeError("Stage 2 guard count differs from the measured snapshot")
    return output, runtime


def main() -> None:
    """Build and time a matched pair, writing fresh sample rows to standard output.

    Raises:
        RuntimeError: A measured output is missing or differs from the reference.
        subprocess.CalledProcessError: Generation or compilation failed.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", required=True, help="Clang supporting --no-default-config")
    parser.add_argument("--variant", choices=("initial", "optimized"), default="optimized")
    parser.add_argument("--mode", choices=("basic", "full"), default="basic")
    parser.add_argument("--workload", choices=("hamurabi", "self"), default="hamurabi")
    parser.add_argument("--pairs", type=int)
    parser.add_argument("--seed", type=int, default=3107)
    parser.add_argument("--generate-only", action="store_true")
    args = parser.parse_args()
    default_pairs = {
        ("initial", "hamurabi"): 10, ("initial", "self"): 3,
        ("optimized", "hamurabi"): 20 if args.mode == "basic" else 12,
        ("optimized", "self"): 8 if args.mode == "basic" else 4,
    }
    pairs = default_pairs[args.variant, args.workload] if args.pairs is None else args.pairs
    if pairs < 1:
        parser.error("--pairs must be positive")
    subprocess.run([args.cc, "--version"], stdout=sys.stderr, check=True)
    with tempfile.TemporaryDirectory(prefix="assignment-replay-") as tmp:
        folder = Path(tmp)
        level = extract_baseline(folder)
        env = dict(os.environ, L0_HOME=str(level / "compiler"), L0_CFLAGS="", L0_CC=args.cc, PYTHONDONTWRITEBYTECODE="1")
        order = ["stock", args.variant]
        inputs = {v: prepare(folder / v, v, level, env) for v in order}
        if args.generate_only:
            return

        flags = ["-D_RT_QUARANTINE_MAX_COUNT=256"]
        if args.mode == "basic":
            flags.append("-DL0_RT_CHECK_BASIC")
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            jobs = [
                pool.submit(
                    subprocess.run,
                    [
                        args.cc, "--no-default-config", "-std=c99", "-O2", "-I", inc, *flags, c_file,
                        level / "compiler/stage2_l0/support/compiler_filesystem.c", "-o", folder / v / "stage2",
                    ],
                    cwd=level,
                    env=env,
                    check=True,
                )
                for v, (c_file, inc) in inputs.items()
            ]
            for job in jobs:
                job.result()
        if sys.platform == "darwin":
            for v in order:
                subprocess.run(["/usr/bin/size", "-m", folder / v / "stage2"], stdout=sys.stderr, check=True)

        output = folder / "result.c"
        source = level / "compiler/stage2_l0/src"
        stdlib = level / "compiler/shared/l0/stdlib"
        project, module = (source, "l0c") if args.workload == "self" else (level / "examples", "hamurabi")
        warmups = 2 if args.variant == "optimized" and args.workload == "hamurabi" else 1
        rng = random.Random(args.seed)
        writer = csv.writer(sys.stdout)
        writer.writerow(["pair", "first", "stock_ms", f"{args.variant}_ms", "delta_pct"])
        reference = None
        deltas = []
        for i in range(-warmups, pairs):
            if i % 2 == 0:
                rng.shuffle(order)
            sequence = order if i % 2 == 0 else order[::-1]
            elapsed = {}
            for v in sequence:
                output.unlink(missing_ok=True)
                command = [folder / v / "stage2", "-Rp", project, "-Rs", stdlib, "--gen", module, "-o", output]
                start = time.monotonic_ns()
                subprocess.run(command, cwd=level, env=env, check=True, capture_output=True)
                elapsed[v] = (time.monotonic_ns() - start) / 1e6
                payload = output.read_bytes()
                if reference is None:
                    reference = payload
                if not payload or payload != reference:
                    raise RuntimeError(f"{v} emitted different or empty C for {module}")
            if i >= 0:
                delta = 100 * (elapsed[args.variant] / elapsed["stock"] - 1)
                writer.writerow([i, sequence[0], elapsed["stock"], elapsed[args.variant], delta])
                deltas.append(delta)
        print(f"Paired median {statistics.median(deltas):+.3f}%", file=sys.stderr)


if __name__ == "__main__":
    main()
