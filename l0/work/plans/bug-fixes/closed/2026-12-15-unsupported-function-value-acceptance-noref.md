# Bug Fix Plan

## Reject unsupported function values during L0 analysis

- Date: 2026-12-15
- Status: Completed
- Title: Reject first-class function values consistently in both L0 stages before C generation
- Kind: Bug Fix
- Severity: High
- Stage: Shared
- Subsystem: Expression typing, call resolution and analysis barriers
- Modules:
  - `l0/compiler/stage1_py/l0_check_expr.py`, `l0/compiler/stage1_py/l0_check_flow.py`
  - `l0/compiler/stage1_py/l0_check_lookup.py`, `l0/compiler/stage1_py/l0_check_state.py`
  - `l0/compiler/stage2_l0/src/expr_types/expr.l0`, `l0/compiler/stage2_l0/src/expr_types/lookup.l0`
  - `l0/compiler/stage2_l0/src/expr_types/flow.l0`, `l0/compiler/stage2_l0/src/expr_types/state.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/type_checker/test_expr_typechecker_calls.py`
  - `l0/tests/fixtures/function_values/`
  - `l0/compiler/stage2_l0/tests/fixtures/typing/typing_local_call_err.l0`
  - `l0/compiler/stage2_l0/tests/expr_types_test.l0`, `l0/compiler/stage2_l0/tests/l0c_codegen_test.py`
- Related:
  - [l0/docs/reference/grammar.md](../../../../docs/reference/grammar.md)
  - [l0/docs/reference/c-backend-design.md](../../../../docs/reference/c-backend-design.md)
  - [l0/docs/specs/compiler/diagnostic-code-policy.md](../../../../docs/specs/compiler/diagnostic-code-policy.md)
  - [l0/work/plans/bug-fixes/closed/2026-12-15-stage-diagnostic-parity-gaps-noref.md](2026-12-15-stage-diagnostic-parity-gaps-noref.md)
- Repro: Compare `--check` and `--gen` for `typing_local_call_err` under the two L0 compilers.

## Summary

Both stages now reject a function in value position at the offending reference. The severity is High because Stage 2
accepted the original program during analysis and aborted during C generation. The fix preserves direct calls and the
existing C ABI.

## ADR Impact

- Decision: Enforce the existing L0 boundary between callable declarations and runtime values.
  - Scope: N/A
  - Disposition: ADR not warranted
  - ADR: None
  - Rationale: Rejecting an unsupported expression during analysis preserves the existing language surface, internal
    signature types and direct-call ABI.

## Review evidence

The fixture declares `increment(value: int) -> int` and uses it as follows.

```text
func call_local_function_value() -> int {
    let callback = increment;
    return callback(41);
}
```

The original review used the existing development artifacts. A fresh local build with Apple Clang 17 reproduced the
discrepancy in `typing_local_call_ok`. Stage 1 reported `TYP-0189` on the call. Stage 2 accepted `--check` and aborted
`--gen` with `ICE-1291` (exit 134 on this host). With the call removed, both stages accepted the binding and failed in C
type emission. Grouping the initializer had the same effect.

## Resolution

Both checkers exposed function signatures through variable references. Stage 2 also accepted a local signature by
falling back to expression inference for the callee. Direct calls now resolve named declarations separately from value
expressions. Both stages reject bare, qualified and external functions used as values. They retain the `ICE-1291`
emitter guard.

A failed function initializer records its local name for error recovery without giving it a callable type. Dependent
reads and calls no longer produce secondary unknown-name or inference errors. The checkers still inspect arguments for
independent errors, including supplied parameters when arity is wrong. Constructors, nullary variants and intrinsics
keep their dedicated handling.

The [docs/specs/compiler/diagnostic-code-catalog.md](../../../../../docs/specs/compiler/diagnostic-code-catalog.md) and
both registries were rechecked. `TYP-0151` covers a known symbol used as a value. `TYP-0189` remains for unknown or
ambiguous callees and `TYP-0180` for non-name callees. The provisional `TYP-0184` remains unused.

## Verification

Reproduce the original case from `l0/` with the renamed negative fixture.

```sh
fixtures=compiler/stage2_l0/tests/fixtures/typing
for compiler in ./scripts/l0c ./build/dea/bin/l0c-stage2; do
    "$compiler" --check -Rp "$fixtures" typing_local_call_err
    "$compiler" --gen -Rp "$fixtures" typing_local_call_err
done
```

- Both commands in both stages exited 1 with empty standard output and one `TYP-0151` highlighting `increment` at line
  13, column 20. The unused binding produced the same single error at its initializer. The combined negative fixture
  matched on all ten codes, severities and spans, including the independent unknown call and arity error. Both stages
  use the same function-value message. The existing `TYP-0183` arity messages differ in wording.
- The direct-call control returned 42 with C99 output from each stage compiled by Apple Clang 17 and GCC 15. It covers a
  parameter sharing a function's name, qualified calls, a linked extern, an alias constructor, enum variants and
  intrinsics.
- All 71 top-level typing and semantics fixtures agreed on `--check` exit status. The diagnostic parity plan tracks six
  count differences and seven further differences in start positions.
- Local L0 validation passed with `make test-stage1` (1,746 tests), `make test-stage2` (59 tests including triple
  bootstrap), `make test-stage2-trace` (34 checks with zero leaked object or string pointers), `make check-examples`
  (eight examples) and `make test-workflows`. The seven Stage 1 call tests also passed after extending the mixed-error
  fixture.
