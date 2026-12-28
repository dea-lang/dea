#!/usr/bin/env python3
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz

"""Collect assignment baselines with one explicitly selected compiler and C toolchain.

This records diagnostics, generated C, native outcomes and optional ARC evidence.
It does not assert that the recorded compiler behavior is correct. Expected repairs
and semantic questions are documented in the accompanying report and open plans.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys

from common_probes import PROBES as COMMON


FOCUSED_COMMON = (
    "redirect_plain", "redirect_present", "redirect_absent", "param_bare", "param_paren", "param_field",
    "param_nested", "param_readonly", "pattern_assign", "pattern_source", "aliased_argument",
    "aliased_argument_first", "arc_current_occupant", "qualified_revive", "cleanup_revival_bare",
    "drop_target_rhs", "drop_target_rhs_present", "invalid_target_present", "invalid_target_absent",
    "writable_temporary_field",
)
FOCUSED_L1 = (
    "array_param", "array_param_view", "aliased_slice_argument", "array_view_explicit_effect",
    "array_view_implicit_effect", "const_implicit", "heap_array_write_index", "heap_array_write_rhs",
    "heap_array_read_index", "foreign_missing_index_exact", "foreign_missing_rhs_interior",
    "foreign_renewed_index_exact", "index_order_present", "index_snapshot", "view_escape_effect",
)
CONTROLS_COMMON = (
    "redirect_plain", "redirect_present", "redirect_absent", "param_bare", "param_readonly",
    "arc_current_occupant", "writable_valid_field",
)
CONTROLS_L1 = (
    "array_view_explicit_plain", "array_view_explicit_effect", "array_view_implicit_plain",
    "array_view_implicit_effect", "const_copy", "slice_param_ownership", "index_snapshot",
    "index_order_present", "bounds_before_absence",
)


def execute(args: list[str | Path], prefix: Path, cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess:
    """Run an isolated command and preserve both output channels.

    Args:
        args: Command and arguments.
        prefix: Output filename prefix.
        cwd: Owning language level directory.
        env: Explicit compiler environment.

    Returns:
        Completed process, with status 124 for a timeout.
    """
    command = [str(arg) for arg in args]
    try:
        result = subprocess.run(command, cwd=cwd, env=env, capture_output=True, timeout=120)
    except subprocess.TimeoutExpired as error:
        result = subprocess.CompletedProcess(command, 124, error.stdout or b"", error.stderr or b"")
    Path(str(prefix) + ".stdout").write_bytes(result.stdout)
    Path(str(prefix) + ".stderr").write_bytes(result.stderr)
    Path(str(prefix) + ".command.json").write_text(json.dumps(command, indent=2) + "\n")
    return result


def collect(name: str, files: dict[str, str], options: argparse.Namespace) -> dict:
    """Collect one source probe without prescribing the repaired behavior.

    Args:
        name: Probe name.
        files: Source files for the probe.
        options: Selected target, toolchain and output controls.

    Returns:
        Semantic, build, execution and trace observations.
    """
    level = options.repository / ("l1" if options.target == "l1" else "l0")
    compiler = level / {
        "l0-stage1": "scripts/l0c",
        "l0-stage2": "build/dea/bin/l0c-stage2",
        "l1": "build/dea/bin/l1c",
    }[options.target]
    out = options.output / name
    source = out / "source"
    source.mkdir(parents=True, exist_ok=True)
    for filename, text in files.items():
        path = source / filename
        if options.target == "l1" and path.suffix == ".l0":
            path = path.with_suffix(".l1")
        path.write_text(text.lstrip("\n"))
    env = {
        **os.environ,
        "L0_CC": str(options.cc), "L1_CC": str(options.cc), "L1_RUNTIME_CC": str(options.cc),
        "L0_CFLAGS": "", "L1_CFLAGS": "",
    }
    args = [compiler, "-Rp", source, "-Rs", level / "compiler/shared" / ("l1" if options.target == "l1" else "l0") / "stdlib"]
    if options.target == "l1":
        args.append("--no-managed-stdlib")
    result = {"target": options.target, "case": name}
    check = execute([*args, "--check", "main"], out / "check", level, env)
    result["check"] = check.returncode
    result["diagnostics"] = sorted(set(re.findall(r"(?:TYP|SEM|PAR|BE|ICE)-\d+", check.stderr.decode(errors="replace"))))
    if check.returncode == 0:
        controls = {"full": [], "basic": ["--check-basic"], "unchecked": ["--unchecked"]}[options.mode]
        if options.trace:
            controls = [*controls, "--trace-arc", "--trace-memory"]
        gen = execute([*args, *controls, "--gen", "main", "-o", out / "generated.c"], out / "gen", level, env)
        result["gen"] = gen.returncode
        native = ["--runtime-include", level / "compiler/shared/runtime"]
        if options.target == "l1":
            native = ["--runtime-lib", level / "build/dea/lib", "--runtime-include", level / "build/dea/include", "--no-auto-prepare"]
        foreign = []
        for support in sorted(source.glob("*.c")):
            obj = out / (support.stem + ".o")
            compiled = execute([options.cc, "-std=c99", "-I", level / "build/dea/include", "-c", support, "-o", obj], out / support.stem, level, env)
            if compiled.returncode:
                result["support"] = compiled.returncode
                return result
            foreign.extend(["-Cf", obj])
        built = execute([*args, *controls, *native, *foreign, "--build", "-Co=" + options.optimization, "main", "-o", out / "program"], out / "build", level, env)
        result["build"] = built.returncode
        if built.returncode == 0:
            ran = execute([out / "program"], out / "run", level, env)
            result["run"] = ran.returncode
            result["stdout"] = ran.stdout.decode(errors="replace").strip()
            result["panic"] = "\n".join(line for line in ran.stderr.decode(errors="replace").splitlines() if "panic" in line.lower() or "failure" in line.lower())
            if options.trace:
                checker = level / ("compiler/scripts/check_trace_log.py" if options.target == "l1" else "compiler/stage2_l0/scripts/check_trace_log.py")
                trace = execute([sys.executable, checker, out / "run.stderr"], out / "trace", level, env)
                result["trace"] = trace.returncode
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main() -> None:
    """Parse controls and record the selected baseline in an output directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, default=Path(__file__).resolve().parents[5])
    parser.add_argument("--target", required=True, choices=["l0-stage1", "l0-stage2", "l1"])
    parser.add_argument("--cc", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--selection", choices=["all", "focused", "controls"], default="all")
    parser.add_argument("--case", action="append", help="Exact case name, overriding --selection. Repeat to select several cases.")
    parser.add_argument("--mode", choices=["full", "basic", "unchecked"], default="full")
    parser.add_argument("--optimization", choices=["-O0", "-O2"], default="-O0")
    parser.add_argument("--trace", action="store_true")
    parser.add_argument("--jobs", type=int, default=3)
    options = parser.parse_args()
    if options.target == "l1" and options.trace and options.mode != "full":
        parser.error("The prebuilt L1 traced archive uses full checks. Collect basic and unchecked runs without --trace.")
    options.repository = options.repository.resolve()
    options.output = options.output.resolve()
    options.cc = options.cc.resolve()
    options.output.mkdir(parents=True, exist_ok=True)
    probes = dict(COMMON)
    if options.target == "l1":
        from l1_probes import PROBES as L1
        probes.update(L1)
    if not options.case and options.selection != "all":
        selected = FOCUSED_COMMON if options.selection == "focused" else CONTROLS_COMMON
        if options.target == "l1":
            selected += FOCUSED_L1 if options.selection == "focused" else CONTROLS_L1
        options.case = list(selected)
    if options.case:
        unknown = set(options.case) - probes.keys()
        if unknown:
            parser.error("Unknown cases: " + ", ".join(sorted(unknown)))
        probes = {name: probes[name] for name in options.case}
    observed = subprocess.run([str(options.cc), "--version"], capture_output=True, text=True, check=True)
    manifest = {
        "platform": platform.platform(), "target": options.target, "cc": str(options.cc),
        "cc_version": observed.stdout, "mode": options.mode, "trace": options.trace,
        "optimization": options.optimization, "cases": sorted(probes),
    }
    (options.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    with concurrent.futures.ThreadPoolExecutor(max_workers=options.jobs) as pool:
        results = list(pool.map(lambda name: collect(name, probes[name], options), sorted(probes)))
    (options.output / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    for result in results:
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
