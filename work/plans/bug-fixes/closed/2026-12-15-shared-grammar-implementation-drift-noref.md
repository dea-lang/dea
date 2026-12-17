# Bug Fix Plan

## Reconcile the L0 and L1 grammar references with the compilers

- Date: 2026-12-17
- Status: Completed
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
  - L0 Stage 1 (L0 grammar reference): Implemented
  - L0 Stage 2 (L0 grammar reference): Implemented
  - L1 canonical compiler (L1 grammar reference): Implemented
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
  - [l1/docs/decisions/0016-compile-time-constant-value-contexts.md](../../../../l1/docs/decisions/0016-compile-time-constant-value-contexts.md)
  - [l1/docs/reference/design-decisions.md](../../../../l1/docs/reference/design-decisions.md)
- Repro: Check `func rem(p: int*) -> int { return *p % 3; }` in an L0 module and `int[WIDTH]` in the L1 fixture.

## Summary

The L0 grammar omitted remainder and prefix dereference from the expression productions and admitted reserved operators.
The L1 reference contradicted its own `ConstIntExpr` production by requiring a literal array length. Severity is Low
because the defects affected guidance only. Both references now describe existing compiler behavior.

## ADR Impact

- Decision: Align grammar text with existing language and parser contracts.
  - Scope: N/A
  - Disposition: ADR not warranted
  - ADR: None
  - Rationale: Correcting inconsistent productions and a stale explanatory sentence leaves the accepted syntax,
    semantics and diagnostic policy intact.

## Resolution

- Updated the L0 symbol list, precedence table and expression productions. Prefix dereference binds more tightly than
  remainder. The reserved bitwise and shift tokens are documented separately from accepted operators.
- Clarified that L1 fixed-array lengths require a positive compile-time `int`. A literal or a visible constant name,
  including a qualified name, can appear between brackets. The example places `N + 1` in the initializer of `WIDTH`.

## Verification

- From `l0/`, both `./scripts/l0c` and `./build/dea/bin/l0c-stage2` accepted the example with `--check`. Both `--ast`
  outputs showed `(*p) % 3`. Both stages reported `PAR-0226` for each of `1 & 2`, `1 | 2`, `1 ^ 2`, `1 << 2`, `1 >> 2`
  and `~1`.
- From `l0/`, `../.venv/bin/python -m pytest -n 0 -q compiler/stage1_py/tests/parser/test_parser_exprs.py` passed all 11
  tests. `gmake -o venv -o install-dev-stage2 test-stage2 TESTS=parser_test` passed.
- From `l1/`, `gmake -o venv test-compiler TESTS="parser_test expr_types_test"` passed, including resolved lengths `3`
  and `4`. Local validation used Apple Clang 17.0.0 (`xcrun --find clang`) for L0 and MacPorts GCC 15.3.0
  (`/opt/local/bin/gcc-mp-15`) for L1 programs and runtime.
- `./build/dea/bin/l1c --check -Rp compiler/tests/fixtures/typing typing_const_value_contexts_ok` succeeded from `l1/`
  with an unrelated unreachable-code warning (`TYP-0031`). The same command with `typing_const_array_bounds_err`
  produced `TYP-0815` through `TYP-0817`. `typing_const_array_bound_decl_type_regression` produced two `TYP-0816`
  errors. Separate checks accepted `int[WIDTH]` and `int[dims::WIDTH]` and rejected `int[N + 1]` with `PAR-0621`.
- All EBNF production references resolved in both grammars. Markdown formatting and local link checks passed.
