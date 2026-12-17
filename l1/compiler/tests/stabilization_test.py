#!/usr/bin/env python3
#
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz
#

"""Exercise public L1 tool workloads against independent filesystem oracles."""

import os
from pathlib import Path
import subprocess
import tempfile

from file_runtime_test import build, build_fault_library, check_trace
from os_runtime_test import runtime_c_compiler, require_success

FIXTURES = Path(__file__).resolve().parent / "fixtures/stabilization"
TRACE = ("--trace-arc", "--trace-memory")


def run(binary: Path, source: Path, target: Path, *, error: str = "", fault: tuple[str, ...] = ()) -> bytes:
    """Check status, diagnostics and resource traces for one invocation.

    Args:
        binary: Compiled tool or fault driver.
        source: Input path.
        target: Destination path.
        error: Expected diagnostic prefix, empty for success.
        fault: Optional workload and native fault selector.

    Returns:
        Program stdout bytes.

    Raises:
        AssertionError: Exit status, diagnostic or trace mismatch.
    """
    argument = str(source)
    if os.name == "nt":
        argument = argument.replace("\\", "/", 1)
    result = subprocess.run([binary, *fault, argument, target], cwd=binary.parent, capture_output=True, timeout=60)
    assert result.returncode == int(bool(error)), (binary, fault, result.stdout, result.stderr[-3000:])
    if error:
        assert error.encode() + b" " in result.stderr, (fault, error, result.stderr[-3000:])
        assert not result.stdout
    if fault or binary.parent.name == "traced":
        check_trace(binary.parent, binary.stem, result.stderr.decode("utf-8"))
    elif not error:
        assert not result.stderr, result.stderr
    return result.stdout


def index_cases(binary: Path, work: Path) -> None:
    """Verify sorted traversal, exact publication and preservation on failure.

    Args:
        binary: Source indexer.
        work: Private working directory.
    """
    tree = work / "source 雪"
    tree.mkdir()
    (tree / "z.l1").write_bytes(b"module z;\r\n")
    nested = tree / "a space"
    nested.mkdir()
    (nested / "雪.l1").write_bytes(b"//" + b"x" * 4093 + b"\n\nmodule snow;")
    (nested / "empty.l1").touch()
    (tree / "b.l1").write_bytes(b"module b;")
    (tree / "ignore.l1m").touch()
    try:
        (tree / "link.l1").symlink_to(tree / "z.l1")
    except OSError as exc:
        if os.name != "nt" or exc.winerror != 1314:
            raise

    dest = work / "output space"
    dest.mkdir()
    target = dest / "index.tsv"
    expected = "a space/empty.l1\t0\na space/雪.l1\t2\nb.l1\t0\nz.l1\t1\n".encode()
    for previous in (None, b"stale index"):
        if previous is not None:
            target.write_bytes(previous)
        run(binary, tree, target)
        assert target.read_bytes() == expected
        assert list(dest.iterdir()) == [target]
    run(binary, tree / "missing", target, error="list not-found")
    assert target.read_bytes() == expected
    blocked = dest / "occupied"
    blocked.mkdir()
    run(binary, tree, blocked, error="replace")
    run(binary, tree, dest / "absent/index.tsv", error="temporary")
    assert blocked.is_dir() and set(dest.iterdir()) == {target, blocked}


def copy_cases(binary: Path, work: Path) -> None:
    """Check EOF, exact binary output, counts and exclusive creation.

    Args:
        binary: Binary copier.
        work: Private working directory.
    """
    source = work / "input 雪.bin"
    target = work / "copy 雪.bin"
    run(binary, source, target, error="open not-found")
    assert not target.exists()
    block = bytes(range(256)) * 16
    large = block + block[::-1] + bytes(4096) + b"\x00\xff\r\n\x1a"
    for data in (b"", block, large):
        source.write_bytes(data)
        assert run(binary, source, target).splitlines() == [str(len(data)).encode()]
        assert target.read_bytes() == data
        target.unlink()
    target.write_bytes(b"protected")
    run(binary, source, target, error="create already-exists")
    assert target.read_bytes() == b"protected"


def fault_cases(binary: Path, work: Path) -> None:
    """Drive short transfers and terminal errors through the real tools.

    Args:
        binary: Traced driver linked to the file probe.
        work: Private working directory.
    """
    tree = work / "modules"
    tree.mkdir()
    source = tree / "x.l1"
    data = bytes(range(256))
    source.write_bytes(data)
    target = work / "result"
    for mode in ("12", "13"):
        assert run(binary, source, target, fault=("copy", mode)).splitlines() == [b"256"]
        assert target.read_bytes() == data
        target.unlink()
    for mode, error in [("1", "read"), ("2", "write no-space"), ("3", "write"), ("4", "close"),
                        ("9", "read timeout"), ("10", "write timeout")]:
        run(binary, source, target, error=error, fault=("copy", mode))
        assert not target.exists()
    target.write_bytes(b"previous")
    before = set(work.iterdir())
    for mode, error in [("1", "read"), ("2", "write no-space"), ("4", "close")]:
        run(binary, tree, target, error=error, fault=("index", mode))
        assert target.read_bytes() == b"previous" and set(work.iterdir()) == before


def main() -> int:
    """Build checked, traced and fault-injected L1 clients.

    Returns:
        Zero after both workloads pass.
    """
    cc = runtime_c_compiler()
    print(require_success([cc, "--version"]).stdout.splitlines()[0], flush=True)
    profile = os.environ.get("LOCALAPPDATA") if os.name == "nt" else None
    with tempfile.TemporaryDirectory(prefix="dea tools ", dir=profile) as tmp:
        root = Path(tmp)
        for label, flags in [("checked", ()), ("traced", TRACE)]:
            work = root / label
            work.mkdir()
            index_cases(build(work, "source_indexer", cc, flags, project_root=FIXTURES), work)
            copy_cases(build(work, "binary_copier", cc, flags, project_root=FIXTURES), work)
        library = build_fault_library(root, cc)
        fault_cases(build(root, "fault_driver", cc, TRACE, project_root=FIXTURES, library=library), root)
    print("stabilization_test: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
