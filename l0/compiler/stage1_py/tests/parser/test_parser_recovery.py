#  SPDX-License-Identifier: MIT OR Apache-2.0
#  Copyright (c) 2026 gwz

import pytest

from conftest import has_error_code
from l0_parser import Parser


CASE_DEFAULT_RECOVERY_SRC = """module main;
func main() -> int {
    case (1) {
        _ => { return 0; }
        else { return 1; }
        _ => 2;
        _ => 3;
    }
    printl_s("ok");
    return 0;
}
func later() {}
"""

CASE_STRAY_ELSE_RECOVERY_SRC = """module main;
func main() -> int {
    case (1) {
        _ => return 0;
        _ => return 1;
        else return 2;
        else return 3;
    }
    return 0;
}
"""


def diag_code_count(diagnostics, code: str) -> int:
    needle = f"[{code}]"
    return sum(1 for diagnostic in diagnostics if needle in diagnostic.message)


def diag_lines(diagnostics, code: str) -> list[int]:
    needle = f"[{code}]"
    return [diagnostic.line for diagnostic in diagnostics if needle in diagnostic.message]


def diags_for_code(diagnostics, code: str):
    needle = f"[{code}]"
    return [diagnostic for diagnostic in diagnostics if needle in diagnostic.message]


def test_parser_recovery_from_missing_semicolon(analyze_single):
    src = """
    module main;

    func first() -> int {
        let x: int = 1
        let y: int = ;
        return x;
    }

    func later() -> int {
        return 2;
    }
    """
    result = analyze_single("main", src)

    assert result.has_errors()
    assert result.cu is not None
    # We recovered from the missing semicolon on line 5, 
    # but bailed on line 6 (missing expression).
    assert len(result.diagnostics) >= 1
    assert has_error_code(result.diagnostics, "PAR-0100")


def test_parser_recovery_from_missing_import_semicolon(analyze_single):
    src = """
    module main;

    import std.io

    func ok() -> int {
        return 0;
    }

    func broken() -> int {
        let x: int = ;
        return x;
    }
    """
    result = analyze_single("main", src)

    assert result.has_errors()
    assert result.cu is not None
    assert len(result.diagnostics) >= 1
    assert has_error_code(result.diagnostics, "PAR-0321")


def test_stray_else_reports_par0123_without_top_level_cascade(analyze_single):
    src = """
    module main;
    func main() -> int {
        else let hello: int = 1;
        return 0;
    }
    """
    result = analyze_single("main", src)

    assert result.has_errors()
    # Orphaned `else` gets the specific diagnostic, not the generic expression error,
    # and recovery stays inside the function body (no top-level cascade).
    assert has_error_code(result.diagnostics, "PAR-0123")
    assert not has_error_code(result.diagnostics, "PAR-0225")
    assert not has_error_code(result.diagnostics, "PAR-0020")


def test_stray_cleanup_reports_par0506_without_top_level_cascade(analyze_single):
    src = """
    module main;
    func main() -> int {
        cleanup let hello: int = 1;
        return 0;
    }
    """
    result = analyze_single("main", src)

    assert result.has_errors()
    assert has_error_code(result.diagnostics, "PAR-0506")
    assert not has_error_code(result.diagnostics, "PAR-0225")
    assert not has_error_code(result.diagnostics, "PAR-0020")


def test_unterminated_nested_blocks_report_par0091_once():
    # Three unclosed braces previously emitted PAR-0091 once per nesting level.
    # End-of-file is terminal, so the condition is reported exactly once.
    parser = Parser.from_source("module hello;\nfunc main() {{{\n")
    parser.parse_module()

    # Exactly one diagnostic total: one PAR-0091 and no spurious top-level cascade.
    assert diag_code_count(parser.diagnostics, "PAR-0091") == 1
    assert not has_error_code(parser.diagnostics, "PAR-0020")
    assert len(parser.diagnostics) == 1


def test_single_unterminated_block_reports_par0091_once():
    # A single unclosed brace must still report PAR-0091 exactly once; the
    # end-of-file fix must not over-suppress at nesting depth one.
    parser = Parser.from_source("module hello;\nfunc main() {\n")
    parser.parse_module()

    assert diag_code_count(parser.diagnostics, "PAR-0091") == 1
    assert not has_error_code(parser.diagnostics, "PAR-0020")
    assert len(parser.diagnostics) == 1


def test_case_default_recovery_stays_inside_case():
    parser = Parser.from_source(CASE_DEFAULT_RECOVERY_SRC)
    module = parser.parse_module()
    assert [decl.name for decl in module.decls] == ["main", "later"]
    assert len(module.decls[0].body.stmts) == 3

    assert has_error_code(parser.diagnostics, "PAR-0123")
    assert diag_code_count(parser.diagnostics, "PAR-0236") == 2
    assert not has_error_code(parser.diagnostics, "PAR-0225")
    assert not has_error_code(parser.diagnostics, "PAR-0020")
    assert diag_lines(parser.diagnostics, "PAR-0123") == [5]
    assert diag_lines(parser.diagnostics, "PAR-0236") == [6, 7]

    stray_else = diags_for_code(parser.diagnostics, "PAR-0123")[0]
    assert (stray_else.line, stray_else.column) == (5, 9)
    assert (stray_else.end_line, stray_else.end_column) == (5, 13)

    duplicate_defaults = diags_for_code(parser.diagnostics, "PAR-0236")
    assert (duplicate_defaults[0].line, duplicate_defaults[0].column) == (6, 9)
    assert (duplicate_defaults[0].end_line, duplicate_defaults[0].end_column) == (6, 10)
    assert (duplicate_defaults[1].line, duplicate_defaults[1].column) == (7, 9)
    assert (duplicate_defaults[1].end_line, duplicate_defaults[1].end_column) == (7, 10)


def test_case_recovery_preserves_stray_else_boundaries():
    parser = Parser.from_source(CASE_STRAY_ELSE_RECOVERY_SRC)
    parser.parse_module()

    assert diag_code_count(parser.diagnostics, "PAR-0236") == 1
    assert diag_code_count(parser.diagnostics, "PAR-0123") == 2
    assert not has_error_code(parser.diagnostics, "PAR-0235")
    assert not has_error_code(parser.diagnostics, "PAR-0100")
    assert not has_error_code(parser.diagnostics, "PAR-0225")
    assert not has_error_code(parser.diagnostics, "PAR-0020")
    assert diag_lines(parser.diagnostics, "PAR-0236") == [5]
    assert diag_lines(parser.diagnostics, "PAR-0123") == [6, 7]


@pytest.mark.parametrize("broken, unclosed_body", [
    ("func sum(values: int[]) -> int { let total = 0; "
     "for (let i = 0; i < len(values); i = i + 1) { "
     "total = total + values[i]; } return total; }", False),
    ("func broken() -> int[] { { let inner = 0; } let outer = 1; return outer; }", False),
    ("struct Broken { field: int[]; let hidden = 0; }", False),
    ("extern func broken(values: int[]);", False),
    ("func broken(values: int[]", False),
    ("func broken(values: int[]) { let hidden = 0; { let nested = 1; }", True),
])
def test_declaration_recovery_preserves_scope(broken, unclosed_body):
    parser = Parser.from_source("module slices; " + broken)
    module = parser.parse_module()
    assert len(parser.diagnostics) == 1
    assert has_error_code(parser.diagnostics, "PAR-9401")
    assert module.decls == []

    if unclosed_body:
        return  # An unclosed body has no subsequent top-level boundary.
    parser = Parser.from_source(
        "module slices; " + broken +
        " let kept = 1; func later() -> int { else return 0; }"
    )
    module = parser.parse_module()
    assert len(parser.diagnostics) == 2
    assert has_error_code(parser.diagnostics, "PAR-9401")
    assert has_error_code(parser.diagnostics, "PAR-0123")
    assert [decl.name for decl in module.decls] == ["kept", "later"]


@pytest.mark.parametrize("spelling", ['"hello"', '""', r'"a\"b"', '"è🌍"', '"a" + "è"', "'a'", r"'\u0041'", "-0042"])
def test_complete_literal_span(analyze_single, spelling):
    """Retain physical spelling through parsing and semantic diagnostics."""
    prefix = "func bad() -> bool { return "
    result = analyze_single("main", f"module main;\n{prefix}{spelling}; }}")
    diag, = result.diagnostics
    assert "[TYP-0315]" in diag.message
    start = len(prefix) + 1
    assert (diag.line, diag.column, diag.end_line, diag.end_column) == (2, start, 2, start + len(spelling))


def test_parser_literal_span_counts_delimiters_once(analyze_single):
    """Use code-point columns for quoted case-arm recovery tokens."""
    result = analyze_single("main", 'module main;\nfunc f() { case (1) { 1 "è🌍" => 1; } }')
    diag, = diags_for_code(result.diagnostics, "PAR-0235")
    assert (diag.line, diag.column, diag.end_line, diag.end_column) == (2, 25, 2, 29)
