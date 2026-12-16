#  SPDX-License-Identifier: MIT OR Apache-2.0
#  Copyright (c) 2026 gwz

from pathlib import Path

import pytest

from l0_backend import Backend
from l0_c_names import CNames
from l0_driver import L0Driver


def test_cross_module_execution(tmp_path, write_l0_file, search_paths, compile_and_run):
    write_l0_file(
        "util.math",
        """
        module util.math;

        func add(a: int, b: int) -> int {
            return a + b;
        }
        """,
    )

    write_l0_file(
        "main",
        """
        module main;

        import std.io;
        import util.math;

        func main() -> int {
            let v: int = add(20, 22);
            printl_i(v);
            return v;
        }
        """,
    )

    driver = L0Driver(search_paths=search_paths)
    result = driver.analyze("main")
    assert not result.has_errors(), result.diagnostics

    backend = Backend(result)
    c_code = backend.generate()

    success, stdout, stderr = compile_and_run(c_code, tmp_path)
    assert stdout.strip().splitlines()[-1] == "42"


@pytest.mark.parametrize("entry", ["forward", "reverse"])
def test_qualified_type_names(entry, tmp_path, search_paths, compile_and_run):
    """Compile and run both import orders for formerly colliding struct and enum names."""
    fixtures = Path(__file__).resolve().parents[4] / "tests/fixtures/qualified_type_names"
    search_paths.add_project_root(fixtures)
    result = L0Driver(search_paths=search_paths).analyze(entry)
    assert not result.has_errors(), result.diagnostics
    generated = Backend(result).generate()
    success, _, stderr = compile_and_run(generated, tmp_path, strict_c99=True)
    assert success, stderr
    for module in ("aaa_bbb", "7aaa_bbb"):
        assert f"struct l0_{module}_V {{" in generated
        assert f"enum l0_{module}_8Read_Out_tag {{" in generated


@pytest.mark.parametrize(("module", "name", "expected"), [
    ("net", "http_parse", "l0_net_10http_parse"),
    ("net.http", "parse", "l0_net_http_parse"),
    ("net_http", "parse", "l0_8net_http_parse"),
    ("net._io", "__", "l0_net_3_io_2__"),
    ("net_", "HTTP_Count", "l0_4net__10HTTP_Count"),
    ("net_", "http_count", "l0_4net__10http_count"),
    ("net", "switch", "l0_net_switch"),
    ("net", "l0_kw_switch", "l0_net_12l0_kw_switch"),
])
def test_qualified_value_encoding(module, name, expected):
    """Functions and globals share the same component boundaries in C."""
    names = CNames()
    assert names.mangle_function_name(module, name) == expected
    assert names.mangle_let_name(module, name) == expected


@pytest.mark.parametrize("entry", ["forward", "reverse_order"])
def test_qualified_value_names(entry, tmp_path, search_paths, compile_and_run):
    """Check colliding qualified calls, mutable globals and entry forwarding in both import orders."""
    fixtures = Path(__file__).resolve().parents[4] / "tests/fixtures/qualified_value_names"
    search_paths.add_project_root(fixtures)
    result = L0Driver(search_paths=search_paths).analyze(entry)
    assert not result.has_errors(), result.diagnostics
    generated = Backend(result).generate()
    for symbol in ("l0_net_10http_parse", "l0_net_http_parse", "l0_8net_http_parse", "l0_net_10http_limit"):
        assert f"l0_int {symbol}(void);" in generated
    wrapper = generated.partition("/* C entry point wrapper */")[2]
    for symbol in ("l0_net_9http_text", "l0_net_http_text"):
        assert f"static l0_string {symbol} =" in generated
        assert f"rt_string_release({symbol});" in wrapper
    success, _, stderr = compile_and_run(generated, tmp_path, strict_c99=True)
    assert success, stderr


def test_intrinsics_and_qualified_owners(tmp_path, search_paths, compile_and_run):
    """Execute bare intrinsics alongside locals and qualified module declarations."""
    fixtures = Path(__file__).resolve().parents[4] / "tests/fixtures/intrinsic_names"
    search_paths.add_project_root(fixtures)
    result = L0Driver(search_paths=search_paths).analyze("positive")
    assert not result.has_errors(), result.diagnostics
    success, _, stderr = compile_and_run(Backend(result).generate(), tmp_path, strict_c99=True)
    assert success, stderr
