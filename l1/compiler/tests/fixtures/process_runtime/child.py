# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz

"""Native argv, environment, inheritance and binary stream observer."""

import os
from pathlib import Path
import sys


def inherited_file(value: str) -> bool:
    """Check whether the specified native value identifies the fixture file.

    Args:
        value: Decimal descriptor or handle passed to the fixture's parent.

    Returns:
        True when the same file crossed the spawn boundary.
    """
    fd = int(value)
    try:
        if os.name == "nt":
            import msvcrt
            import _winapi
            process = _winapi.GetCurrentProcess()
            copy = _winapi.DuplicateHandle(process, fd, process, 0, False, _winapi.DUPLICATE_SAME_ACCESS)
            fd = msvcrt.open_osfhandle(copy, os.O_RDONLY)
        else:
            fd = os.dup(fd)
    except OSError:
        return False
    try:
        return os.path.samestat(os.fstat(fd), os.stat("unselected"))
    except OSError:
        return False
    finally:
        os.close(fd)


def inherited_socket(value: str) -> bool:
    """Identify the selected socket by the address of the listening fixture.

    Args:
        value: Decimal socket descriptor or SOCKET handle.

    Returns:
        True when the socket still refers to the same loopback endpoint.
    """
    import socket
    try:
        probe = socket.socket(fileno=int(value))
    except OSError:
        return False
    try:
        return probe.getsockname() == ("127.0.0.1", int(os.environ["DEA_PROCESS_SOCKET_PORT"]))
    except OSError:
        return False
    finally:
        probe.detach()


mode = sys.argv[1]
if mode in {"control", "inheritance"}:
    assert inherited_file(sys.argv[2]) == (mode == "control")
    assert inherited_socket(sys.argv[3]) == (mode == "control")
    print("handles checked")
elif mode in {"echo", "routed"}:
    sys.stdout.buffer.write(sys.stdin.buffer.read()[::-1])
    sys.stderr.buffer.write(b"!")
elif mode in {"terminate", "kill"}:
    sys.stdin.buffer.read()
else:
    assert mode in {"capture", "replace"}
    assert sys.argv[2:] == ["", "two words", 'a\\"b', "trail\\", ";$(exit 1) * %PATH%", "caffè"], sys.argv
    assert Path("cwd-marker").is_file()
    assert os.environ.get("DEA_PROCESS_VALUE") == "final=value"
    assert os.environ.get("dea_process_value") == ("final=value" if os.name == "nt" else "lowercase")
    assert os.environ.get("DEA_PROCESS_EMPTY") == "" and os.environ.get("DEA_PROCESS_UNICODE") == "雪"
    assert os.environ.get("DEA_PROCESS_INHERITED") == ("inherited" if mode == "capture" else None)
    sys.stdout.buffer.write(b"out\x00\xff")
    sys.stderr.buffer.write(b"err\x00\xfe")
    sys.exit(37)
