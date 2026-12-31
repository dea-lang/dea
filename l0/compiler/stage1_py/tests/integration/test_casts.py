"""
Comprehensive tests for cast expressions in L0.

Tests both type checking and code generation.
"""

#  SPDX-License-Identifier: MIT OR Apache-2.0
#  Copyright (c) 2026 gwz

import re
from pathlib import Path
from textwrap import dedent

import pytest

from conftest import has_error_code
import l0_backend
from l0_driver import L0Driver
from l0c import main as l0c_main


UNWRAP_FIXTURES = Path(__file__).resolve().parents[4] / "tests/fixtures/optional_unwrap_cast"


@pytest.mark.parametrize("name", ("absent_ptr", "absent_raw", "absent_numeric"))
def test_optional_unwrap_conversion_checks_presence(name, codegen_single, compile_and_run, tmp_path):
    """Compile accepted unwrap conversions as C99 and fail on dynamic absence."""
    source = (UNWRAP_FIXTURES / f"{name}.l0").read_text(encoding="utf-8")
    generated, diagnostics = codegen_single(name, source)
    assert generated is not None, diagnostics
    success, _, stderr = compile_and_run(generated, tmp_path, strict_c99=True)
    assert not success and "unwrap of empty optional" in stderr, stderr


@pytest.mark.parametrize("name", ("present", "nested_optional", "implicit_nested", "nested_layout"))
def test_present_optional_unwrap_conversions(name, codegen_single, compile_and_run, tmp_path):
    """Retain pointer identity, numeric widening and single evaluation."""
    source = (UNWRAP_FIXTURES / f"{name}.l0").read_text(encoding="utf-8")
    generated, diagnostics = codegen_single(name, source)
    assert generated is not None, diagnostics
    success, _, stderr = compile_and_run(generated, tmp_path, strict_c99=True)
    assert success, stderr


@pytest.mark.parametrize("name", ("absent_ptr", "absent_raw", "absent_numeric"))
@pytest.mark.parametrize("runtime_mode", ((), ("--check-basic",), ("--unchecked",)))
def test_optional_unwrap_conversion_runtime_modes(name, runtime_mode, capfd):
    """Require the unwrap failure even when pointer tracking is relaxed."""
    source = UNWRAP_FIXTURES / f"{name}.l0"
    runtime_include = UNWRAP_FIXTURES.parents[2] / "compiler/shared/runtime"
    with pytest.raises(SystemExit) as failure:
        l0c_main(["--run", *runtime_mode, "--runtime-include", str(runtime_include), str(source)])
    output = capfd.readouterr()
    assert failure.value.code != 0
    assert "unwrap of empty optional" in output.err, output


def test_invalid_optional_unwrap_conversions(capsys, tmp_path):
    """Reject invalid casts with stable codes before C generation."""
    source = UNWRAP_FIXTURES / "invalid.l0"
    expected = sorted(
        (str(line), code)
        for line, text in enumerate(source.read_text(encoding="utf-8").splitlines(), 1)
        for code in re.findall(r"TYP-\d+", text)
    )
    for mode in ("--check", "--gen"):
        output_file = tmp_path / "invalid_unwrap.c"
        args = [mode, str(source)]
        if mode == "--gen":
            args = [mode, "-o", str(output_file), str(source)]
        with pytest.raises(SystemExit) as failure:
            l0c_main(args)
        output = capsys.readouterr()
        actual = re.findall(r":(\d+):\d+\(invalid\): error: \[(TYP-\d+)\]", output.err)
        assert failure.value.code == 1 and not output.out and not output_file.exists(), output
        assert sorted(actual) == expected, output.err


def write_tmp(tmp_path, name: str, src: str):
    path = tmp_path / name
    path.write_text(dedent(src))
    return path


def _analyze_single(tmp_path, name: str, src: str):
    path = write_tmp(tmp_path, f"{name}.l0", src)

    driver = L0Driver()
    driver.search_paths.add_project_root(tmp_path)

    return driver.analyze(name)


# ============================================================================
# Cast expression type checking tests
# ============================================================================


def test_casts_basic_types(tmp_path):
    """Test basic casts between compatible types."""
    result = _analyze_single(
        tmp_path,
        "casts",
        """
        module casts;
        
        func int_to_optional(n: int) -> int? {
            return n as int?;
        }
        
        func optional_to_int(n: int?) -> int {
            if (n != null) {
                return n as int;
            } else {
                return 0;
            }
        }
        
        func pointer_to_nullable(p: int*) -> int*? {
            return p as int*?;
        }
        
        func nullable_to_pointer_or_default(p: int*?, default: int*) -> int* {
            if (p != null) {
                return p as int*;
            } else {
                return default;
            }
        }
        """,
    )

    # Try to generate C code

    assert result.has_errors() == False

    backend = l0_backend.Backend(result)
    c_code = backend.generate()

    assert c_code is not None

    assert not result.has_errors()

def test_casts_pointer_nullability(tmp_path):
    """Test casts involving pointer nullability."""
    result = _analyze_single(
        tmp_path,
        "casts",
        """
        module casts;

        func pointer_to_nullable(p: int*) -> int*? {
            return p as int*?;
        }
        
        func nullable_to_pointer(p: int*?) -> int* {
            if (p != null) {
                return p as int*;
            } else {
                return null;  // Should be a type error (cannot return null for non-nullable)
            }
        }
        """,
    )

    assert result.has_errors()
    assert len(result.diagnostics) == 1
    assert has_error_code(result.diagnostics, "TYP-0315")

def test_casts_wrong_types(tmp_path):
    """Test casts with wrong types."""
    result = _analyze_single(
        tmp_path,
        "casts",
        """
        module casts;

        func bad_string_to_int() -> int {
            return "hello" as int;   // Should be a type error (string cannot be cast to int)
        }
        
        func bad_int_to_string() -> string {
            return 42 as string;     // Should be a type error (int cannot be cast to string)
        }
        
        func bool_to_int_cast(flag: bool) -> int {
            return flag as int;      // Likely unsafe; should be rejected once cast rules are enforced
        }
        """,
    )

    assert result.has_errors()
    assert len(result.diagnostics) == 3
    assert len([d for d in result.diagnostics if "TYP-0230" in d.message]) == 3

def  test_casts_wrong_enum_struct(tmp_path):
    """Test casts involving enums and structs."""
    result = _analyze_single(
        tmp_path,
        "casts",
        """  
        module casts;  
  
        enum Color {  
            Red;  
            Green;  
            Blue;  
        }   
        struct Point {  
            x: int;  
            y: int;  
        }
        func enum_to_int(c: Color) -> int {
            return c as int;
        }
        func int_to_enum(n: int) -> Color {
            return n as Color;
        }
        func struct_to_pointer(p: Point) -> Point* {
            return p as Point*;
        }
        func pointer_to_struct(p: Point*) -> Point {
            return p as Point;
        }
        """,
    )

    assert result.has_errors()
    assert len(result.diagnostics) == 4

    assert len([d for d in result.diagnostics if "TYP-0230" in d.message]) == 4


@pytest.mark.parametrize("name", ("nested_optional", "implicit_nested", "nested_layout"))
@pytest.mark.parametrize("runtime_mode", ((), ("--check-basic",), ("--unchecked",)))
def test_nested_optional_runtime_modes(name, runtime_mode, capfd):
    """Preserve nested values and owners in every runtime checking mode.

    Args:
        name: Level-owned native fixture.
        runtime_mode: Pointer validation options.
        capfd: Captured compiler and child output.
    """
    compiler_root = UNWRAP_FIXTURES.parents[2] / "compiler"
    with pytest.raises(SystemExit) as result:
        l0c_main(["--run", *runtime_mode, "--sys-root", str(compiler_root / "shared/l0/stdlib"),
                  "--runtime-include", str(compiler_root / "shared/runtime"),
                  str(UNWRAP_FIXTURES / f"{name}.l0")])
    output = capfd.readouterr()
    assert result.value.code == 0, output.err
