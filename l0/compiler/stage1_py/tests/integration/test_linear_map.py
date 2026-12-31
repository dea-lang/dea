# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz

"""Exercise raw map alignment through the Python compiler's native output."""

from pathlib import Path

import pytest

from l0c import main

STDLIB = Path(__file__).resolve().parents[3] / "shared/l0/stdlib"
RUNTIME = Path(__file__).resolve().parents[3] / "shared/runtime"
INPUTS = ["-Rs", str(STDLIB), "--runtime-include", str(RUNTIME)]


FIXTURE = Path(__file__).resolve().parents[4] / "tests/fixtures/linear_map/raw_map.l0"


@pytest.mark.parametrize("mode", ((), ("--check-basic",), ("--unchecked",)))
def test_raw_map_alignment(mode, capfd):
    """Keep every header aligned across growth, removal and odd payload sizes."""
    with pytest.raises(SystemExit) as result:
        main(["--run", *INPUTS, *mode, str(FIXTURE)])
    output = capfd.readouterr()
    assert result.value.code == 0, output.err


@pytest.mark.parametrize("mode", ((), ("--check-basic",), ("--unchecked",)))
@pytest.mark.parametrize("key, value, capacity", (
    (-1, 1, 1), (1, -1, 1), (2147483647, 0, 1), (2147483639, 1, 1),
    (1, 1, -1), (1, 1, 2147483647),
    ("2147483647 - sizeof(LinearMapEntryBase) - 1", 1, 1),
    ("2147483647 - sizeof(LinearMapEntryBase)", 0, 1),
))
def test_raw_map_size_failures(key, value, capacity, mode, tmp_path, capfd):
    """Reject negative and unrepresentable padded sizes before allocation."""
    path = tmp_path / "bad_map.l0"
    path.write_text(
        f"module bad_map; import std.linear_map; func main() {{ lm_create({key}, {value}, {capacity}); }}",
        encoding="utf-8",
    )
    with pytest.raises(SystemExit) as result:
        main(["--run", *INPUTS, *mode, str(path)])
    output = capfd.readouterr()
    assert result.value.code != 0 and "linear map:" in output.err, output.err

    if isinstance(key, str):
        expected = "aligned entry size overflow" if key.endswith(" - 1") else "entry size overflow"
        assert expected in output.err, output.err
