# Bug Fix Plan

## Reconcile the L0 and L1 grammar references with the compilers

- Date: 2026-12-15
- Status: Draft
- Title: Correct L0 expression productions and L1 fixed-array length guidance
- Kind: Bug Fix
- Severity: Low
- Scope: Shared
- Targets:
  - L0 Stage 1 (L0 grammar reference)
  - L0 Stage 2 (L0 grammar reference)
  - L1 canonical compiler (L1 grammar reference)
- Origin: Compare each level's reference with its parser, semantic checks and existing fixtures.
- Porting rule: Verify one L0 text against both stages. Correct L1 constant-bound prose independently and preserve
  level-specific operators.
- Target status:
  - L0 Stage 1 (L0 grammar reference): Pending
  - L0 Stage 2 (L0 grammar reference): Pending
  - L1 canonical compiler (L1 grammar reference): Pending
- Subsystem: Language reference, expression precedence and array type suffixes
- Modules:
  - `l0/docs/reference/grammar.md`, `l1/docs/reference/grammar.md`
  - `l0/compiler/stage1_py/l0_parser.py`, `l0/compiler/stage2_l0/src/parser/expr.l0`
  - `l1/compiler/src/parser/type_ref.l0`, `l1/compiler/src/type_resolve/ref.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/parser/test_parser_exprs.py`, `l0/compiler/stage2_l0/tests/parser_test.l0`
  - `l1/compiler/tests/parser_test.l0`, `l1/compiler/tests/expr_types_test.l0`
  - `l1/compiler/tests/fixtures/typing/typing_const_value_contexts_ok.l1`
- Related:
  - [l1/docs/decisions/0016-compile-time-constant-value-contexts.md](../../../l1/docs/decisions/0016-compile-time-constant-value-contexts.md)
  - [l1/docs/reference/design-decisions.md](../../../l1/docs/reference/design-decisions.md)
- Repro: Compare `return *p % 3;` with L0 section 6 and `int[WIDTH]` in the L1 fixture with the literal-only sentence.

## Summary

The severity is Low. The references can mislead readers about valid source, but the parsers and existing fixtures
provide a way to resolve the contradictions. The review found documentation drift by inspection. There is no evidence
here of a compiler regression.

## ADR Impact

- Decision: Align grammar text with existing language and parser contracts.
  - Scope: N/A
  - Disposition: ADR not warranted
  - ADR: None
  - Rationale: Correcting inconsistent productions and a stale explanatory sentence leaves the accepted syntax,
    semantics and diagnostic policy intact.

## Current state and approach

1. In L0, check `func rem(p: int*) -> int { return *p % 3; }` in a module. Both parsers include `%` with multiplication
   and division and `*` as recursive prefix dereference. The precedence list omits remainder, `MulExpr` omits it too,
   and `UnaryExpr` lacks dereference despite the list. Update the symbol list in section 1.4, the precedence list and
   both productions together.
2. Compare `1 & 2`, `1 | 2`, `1 ^ 2`, `1 << 2`, `1 >> 2` and `~1` with the reserved-operator tests. The EBNF admits
   these expressions even though the parsers diagnose them. Move them to a reserved-token note, connect `AndExpr`
   directly to equality and relational expressions directly to addition. Preserve `&&`, `||`, casts and postfix binding.
3. In L1, `ConstIntExpr` and `ps_parse_const_int_expr` already allow an integer literal or a visible constant reference,
   including a qualified name. Later prose requires a literal. Replace that sentence with the positive compile-time
   `int` requirement. The fixture uses `const N: int = 3;`, `const WIDTH: int = N + 1;` and `int[WIDTH]`. Distinguish
   arithmetic in a referenced constant from direct `int[N + 1]` syntax.

Limit the fix to the affected references, examples and their version dates. Do not enable reserved L0 operators, remove
L1 bitwise support, broaden constant evaluation or change diagnostics.

## Verification criteria

- Check the L0 positive example and inspect both ASTs for `(*p) % 3`. Run the existing parser cases for `PAR-0226` on
  each reserved operator and verify the edited grammar has no dangling productions.
- From `l1/` check `typing_const_value_contexts_ok` with `-Rp compiler/tests/fixtures/typing`. Confirm lengths 3 and 4
  in `expr_types_test` and keep coverage of nonconstant, wrong-type and nonpositive bounds (`TYP-0815` through
  `TYP-0817`).
- Compare the final examples with the level-specific tests and verify Markdown links and formatting. Resolve any newly
  discovered implementation discrepancy separately.
