#!/usr/bin/env python3
#
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz
#

"""Shell-free process, binary stream, inheritance and ownership acceptance."""

import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile

from entropy_runtime_test import build
from file_runtime_test import check_trace
from os_runtime_test import L1_ROOT, RUNTIME_ROOT, compiler_path, require_success, runtime_c_compiler

FIXTURES = L1_ROOT / "compiler/tests/fixtures/process_runtime"
SCRIPT = FIXTURES / "child.py"


def run(work: Path, binary: Path, *args: str, **kwargs) -> subprocess.CompletedProcess:
    """Execute a fixture with bounded waits and retained failure diagnostics.

    Args:
        work: Working directory for execution.
        binary: Absolute program path.
        args: Literal argument strings.
        **kwargs: Extra subprocess controls.

    Returns:
        Captured binary output and exit status.

    Raises:
        AssertionError: The program failed.
    """
    result = subprocess.run([str(binary), *args], cwd=work, capture_output=True, timeout=60, **kwargs)
    assert result.returncode == 0, (args, result.stdout, result.stderr[-4000:])
    return result


def inheritance(work: Path, binary: Path) -> None:
    """Feed an inheritable file and socket to the parent and check both boundaries.

    Args:
        work: Owned working directory.
        binary: Compiled L1 parent.
    """
    with (work / "unselected").open("wb") as file, socket.socket() as sock:
        if os.name == "nt":
            import msvcrt
            handles = [msvcrt.get_osfhandle(file.fileno()), sock.fileno()]
            for handle in handles:
                os.set_handle_inheritable(handle, True)
            info = subprocess.STARTUPINFO()
            info.lpAttributeList = {"handle_list": handles}
            options = {"startupinfo": info}
        else:
            handles = [file.fileno(), sock.fileno()]
            options = {"pass_fds": handles}
        sock.bind(("127.0.0.1", 0))
        options["env"] = {**os.environ, "DEA_PROCESS_SOCKET_PORT": str(sock.getsockname()[1])}
        numbers = list(map(str, handles))
        run(work, Path(sys.executable), "-I", "-S", str(SCRIPT), "control", *numbers, **options)
        inherited = run(work, binary, "inheritance", sys.executable, str(SCRIPT), *numbers, **options)
        assert inherited.stdout.splitlines() == [b"handles checked"]


def discovery(work: Path, binary: Path) -> None:
    """Check ordered, empty, relative and Unicode search components and aliases.

    Args:
        work: Owned working directory.
        binary: Program exercising public discovery.
    """
    suffix = ".exe" if os.name == "nt" else ""
    name = "child"
    roots = [work / "répertoire space", work / "second"]
    for root in [*roots, work]:
        root.mkdir(exist_ok=True)
        candidate = root / (name + suffix)
        if os.name == "nt":
            shutil.copyfile(binary, candidate)
        else:
            candidate.symlink_to(binary)
    for path, expected in [(os.pathsep.join(root.name for root in roots), roots[0]),
                           (os.pathsep.join(root.name for root in reversed(roots)), roots[1]),
                           (os.pathsep + roots[0].name, work)]:
        env = {**os.environ, "PATH": path}
        output = run(work, binary, "find", name, env=env).stdout.decode("utf-8").strip()
        selected = Path(output)
        assert selected.is_absolute() and selected.name == name + suffix
        assert selected.parent.samefile(expected), (output, expected)
    env = {**os.environ, "PATH": roots[0].name}
    run(work, binary, "anchor", name, str(work / "child cwd"), env=env)
    run(work, binary, "missing", "no-such-dea-program", env=env)
    script = work / ("plain.cmd" if os.name == "nt" else "plain")
    script.write_text("echo unsafe > shell-marker", encoding="ascii")
    script.chmod(0o700)
    run(work, binary, "no-shell", str(script))
    assert not (work / "shell-marker").exists()
    if os.name == "nt":
        mixed = str(roots[0]).replace("\\", "/", 1) + "\\child"
        found = Path(run(work, binary, "find", mixed).stdout.decode().strip())
        assert found.samefile(roots[0] / "child.exe")
    else:
        (roots[0] / "denied").touch(mode=0o600)
        run(work, binary, "denied", "denied", env=env)

    first = roots[0] / (name + suffix)
    first.unlink()
    search = {**os.environ, "PATH": os.pathsep.join(root.name for root in roots)}
    try:
        first.symlink_to(work / "absent-target")
    except OSError as error:
        if os.name != "nt" or error.winerror != 1314:
            raise
    else:
        found = Path(run(work, binary, "find", name, env=search).stdout.decode().strip())
        assert found.samefile(roots[1] / (name + suffix))
        first.unlink()

    shutil.copyfile(binary, first)
    if os.name == "nt":
        subprocess.run(["icacls.exe", str(first), "/deny", "*S-1-1-0:(X)"],
                       check=True, capture_output=True, timeout=30)
    else:
        first.chmod(0o600)
    found = Path(run(work, binary, "find", name, env=search).stdout.decode().strip())
    assert found.samefile(roots[1] / (name + suffix))
    run(work, binary, "denied", name, env=env)


def native_failures(work: Path, cc: str) -> None:
    """Fail native launch acquisitions one at a time and verify traced cleanup.

    Args:
        work: Owned executable and trace directory.
        cc: Explicit native C compiler.
    """
    binary = work / ("process-probe.exe" if os.name == "nt" else "process-probe")
    runtime = compiler_path().parent.parent / "lib/libdea_rt_traced.a"
    require_success([
        cc, "-std=c99", "-DDEA_TRACE_ARC", "-DDEA_TRACE_MEMORY",
        *(f"-I{RUNTIME_ROOT / part}" for part in ("include", "internal", "src")),
        str(FIXTURES / "native_probe.c"), str(runtime), "-lm", "-o", str(binary),
    ], timeout=120)
    check_trace(work, "native-failures", run(work, binary).stderr.decode())


def main() -> int:
    """Build and run checked and traced public L1 clients.

    Returns:
        Zero after all process and pipe checks pass.
    """
    cc = runtime_c_compiler()
    print(require_success([cc, "--version"]).stdout.splitlines()[0], flush=True)
    profile = os.environ.get("LOCALAPPDATA") if os.name == "nt" else None
    with tempfile.TemporaryDirectory(prefix="dea process ", dir=profile) as tmp:
        work = Path(tmp)
        native_failures(work, cc)
        child_dir = work / "child cwd"
        child_dir.mkdir()
        (child_dir / "cwd-marker").touch()
        env = {**os.environ, "DEA_PROCESS_INHERITED": "inherited"}
        for label, flags in [("checked", ()), ("traced", ("--trace-arc", "--trace-memory"))]:
            output = work / label
            output.mkdir()
            for module in ("pipe_main", "process_main"):
                binary = build(output, module, cc, flags, project_root=FIXTURES)
                result = run(work, binary)
                if flags:
                    check_trace(work, module, result.stderr.decode())
                if module == "pipe_main":
                    continue
                for mode in ("capture", "replace", "echo", "routed", "terminate", "kill", "bad-input"):
                    result = run(work, binary, mode, sys.executable, str(SCRIPT), str(child_dir), str(work), env=env)
                    if flags:
                        check_trace(work, mode, result.stderr.decode())
                if not flags:
                    run(work, Path("unrelated-argv-zero"), executable=str(binary))
                    discovery(work, binary)
                    inheritance(work, binary)
    print("process_runtime_test: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
