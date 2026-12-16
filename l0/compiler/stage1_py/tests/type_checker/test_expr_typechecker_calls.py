"""
Tests for function call type checking.
"""

#  SPDX-License-Identifier: MIT OR Apache-2.0
#  Copyright (c) 2026 gwz

from pathlib import Path

import pytest

from conftest import has_error_code


FUNCTION_VALUES = Path(__file__).resolve().parents[4] / "tests/fixtures/function_values"


def test_call_arity_errors(analyze_single):
    src = """
    module main;

    func foo(x: int) -> void { return; }

    func main() -> int {
        foo();
        foo(1, 2);
        return 0;
    }
    """

    result = analyze_single("main", src)
    assert result.has_errors()
    assert has_error_code(result.diagnostics, "TYP-0183")


def test_call_argument_type_mismatch(analyze_single):
    src = """
    module main;

    func foo(x: int) -> void { return; }

    func main() -> int {
        foo("hi");
        return 0;
    }
    """

    result = analyze_single("main", src)
    assert result.has_errors()
    assert has_error_code(result.diagnostics, "TYP-0312")


@pytest.mark.parametrize("operation", ["vec_free", "vec_clear"])
def test_string_vector_rejects_raw_cleanup(analyze_single, operation):
    """Reject raw cleanup even after passing the vector through a parameter.

    Args:
        analyze_single: Stage 1 analysis fixture.
        operation: Raw cleanup function to check.
    """
    result = analyze_single("main", f"""
        module main;
        import std.vector;

        func raw_cleanup(words: StringVector*) {{
            {operation}(words);
        }}

        func main() {{
            raw_cleanup(sv_create(1));
        }}
    """)
    assert has_error_code(result.diagnostics, "TYP-0312")


def test_type_alias_struct_constructor_call(analyze_single):
    src = """
    module main;

    struct Point {
        x: int;
        y: int;
    }

    type Alias = Point;

    func main() -> int {
        let p: Alias = Alias(3, 4);
        return p.x + p.y;
    }
    """

    result = analyze_single("main", src)
    assert not result.has_errors()


@pytest.mark.parametrize("use", ["return callback(41);", "return 0;"])
def test_function_value_fails_at_initializer(analyze_single, use):
    """Report only the source of the invalid binding, even when it is never called."""
    result = analyze_single("main", f"""\
        module main;
        func increment(value: int) -> int {{ return value + 1; }}
        func main() -> int {{
            let callback = increment;
            {use}
        }}
    """)
    diagnostic, = result.diagnostics
    assert diagnostic.kind == "error"
    assert diagnostic.message == "[TYP-0151] function 'increment' cannot be used as a value in L0"
    assert (diagnostic.line, diagnostic.column, diagnostic.end_line, diagnostic.end_column) == (4, 20, 4, 29)


def test_function_value_contexts(analyze_single):
    """Reject each function reference and preserve independent errors inside a rejected call."""
    source = (FUNCTION_VALUES / "rejected.l0").read_text(encoding="utf-8")
    result = analyze_single("rejected", source)
    assert [(d.line, d.column, d.message.split()[0]) for d in result.diagnostics] == [
        (27, 21, "[TYP-0151]"),  # Grouped initializer
        (29, 10, "[TYP-0189]"),  # Unknown call in an argument
        (30, 22, "[TYP-0151]"),  # Annotated initializer
        (32, 15, "[TYP-0151]"),  # Argument
        (33, 5, "[TYP-0151]"),  # Qualified function
        (34, 5, "[TYP-0151]"),  # Qualified extern
        (35, 5, "[TYP-0180]"),  # Indirect call
        (36, 5, "[TYP-0183]"),  # Wrong arity
        (36, 15, "[TYP-0151]"),  # Argument checked despite arity error
        (38, 12, "[TYP-0151]"),  # Return
    ]
    assert all(d.kind == "error" for d in result.diagnostics)


def test_named_calls_and_local_values(analyze_single):
    """Keep local value reads distinct from direct calls and constructors."""
    source = (FUNCTION_VALUES / "direct.l0").read_text(encoding="utf-8")
    result = analyze_single("direct", source)
    assert not result.diagnostics
