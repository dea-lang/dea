#!/usr/bin/env python3
#
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz
#

"""End-to-end coverage for L1 multi-CU build/run orchestration."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from support.compiler_subject import selected_compiler
import shutil
import subprocess
import sys
import tempfile
import textwrap

from support.driver_inputs import native_driver_args

REPO_ROOT = Path(__file__).resolve().parents[3]
L1_ROOT = REPO_ROOT / "l1"
SEPARATE_FIXTURES = (
    L1_ROOT
    / "compiler"
    / "tests"
    / "fixtures"
    / "separate_compilation"
)
DRIVER_FIXTURES = (
    L1_ROOT / "compiler" / "tests" / "fixtures" / "driver"
)


class MultiCuFailure(RuntimeError):
    """Raised when one orchestration assertion fails."""


def resolve_tool(base: Path) -> Path:
    """Return a host-compatible compiler launcher path."""

    if os.name == "nt":
        for candidate in (base.with_suffix(".cmd"), base.with_suffix(".exe"), base):
            if candidate.is_file():
                return candidate
        return base.with_suffix(".cmd")
    return base


def stage1_compiler() -> Path:
    """Return the repo-local L1 compiler."""

    build_dir = Path(os.environ.get("L1_BUILD_DIR", "build/dea"))
    if not build_dir.is_absolute():
        build_dir = L1_ROOT / build_dir
    return resolve_tool(selected_compiler(build_dir / "bin" / "l1c"))


def real_c_compiler() -> str:
    """Return a non-TinyCC compiler suitable for reusable foreign objects."""

    for configured in (
        os.environ.get("L1_RUNTIME_CC", "").strip(),
        os.environ.get("CC", "").strip(),
    ):
        if configured:
            resolved = shutil.which(configured)
            if resolved is None:
                raise MultiCuFailure(f"configured C compiler was not found: {configured}")
            return resolved
    for candidate in ("clang", "gcc", "cc"):
        resolved = shutil.which(candidate)
        if resolved is not None:
            return resolved
    raise MultiCuFailure("multi-CU test requires clang, gcc, or cc")


def run(
    args: list[str | Path],
    *,
    cwd: Path,
    env: dict[str, str],
) -> subprocess.CompletedProcess[str]:
    """Run one captured command."""

    return subprocess.run(
        [str(arg) for arg in args],
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def require_status(
    completed: subprocess.CompletedProcess[str],
    expected: int,
    context: str,
) -> None:
    """Require one exact command status with captured failure context."""

    if completed.returncode != expected:
        raise MultiCuFailure(
            f"{context} returned {completed.returncode}, expected {expected}\n"
            f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
        )


def compiler_command(
    compiler: Path,
    cc: str,
    mode: str,
    root: Path,
    module: str,
    *extra: str | Path,
) -> list[str | Path]:
    """Return one build/run compiler command."""

    return [
        compiler,
        mode,
        *native_driver_args(compiler, cc),
        "--project-root",
        root,
        "--c-compiler",
        cc,
        *extra,
        module,
    ]


def compile_module(
    compiler: Path,
    cc: str,
    env: dict[str, str],
    source_root: Path,
    artifact_root: Path,
    module: str,
    *,
    interface_root: Path | None = None,
    keep_c: bool = False,
) -> Path:
    """Compile one module to its canonical artifact-root object."""

    object_path = artifact_root.joinpath(*module.split(".")).with_suffix(".o")
    args: list[str | Path] = [
        compiler,
        "--compile",
        "--project-root",
        source_root,
        "--c-compiler",
        cc,
        "--output",
        object_path,
    ]
    if interface_root is not None:
        args.extend(["--interface-path", interface_root])
    if keep_c:
        args.append("--keep-c")
    args.append(module)
    completed = run(args, cwd=REPO_ROOT, env=env)
    require_status(completed, 0, f"compile-only {module}")
    return object_path


def compile_foreign(cc: str, source: Path, output: Path, env: dict[str, str]) -> None:
    """Compile one caller-asserted foreign object."""

    output.parent.mkdir(parents=True, exist_ok=True)
    completed = run([cc, "-c", source, "-o", output], cwd=REPO_ROOT, env=env)
    require_status(completed, 0, f"foreign compile {source.name}")


def write_module(root: Path, module: str, body: str) -> None:
    """Write one temporary canonical L1 source module."""

    path = root.joinpath(*module.split(".")).with_suffix(".l1")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(body), encoding="utf-8")


def require_no_workspaces(temp_parent: Path, context: str) -> None:
    """Require complete invocation-workspace cleanup."""

    leftovers = sorted(temp_parent.glob(".l1c-*-workspace-*"))
    if leftovers:
        raise MultiCuFailure(
            f"{context} retained workspace(s): "
            + ", ".join(str(path) for path in leftovers)
        )


def write_launch_failure_compiler(root: Path, real_cc: str) -> Path:
    """Write a compiler that emits a regular non-executable final output."""

    bin_dir = root / "launch-failure-bin"
    bin_dir.mkdir()
    script = bin_dir / ("gcc.py" if os.name == "nt" else "gcc")
    script.write_text(
        textwrap.dedent(
            f"""\
            #!{sys.executable}
            import os
            from pathlib import Path
            import subprocess
            import sys

            args = sys.argv[1:]
            if "-c" in args or any(arg.lower() == "/c" for arg in args):
                raise SystemExit(subprocess.run([{real_cc!r}, *args], check=False).returncode)
            output = ""
            for index, arg in enumerate(args):
                if arg == "-o" and index + 1 < len(args):
                    output = args[index + 1]
                elif arg.lower().startswith("/fe:"):
                    output = arg[4:]
            if not output:
                raise SystemExit(91)
            path = Path(output)
            path.write_bytes(b"not executable")
            if os.name != "nt":
                path.chmod(0o600)
            raise SystemExit(0)
            """
        ),
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | 0o111)
    if os.name != "nt":
        return script
    launcher = bin_dir / "gcc.cmd"
    launcher.write_text(f'@echo off\r\n"{sys.executable}" "{script}" %*\r\n')
    return launcher


def write_source_mutating_compiler(
    root: Path,
    real_cc: str,
    consumer_source: Path,
) -> Path:
    """Write a compiler proxy that invalidates a downstream source mid-fan-out."""

    bin_dir = root / "source-mutating-bin"
    bin_dir.mkdir()
    script = bin_dir / ("gcc.py" if os.name == "nt" else "gcc")
    invalid_consumer = textwrap.dedent(
        """
        module boundary.consumer;
        import boundary.provider;
        func value() -> int { return missing_symbol(); }
        """
    )
    script.write_text(
        textwrap.dedent(
            f"""\
            #!{sys.executable}
            from pathlib import Path
            import subprocess
            import sys

            args = sys.argv[1:]
            completed = subprocess.run([{real_cc!r}, *args], check=False)
            compiling = "-c" in args or any(arg.lower() == "/c" for arg in args)
            if completed.returncode == 0 and compiling:
                inputs = [Path(arg) for arg in args if arg.endswith(".c")]
                if any(path.name == "provider.c" for path in inputs):
                    Path({str(consumer_source)!r}).write_text(
                        {invalid_consumer!r}, encoding="utf-8"
                    )
            raise SystemExit(completed.returncode)
            """
        ),
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | 0o111)
    if os.name != "nt":
        return script
    launcher = bin_dir / "gcc.cmd"
    launcher.write_text(f'@echo off\r\n"{sys.executable}" "{script}" %*\r\n')
    return launcher


def write_invocation_marker_compiler(root: Path, marker: Path) -> Path:
    """Write a compiler proxy that records any unexpected invocation."""

    bin_dir = root / "preflight-marker-bin"
    bin_dir.mkdir()
    script = bin_dir / ("gcc.py" if os.name == "nt" else "gcc")
    script.write_text(
        textwrap.dedent(
            f"""\
            #!{sys.executable}
            from pathlib import Path

            Path({str(marker)!r}).write_text("invoked\\n", encoding="ascii")
            raise SystemExit(97)
            """
        ),
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | 0o111)
    if os.name != "nt":
        return script
    launcher = bin_dir / "gcc.cmd"
    launcher.write_text(f'@echo off\r\n"{sys.executable}" "{script}" %*\r\n')
    return launcher


def check_explicit_entry(compiler: Path, cc: str, env: dict[str, str], root: Path) -> None:
    """Check source identity through CLI inspection, graph discovery and native execution.

    Args:
        compiler: Canonical L1 compiler.
        cc: Host C compiler for native execution.
        env: Test toolchain environment.
        root: Isolated fixture directory.
    """
    project = root / "project files"
    system = root / "system files"
    write_module(project, "sibling", "module sibling; export value; func value() -> int { return 23; }")
    write_module(project, "item", """
        module item;
        import sibling;
        func requestedmarker() -> int { return sibling::value(); }
        func main() -> int { return requestedmarker(); }
    """)
    write_module(system, "item", """
        module item;
        func shadowmarker() -> int { return 37; }
        func main() -> int { return shadowmarker(); }
    """)
    entry = project / "item.l1"
    roots = ["-Rs", system, "-Rp", root]
    targets = [str(entry), "./item.l1"]
    if os.name == "nt":
        targets.append(r"..\project files/item.l1")
    for target in targets:
        for flags in (["--tok"], ["--tok", "--all-modules"], ["--gen"]):
            result = run([compiler, *flags, *roots, target], cwd=project, env=env)
            require_status(result, 0, f"{flags} {target}")
            if "requestedmarker" not in result.stdout or "shadowmarker" in result.stdout:
                raise MultiCuFailure(f"{flags} selected a different source for {target}")
            if "--all-modules" in flags and "Tokens for module sibling" not in result.stdout:
                raise MultiCuFailure(f"missing sibling token dump for {target}")

        scan = run([compiler, "--scan-deps", "--artifact-root", "outputs", *roots, target], cwd=project, env=env)
        require_status(scan, 0, f"dependency discovery for {target}")
        rules = json.loads(scan.stdout)["rules"]
        selected = {
            rule["provides"][0]["logical-name"]: Path(rule["work-directory"]) / rule["provides"][0]["source-path"]
            for rule in rules
        }
        expected = {"item": entry, "sibling": project / "sibling.l1"}
        if selected.keys() != expected.keys() or any(not selected[name].samefile(path) for name, path in expected.items()):
            raise MultiCuFailure(f"wrong entry graph for {target}: {selected}")

        executed = run(compiler_command(compiler, cc, "--run", root, target, "-Rs", system), cwd=project, env=env)
        require_status(executed, 23, f"native explicit entry {target}")

    for directory, marker in [(system, "systemchoice"), (project, "projectchoice")]:
        write_module(directory, "pkg.choice", f"module pkg.choice; func {marker}() {{}}")
    dotted = run([compiler, "--tok", "-Rs", system, "-Rp", project, "pkg.choice"], cwd=project, env=env)
    require_status(dotted, 0, "dotted module search")
    if "systemchoice" not in dotted.stdout or "projectchoice" in dotted.stdout:
        raise MultiCuFailure("dotted target lost system-root precedence")

    bare = run([compiler, "--tok", *roots, "item.l1"], cwd=project, env=env)
    require_status(bare, 0, "bare filename search")
    if "shadowmarker" not in bare.stdout:
        raise MultiCuFailure("bare filename lost system-root precedence")

    if os.name != "nt":
        alias = root / "project alias\\"
        alias.symlink_to(project, target_is_directory=True)
        checked = run([compiler, "--check", *roots, alias / "item.l1"], cwd=root, env=env)
        require_status(checked, 0, "sibling in a directory ending in a literal backslash")

    interfaces = root / "provider interfaces"
    compile_module(compiler, cc, env, project, interfaces, "sibling")
    (interfaces / "item.l1m").write_text("invalid competing entry interface", encoding="utf-8")
    write_module(project, "sibling", "invalid competing imported source")
    executed = run(
        compiler_command(compiler, cc, "--run", root, "./item.l1", "-Rs", system, "-I", interfaces),
        cwd=project, env=env,
    )
    require_status(executed, 23, "explicit source entry with authoritative imported interface")

    entry.write_text("module wrong_name;", encoding="utf-8")
    write_module(project, "dea", "module dea;")
    for mode, target, code in [
        ("--check", "./item.l1", "DRV-0020"),
        ("--check", "../missing/item.l1", "DRV-0010"),
        ("--tok", "../missing/item.l1", "L1C-0070"),
        ("--run", "../missing/item.l1", "DRV-0010"),
        ("--check", "../missing/dea.l1", "DRV-0010"),
        ("--check", "./dea.l1", "DRV-0077"),
    ]:
        result = run([compiler, mode, *roots, target], cwd=project, env=env)
        require_status(result, 1, f"{mode} {target}")
        if f"[{code}]" not in result.stderr:
            raise MultiCuFailure(f"missing {code} for {target}: {result.stderr}")

    if os.name != "nt" and os.geteuid() != 0:
        entry.chmod(0)
        try:
            for mode, code in [("--check", "DRV-0011"), ("--tok", "L1C-0040")]:
                result = run([compiler, mode, *roots, "./item.l1"], cwd=project, env=env)
                require_status(result, 1, f"{mode} unreadable entry")
                if f"[{code}]" not in result.stderr:
                    raise MultiCuFailure(f"missing {code} for unreadable entry: {result.stderr}")
        finally:
            entry.chmod(0o600)


def check_wildcard_fallbacks(compiler: Path, cc: str, env: dict[str, str], root: Path) -> None:
    """Check fallback diagnostics at their source lines and execute the valid programs."""
    fixtures = DRIVER_FIXTURES.parent / "wildcard_fallbacks"
    for name, warnings, errors in [
        ("dispatch", 0, {}),
        ("complete", 4, {}),
        ("missing_return", 0, {"TYP-0010": 3}),
        ("invalid_body", 1, {"TYP-0310": 1}),
        ("invalid_bindings", 0, {"TYP-0020": 1, "TYP-0010": 1}),
        ("duplicate_value", 0, {"TYP-0108": 1}),
        ("duplicate_match", 0, {"PAR-0176": 1}),
    ]:
        path = fixtures / f"{name}.l1"
        result = run([compiler, "--check", path], cwd=root, env=env)
        require_status(result, int(bool(errors)), name)
        expected_lines = [i for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
                          if warnings and line.lstrip().startswith("_ =>")]
        locations = re.findall(r":(\d+):9[^\n]*warning: \[TYP-0105\]", result.stderr)
        if result.stderr.count("[TYP-0105]") != warnings or [int(line) for line in locations] != expected_lines:
            raise MultiCuFailure(f"{name}: unexpected wildcard warnings: {result.stderr}")
        for code, count in errors.items():
            if result.stderr.count(f"[{code}]") != count:
                raise MultiCuFailure(f"{name}: expected {count} {code}: {result.stderr}")
        if not errors:
            executed = run(compiler_command(compiler, cc, "--run", fixtures, name), cwd=root, env=env)
            require_status(executed, 0, name)


def check_startup_callbacks(compiler: Path, cc: str, env: dict[str, str], root: Path) -> None:
    """Check startup with provider source and with only its interface and object.

    Args:
        compiler: L1 compiler launcher.
        cc: Host C compiler.
        env: Isolated test environment.
        root: Per-run temporary directory.

    Raises:
        MultiCuFailure: If callback safety or successful execution differs.
    """
    sources = root / "startup"
    sources.mkdir()
    artifacts = root / "startup-artifacts"
    provider = sources / "provider.l1"
    provider.write_text(textwrap.dedent("""
        module provider;
        export *;
        let base: int = seed();
        let saved: func() -> int = seed;
        func seed() -> int { return 20; }
        func retain(f: func() -> int) -> int { saved = f; return base; }
        func invoke() -> int { return saved(); }
    """), encoding="utf-8")
    provider_object = compile_module(compiler, cc, env, sources, artifacts, "provider")
    client = sources / "main.l1"
    unsafe = textwrap.dedent("""
        module main;
        import provider;
        let first: int = register();
        func register() -> int {
            let retain = seed;
            return provider::retain(read);
        }
        let seen: int = provider::invoke();
        let later: int = seed();
        func seed() -> int { return 3; }
        func read() -> int { return later; }
        func main() -> int { return first + seen; }
    """)
    safe = unsafe.replace("let later: int = seed();", "").replace("let first:", "let later: int = seed(); let first:")
    for interface_only in (False, True):
        inputs: list[str | Path] = []
        if interface_only:
            provider.unlink()
            inputs = ["-I", artifacts]
        client.write_text(unsafe, encoding="utf-8")
        modes = ("--gen", "--compile") if interface_only else ("--check", "--gen")
        for mode in modes:
            output = root / "invalid-startup.o"
            options = ["-o", output, "--keep-c"] if mode == "--compile" else []
            result = run([compiler, mode, "-Rp", sources, *inputs, *options, "main"], cwd=root, env=env)
            require_status(result, 1, f"startup callback {mode}, interface={interface_only}")
            if (result.stderr.count("[TYP-0055]") != 2 or result.stdout
                    or "first -> register -> provider::retain -> read -> later" not in result.stderr
                    or "seen -> provider::invoke -> read -> later" not in result.stderr
                    or any(output.with_suffix(suffix).exists() for suffix in (".o", ".c", ".l1m"))):
                raise MultiCuFailure(f"wrong startup rejection for {mode}: {result.stderr}")
        client.write_text(safe, encoding="utf-8")
        result = run(compiler_command(compiler, cc, "--run", sources, "main", *inputs), cwd=root, env=env)
        require_status(result, 23, "startup callback after initialization")
    obj = compile_module(compiler, cc, env, sources, artifacts, "main", interface_root=artifacts)
    executable = root / ("startup.exe" if os.name == "nt" else "startup-app")
    linked = run([compiler, "--link", obj, provider_object, *native_driver_args(compiler, cc, source=False),
                  "--c-compiler", cc, "-o", executable], cwd=root, env=env)
    require_status(linked, 0, "link startup callback control")
    require_status(run([executable], cwd=root, env=env), 23, "linked startup callback")


def check_callback_interfaces(compiler: Path, cc: str, env: dict[str, str], root: Path) -> None:
    """Run the same callback client against source and a compiled provider.

    Args:
        compiler: L1 compiler launcher.
        cc: Host C compiler.
        env: Isolated test environment.
        root: Per-run temporary directory.

    Raises:
        MultiCuFailure: If the provider interfaces differ or either execution fails.
    """
    fixtures = DRIVER_FIXTURES.parent / "interface"
    provider = "iface_callbacks"
    client = "iface_callback_client"
    artifacts = root / "callback-artifacts"
    provider_object = compile_module(compiler, cc, env, fixtures, artifacts, provider, keep_c=True)
    emitted = root / "callbacks.l1m"
    result = run(
        [compiler, "--emit-interface", "-Rp", fixtures, "-o", emitted, provider],
        cwd=root, env=env,
    )
    require_status(result, 0, "emit callback interface")
    if emitted.read_bytes() != provider_object.with_suffix(".l1m").read_bytes():
        raise MultiCuFailure("callback interface differs between --emit-interface and --compile")

    client_root = root / "callback-client"
    client_root.mkdir()
    shutil.copyfile(fixtures / f"{client}.l1", client_root / f"{client}.l1")
    client_object = compile_module(
        compiler, cc, env, client_root, artifacts, client, interface_root=artifacts,
    )
    executable = root / ("callbacks.exe" if os.name == "nt" else "callbacks")
    linked = run(
        [compiler, "--link", client_object, provider_object, *native_driver_args(compiler, cc, source=False),
         "--c-compiler", cc, "-o", executable],
        cwd=root, env=env,
    )
    require_status(linked, 0, "link separately compiled callback modules")
    require_status(run([executable], cwd=root, env=env), 0, "callbacks through a compiled interface")
    source = run(compiler_command(compiler, cc, "--run", fixtures, client), cwd=root, env=env)
    require_status(source, 0, "callbacks through provider source")


def check_field_names(compiler: Path, cc: str, env: dict[str, str], root: Path) -> None:
    """Compile a provider, then build and run its consumer using only the interface and object."""
    fixtures = SEPARATE_FIXTURES.parent / "field_names"
    artifacts = root / "field-artifacts"
    compile_module(compiler, cc, env, fixtures, artifacts, "provider")
    consumer = root / "field-consumer"
    consumer.mkdir()
    shutil.copyfile(fixtures / "main.l1", consumer / "main.l1")
    result = run(
        compiler_command(compiler, cc, "--run", consumer, "main", "--interface-path", artifacts),
        cwd=root, env=env,
    )
    require_status(result, 0, "field names through a compiled provider interface")


def main() -> int:
    """Run the multi-CU build/run regression matrix."""

    compiler = stage1_compiler()
    cc = real_c_compiler()
    with tempfile.TemporaryDirectory(prefix="l1_multi_cu_test.") as raw_temp:
        root = Path(raw_temp)
        temp_parent = root / "temp"
        temp_parent.mkdir(mode=0o700)
        env = os.environ.copy()
        env["TMPDIR"] = str(temp_parent)
        env.pop("TEMP", None)
        env.pop("TMP", None)

        check_startup_callbacks(compiler, cc, env, root)
        check_callback_interfaces(compiler, cc, env, root)
        check_field_names(compiler, cc, env, root)
        check_explicit_entry(compiler, cc, env, root)
        check_wildcard_fallbacks(compiler, cc, env, root)

        ordering = DRIVER_FIXTURES.parent / "evaluation_order"
        executed = run(compiler_command(compiler, cc, "--run", ordering, "main"), cwd=root, env=env)
        require_status(executed, 0, "source order for eager operands and propagation")

        pointers = DRIVER_FIXTURES.parent / "pointer_invariance"
        executed = run(compiler_command(compiler, cc, "--run", pointers, "accepted"), cwd=root, env=env)
        require_status(executed, 0, "exact pointer aliases and raw round trip")
        invalid_pointer = pointers / "rejected.l1"
        expected = sorted(
            (str(line), code)
            for line, text in enumerate(invalid_pointer.read_text(encoding="utf-8").splitlines(), 1)
            for code in re.findall(r"TYP-\d+", text)
        )
        for mode in ("--check", "--gen"):
            result = run([compiler, mode, invalid_pointer], cwd=root, env=env)
            require_status(result, 1, "incompatible writable aliases")
            if result.stdout:
                raise MultiCuFailure(f"{mode}: emitted output for incompatible pointers")
            actual = re.findall(r":(\d+):\d+: error: \[(TYP-\d+)\]", result.stderr)
            if not expected or sorted(actual) != expected:
                raise MultiCuFailure(f"{mode}: unexpected pointer diagnostics: {result.stderr}")

        unwrap = DRIVER_FIXTURES.parent / "optional_unwrap_cast"
        executed = run(compiler_command(compiler, cc, "--run", unwrap, "present"), cwd=root, env=env)
        require_status(executed, 0, "present optional unwrap conversions")
        for name in ("absent_ptr", "absent_numeric", "absent_callback"):
            for runtime_mode in ((), ("--check-basic",), ("--unchecked",)):
                result = run(
                    compiler_command(compiler, cc, "--run", unwrap, name, *runtime_mode), cwd=root, env=env,
                )
                if result.returncode == 0 or "unwrap of empty optional" not in result.stderr:
                    raise MultiCuFailure(f"{name} {runtime_mode}: missing unwrap failure: {result.stderr}")
        invalid_unwrap = unwrap / "invalid.l1"
        expected_unwrap = sorted(
            (str(line), code)
            for line, text in enumerate(invalid_unwrap.read_text(encoding="utf-8").splitlines(), 1)
            for code in re.findall(r"TYP-\d+", text)
        )
        for mode in ("--check", "--gen"):
            output_file = root / "invalid_unwrap.c"
            args = [compiler, mode]
            if mode == "--gen":
                args.extend(["-o", output_file])
            result = run([*args, invalid_unwrap], cwd=root, env=env)
            require_status(result, 1, "invalid optional unwrap conversions")
            actual = re.findall(r":(\d+):\d+: error: \[(TYP-\d+)\]", result.stderr)
            if result.stdout or output_file.exists() or not expected_unwrap or sorted(actual) != expected_unwrap:
                raise MultiCuFailure(f"{mode}: unexpected unwrap diagnostics: {result.stderr}")

        defaults = DRIVER_FIXTURES.parent / "default_initialization"
        executed = run(compiler_command(compiler, cc, "--run", defaults, "valid_defaults"), cwd=root, env=env)
        require_status(executed, 0, "valid aggregate defaults and explicit pointer initializers")
        for mode in ("--check", "--gen"):
            rejected = run([compiler, mode, defaults / "invalid_defaults.l1"], cwd=root, env=env)
            require_status(rejected, 1, "invalid default initialization")
            if rejected.stdout or rejected.stderr.count("[TYP-0284]") != 10 or rejected.stderr.count("[TYP-0819]") != 8:
                raise MultiCuFailure(f"{mode}: unexpected default diagnostics: {rejected.stderr}")
            for path in ("Pair.left.value", "Holder.data.Active[1]", "Handler.call", "omitted element [1]"):
                if path not in rejected.stderr:
                    raise MultiCuFailure(f"{mode}: missing path {path}: {rejected.stderr}")

        contextual_null = run(
            compiler_command(compiler, cc, "--run", DRIVER_FIXTURES, "contextual_null_main"),
            cwd=root, env=env,
        )
        require_status(contextual_null, 0, "contextual nulls in expressions and allocations")

        if os.name == "nt":
            invocation_marker = root / "unsafe-link-arg-invoked-compiler"
            marker_cc = write_invocation_marker_compiler(root, invocation_marker)
            unsafe_output = root / "unsafe-link-arg.exe"
            unsafe_link_arg = run(
                compiler_command(
                    compiler,
                    str(marker_cc),
                    "--build",
                    SEPARATE_FIXTURES,
                    "linkset.main",
                    "--link-arg=%TEMP%",
                    "--output",
                    unsafe_output,
                ),
                cwd=root,
                env=env,
            )
            require_status(
                unsafe_link_arg,
                1,
                "unsafe Windows build/run link argument preflight",
            )
            if "[L1C-2106]" not in unsafe_link_arg.stderr:
                raise MultiCuFailure(
                    "unsafe Windows build/run link argument lacks L1C-2106"
                )
            if invocation_marker.exists():
                raise MultiCuFailure(
                    "unsafe Windows build/run link argument invoked the host compiler"
                )
            if unsafe_output.exists():
                raise MultiCuFailure(
                    "unsafe Windows build/run link argument published an executable"
                )
            require_no_workspaces(
                temp_parent,
                "unsafe Windows build/run link argument preflight",
            )

        source_executable = root / ("source.exe" if os.name == "nt" else "source.out")
        source_build = run(
            compiler_command(
                compiler,
                cc,
                "--build",
                SEPARATE_FIXTURES,
                "linkset.main",
                "--keep-c",
                "--output",
                source_executable,
            ),
            cwd=root,
            env=env,
        )
        require_status(source_build, 0, "source-backed multi-CU build")
        require_status(run([source_executable], cwd=root, env=env), 7, "built source graph")

        retained_root = Path(str(source_executable) + ".dea-c")
        expected_retained = {
            "__dea_wrapper.c",
            "linkset/leaf.c",
            "linkset/provider.c",
            "linkset/main.c",
        }
        actual_retained = {
            path.relative_to(retained_root).as_posix()
            for path in retained_root.rglob("*")
            if path.is_file()
        }
        if actual_retained != expected_retained:
            raise MultiCuFailure(
                f"retained C tree mismatch: {sorted(actual_retained)}"
            )
        if any(path.suffix in {".o", ".l1m"} for path in retained_root.rglob("*")):
            raise MultiCuFailure("retained C tree contains non-C build artifacts")

        boundary_root = root / "boundary"
        write_module(
            boundary_root,
            "boundary.provider",
            """
            module boundary.provider;
            func value() -> int { return 8; }
            """,
        )
        consumer_source = boundary_root / "boundary" / "consumer.l1"
        write_module(
            boundary_root,
            "boundary.consumer",
            """
            module boundary.consumer;
            import boundary.provider;
            func value() -> int { return boundary.provider.value(); }
            """,
        )
        write_module(
            boundary_root,
            "boundary.main",
            """
            module boundary.main;
            import boundary.consumer;
            func main() -> int { return boundary.consumer.value(); }
            """,
        )
        mutating_cc = write_source_mutating_compiler(
            root, cc, consumer_source
        )
        stale_analysis_output = root / (
            "stale-analysis.exe" if os.name == "nt" else "stale-analysis.out"
        )
        stale_analysis = run(
            compiler_command(
                compiler,
                str(mutating_cc),
                "--build",
                boundary_root,
                "boundary.main",
                "--output",
                stale_analysis_output,
            ),
            cwd=root,
            env=env,
        )
        require_status(
            stale_analysis,
            1,
            "downstream source reanalysis after provider staging",
        )
        if stale_analysis_output.exists():
            raise MultiCuFailure(
                "stale whole-graph analysis produced an executable"
            )
        require_no_workspaces(
            temp_parent, "downstream source reanalysis failure"
        )

        artifact_root = root / "artifacts"
        leaf_object = compile_module(
            compiler,
            cc,
            env,
            SEPARATE_FIXTURES,
            artifact_root,
            "linkset.leaf",
            keep_c=True,
        )
        provider_object = compile_module(
            compiler,
            cc,
            env,
            SEPARATE_FIXTURES,
            artifact_root,
            "linkset.provider",
            interface_root=artifact_root,
            keep_c=True,
        )
        main_object = compile_module(
            compiler,
            cc,
            env,
            SEPARATE_FIXTURES,
            artifact_root,
            "linkset.main",
            interface_root=artifact_root,
            keep_c=True,
        )
        for module, object_path in (
            ("linkset.leaf", leaf_object),
            ("linkset.provider", provider_object),
            ("linkset.main", main_object),
        ):
            generated = root / f"{module}.gen.c"
            completed = run(
                [
                    compiler,
                    "--gen",
                    "--project-root",
                    SEPARATE_FIXTURES,
                    "--output",
                    generated,
                    module,
                ],
                cwd=REPO_ROOT,
                env=env,
            )
            require_status(completed, 0, f"generated C for {module}")
            retained = retained_root.joinpath(*module.split(".")).with_suffix(".c")
            compiled_c = object_path.with_suffix(".c")
            if retained.read_bytes() != generated.read_bytes():
                raise MultiCuFailure(f"build and --gen C bytes differ for {module}")
            if retained.read_bytes() != compiled_c.read_bytes():
                raise MultiCuFailure(
                    f"build and compile-only --keep-c bytes differ for {module}"
                )

        main_only = root / "main-only"
        (main_only / "linkset").mkdir(parents=True)
        shutil.copyfile(
            SEPARATE_FIXTURES / "linkset" / "main.l1",
            main_only / "linkset" / "main.l1",
        )
        for c_path in artifact_root.rglob("*.c"):
            c_path.unlink()
        stable_paths = sorted(
            [*artifact_root.rglob("*.o"), *artifact_root.rglob("*.l1m")]
        )
        stable_bytes = {path: path.read_bytes() for path in stable_paths}
        mixed = run(
            compiler_command(
                compiler,
                cc,
                "--run",
                main_only,
                "linkset.main",
                "--interface-path",
                artifact_root,
            ),
            cwd=root,
            env=env,
        )
        require_status(mixed, 7, "mixed source/interface run")
        if any(path.read_bytes() != stable_bytes[path] for path in stable_paths):
            raise MultiCuFailure("mixed build/run changed a caller-owned artifact pair")

        leaf_object.unlink()
        missing_pair = run(
            compiler_command(
                compiler,
                cc,
                "--run",
                main_only,
                "linkset.main",
                "--interface-path",
                artifact_root,
            ),
            cwd=root,
            env=env,
        )
        require_status(missing_pair, 1, "missing authoritative sibling object")
        if "[L1C-2097]" not in missing_pair.stderr:
            raise MultiCuFailure("missing sibling object did not use native-input diagnostics")

        entry_root = root / "entry"
        write_module(
            entry_root,
            "entry.other",
            """
            module entry.other;
            func main() -> int { return 23; }
            """,
        )
        write_module(
            entry_root,
            "entry.target",
            """
            module entry.target;
            import entry.other;
            func main() -> int { return 11; }
            """,
        )
        write_module(
            entry_root,
            "entry.no_entry",
            """
            module entry.no_entry;
            import entry.other;
            func value() -> int { return 5; }
            """,
        )
        selected = run(
            compiler_command(
                compiler, cc, "--run", entry_root, "entry.target"
            ),
            cwd=root,
            env=env,
        )
        require_status(selected, 11, "explicit source-target entry selection")
        if "multiple entry" in selected.stderr:
            raise MultiCuFailure("build/run reused ambiguous standalone entry inference")
        for name, declaration in (
            ("absent", "func value() -> int { return 5; }"),
            ("extern_only", "extern func main() -> int;"),
            ("parameterized", "func main(value: int) -> int { return value; }"),
            ("non_function", "let main: int = 5;"),
        ):
            module = f"entry.{name}"
            write_module(
                entry_root, module, f"module {module};\n{declaration}\n"
            )
        for mode in ("--build", "--run"):
            for name in ("no_entry", "absent", "extern_only", "parameterized", "non_function"):
                module = f"entry.{name}"
                missing_entry = run(
                    compiler_command(compiler, cc, mode, entry_root, module),
                    cwd=root,
                    env=env,
                )
                require_status(missing_entry, 1, f"{mode} ineligible entry {name}")
                expected = (
                    f"error: [L1C-0012] entry module '{module}' must define a "
                    "non-extern 'main' function with no parameters for build/run"
                )
                if expected not in missing_entry.stderr:
                    raise MultiCuFailure(
                        f"{mode} did not explain the source entry requirement:\n"
                        f"{missing_entry.stderr}"
                    )
                if "[L1C-2104]" in missing_entry.stderr or ".l1m:" in missing_entry.stderr:
                    raise MultiCuFailure("source entry failure leaked link diagnostics")

        wrapper_name_root = root / "wrapper-name"
        write_module(
            wrapper_name_root,
            "__dea_wrapper",
            """
            module __dea_wrapper;
            func main() -> int { return 41; }
            """,
        )
        wrapper_named_run = run(
            compiler_command(
                compiler,
                cc,
                "--run",
                wrapper_name_root,
                "__dea_wrapper",
            ),
            cwd=root,
            env=env,
        )
        require_status(
            wrapper_named_run,
            41,
            "module name disjoint from private wrapper scratch",
        )
        wrapper_named_keep = run(
            compiler_command(
                compiler,
                cc,
                "--run",
                wrapper_name_root,
                "__dea_wrapper",
                "--keep-c",
            ),
            cwd=root,
            env=env,
        )
        require_status(
            wrapper_named_keep,
            1,
            "retained wrapper/module path collision",
        )
        if "[L1C-2132]" not in wrapper_named_keep.stderr:
            raise MultiCuFailure(
                "retained wrapper/module collision lacks its diagnostic"
            )
        if (root / "__dea_wrapper.dea-c").exists():
            raise MultiCuFailure(
                "retained wrapper/module collision created an output tree"
            )

        wrapper_case_root = root / "wrapper-name-case"
        write_module(
            wrapper_case_root,
            "__DEA_WRAPPER",
            """
            module __DEA_WRAPPER;
            func main() -> int { return 42; }
            """,
        )
        wrapper_case_run = run(
            compiler_command(
                compiler,
                cc,
                "--run",
                wrapper_case_root,
                "__DEA_WRAPPER",
            ),
            cwd=root,
            env=env,
        )
        require_status(
            wrapper_case_run,
            42,
            "case-variant module name disjoint from private wrapper scratch",
        )
        wrapper_case_keep = run(
            compiler_command(
                compiler,
                cc,
                "--run",
                wrapper_case_root,
                "__DEA_WRAPPER",
                "--keep-c",
            ),
            cwd=root,
            env=env,
        )
        require_status(
            wrapper_case_keep,
            1,
            "case-variant retained wrapper/module path collision",
        )
        if "[L1C-2132]" not in wrapper_case_keep.stderr:
            raise MultiCuFailure(
                "case-variant retained wrapper collision lacks its diagnostic"
            )
        if (root / "__DEA_WRAPPER.dea-c").exists():
            raise MultiCuFailure(
                "case-variant retained wrapper collision created an output tree"
            )

        foreign_answer = root / "foreign-answer.o"
        compile_foreign(
            cc,
            SEPARATE_FIXTURES / "foreign_answer.c",
            foreign_answer,
            env,
        )
        foreign_run = run(
            compiler_command(
                compiler,
                cc,
                "--run",
                SEPARATE_FIXTURES,
                "linkset.foreign_entry",
                "--foreign-object",
                foreign_answer,
            ),
            cwd=root,
            env=env,
        )
        require_status(foreign_run, 37, "foreign-object run")
        foreign_executable = root / (
            "foreign.exe" if os.name == "nt" else "foreign.out"
        )
        foreign_build = run(
            compiler_command(
                compiler,
                cc,
                "--build",
                SEPARATE_FIXTURES,
                "linkset.foreign_entry",
                "--foreign-object",
                foreign_answer,
                "--output",
                foreign_executable,
            ),
            cwd=root,
            env=env,
        )
        require_status(foreign_build, 0, "foreign-object build")
        require_status(
            run([foreign_executable], cwd=root, env=env),
            37,
            "foreign-object built executable",
        )

        lifecycle_observer = root / "lifecycle-observer.o"
        compile_foreign(
            cc,
            SEPARATE_FIXTURES / "lifecycle_observer.c",
            lifecycle_observer,
            env,
        )
        lifecycle = run(
            compiler_command(
                compiler,
                cc,
                "--run",
                SEPARATE_FIXTURES,
                "lifecycle.main",
                "--foreign-object",
                lifecycle_observer,
            ),
            cwd=root,
            env=env,
        )
        require_status(lifecycle, 0, "dependency-ordered lifecycle run")

        argv_run = run(
            [
                compiler,
                "--run",
                "--project-root",
                DRIVER_FIXTURES,
                "--c-compiler",
                cc,
                "argv_dump",
                "--",
                "two words",
                'quote"slash\\',
            ],
            cwd=root,
            env=env,
        )
        require_status(argv_run, 0, "exact run argv forwarding")
        if argv_run.stdout.splitlines() != ["3", "two words", 'quote"slash\\']:
            raise MultiCuFailure(f"run argv mismatch: {argv_run.stdout!r}")

        status_root = root / "status"
        write_module(
            status_root,
            "status.main",
            """
            module status.main;
            func main() -> int { return 127; }
            """,
        )
        status_run = run(
            compiler_command(
                compiler, cc, "--run", status_root, "status.main"
            ),
            cwd=root,
            env=env,
        )
        require_status(status_run, 127, "status 127 forwarding")

        launch_failure_cc = write_launch_failure_compiler(root, cc)
        launch_failure = run(
            compiler_command(
                compiler,
                str(launch_failure_cc),
                "--run",
                status_root,
                "status.main",
                "--runtime-lib",
                compiler.parent.parent / "lib",
            ),
            cwd=root,
            env=env,
        )
        require_status(launch_failure, 1, "run executable launch failure")
        if "[L1C-2133]" not in launch_failure.stderr:
            raise MultiCuFailure("launch failure was not distinguished from status 127")

        run_keep = run(
            compiler_command(
                compiler,
                cc,
                "--run",
                SEPARATE_FIXTURES,
                "linkset.main",
                "--keep-c",
            ),
            cwd=root,
            env=env,
        )
        require_status(run_keep, 7, "run-mode retained C")
        run_retained = root / "linkset.main.dea-c"
        if not (run_retained / "__dea_wrapper.c").is_file():
            raise MultiCuFailure("run-mode retained wrapper is missing")
        run_files = {
            path.relative_to(run_retained).as_posix()
            for path in run_retained.rglob("*")
            if path.is_file()
        }
        if run_files != expected_retained:
            raise MultiCuFailure(
                f"run-mode retained C tree mismatch: {sorted(run_files)}"
            )
        for relative in sorted(expected_retained):
            if (run_retained / relative).read_bytes() != (
                retained_root / relative
            ).read_bytes():
                raise MultiCuFailure(
                    f"build/run retained C bytes differ for {relative}"
                )
        repeated_keep = run(
            compiler_command(
                compiler,
                cc,
                "--run",
                SEPARATE_FIXTURES,
                "linkset.main",
                "--keep-c",
            ),
            cwd=root,
            env=env,
        )
        require_status(repeated_keep, 1, "existing retained-C tree rejection")
        if "[L1C-2132]" not in repeated_keep.stderr:
            raise MultiCuFailure("existing retained-C tree lacks its diagnostic")

        require_no_workspaces(temp_parent, "multi-CU matrix")

    print("l1c_build_run_multi_cu_test: all tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
