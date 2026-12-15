# Bug Fix Plan

## Reject unsupported function values during L0 analysis

- Date: 2026-12-15
- Status: Draft
- Title: Reject first-class function values consistently in both L0 stages before C generation
- Kind: Bug Fix
- Severity: High
- Stage: Shared
- Subsystem: Expression typing, call resolution and analysis barriers
- Modules:
  - `l0/compiler/stage1_py/l0_check_expr.py`, `l0/compiler/stage1_py/l0_check_flow.py`
  - `l0/compiler/stage2_l0/src/expr_types/expr.l0`, `l0/compiler/stage2_l0/src/expr_types/lookup.l0`
  - `l0/compiler/stage2_l0/src/c_emitter/types.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/type_checker/test_expr_typechecker_calls.py`
  - `l0/compiler/stage1_py/tests/diagnostics/test_diagnostic_codes.py`
  - `l0/compiler/stage2_l0/tests/fixtures/typing/typing_local_call_ok.l0`
  - `l0/compiler/stage2_l0/tests/expr_types_test.l0`, `l0/compiler/stage2_l0/tests/l0c_codegen_test.py`
- Related:
  - [l0/docs/reference/c-backend-design.md](../../../docs/reference/c-backend-design.md)
  - [l0/docs/specs/compiler/diagnostic-code-policy.md](../../../docs/specs/compiler/diagnostic-code-policy.md)
  - [l0/work/plans/bug-fixes/2026-12-15-stage-diagnostic-parity-gaps-noref.md](2026-12-15-stage-diagnostic-parity-gaps-noref.md)
- Repro: Compare `--check` and `--gen` for `typing_local_call_ok` under the two L0 compilers.

## Summary

The severity is High because Stage 2 accepts a program that aborts the compiler during generation. The positive test
makes a promise the backend cannot honor. Both stages need a source diagnostic at the unsupported use, even if the local
is never called.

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

From `l0/` reproduce with the same project root for both stages.

```sh
fixtures=compiler/stage2_l0/tests/fixtures/typing
./scripts/l0c --check -Rp "$fixtures" typing_local_call_ok
./build/dea/bin/l0c-stage2 --check -Rp "$fixtures" typing_local_call_ok
./build/dea/bin/l0c-stage2 --gen -Rp "$fixtures" typing_local_call_ok
```

The local review used the existing development artifacts. Stage 1 rejected the call with `TYP-0189`. Stage 2 accepted
`--check` and aborted `--gen` with `ICE-1291` and exit status 134. That status describes the observed host. Confirm on a
fresh Stage 2 build before changing the test.

## Scope and approach

Stage 1 can infer a function signature for a bare reference but resolves a named call through module symbols. Stage 2's
`etc_infer_call` can fall through to expression inference for a visible local and accept `TY_FUNC`. Its C type emitter
explicitly rejects function pointers. Test the suspected escape of the signature into local storage with an unused
binding and a grouped reference.

1. Distinguish callee resolution from value expression checking. Reject a bare function used as a value in Stage 1
   first, then match the decision in Stage 2. Cover inferred locals, qualified and external names, arguments, discarded
   expressions and returns. Preserve declaration lookup, real calls, constructors, nullary variants and intrinsics.
2. Keep the error on the offending reference. Suppress only derivative failures from the poisoned binding and preserve
   independent errors, including truly unknown callees. Retain the emitter's internal invariant guard.
3. Replace `test_typing_local_call_ok` and the misleading positive fixture expectation with negative coverage,
   coordinating any rename with the parity corpus. Add a direct `return increment(41);` control. Document the L0
   restriction. Do not introduce L1 function pointers, indirect calls or a new runtime representation.

## Diagnostic-code planning

The [docs/specs/compiler/diagnostic-code-catalog.md](../../../../docs/specs/compiler/diagnostic-code-catalog.md) assigns
`TYP-0189` to unknown or ambiguous callees. It does not describe a known function used as data. First check whether
`TYP-0151` (symbol is not a value) covers the misuse. If a distinct diagnostic is needed, provisionally use the vacant
`TYP-0184` in the existing call range for unsupported L0 function values. Recheck the live catalog and both registries
at implementation, choose another unused nearby slot if occupied, and reuse the Stage 1 code exactly. No new block is
needed.

## Verification criteria

- Both stages reject the original and unused-binding variants in `--check` and `--gen` with matching code, severity,
  count and source span, a normal compilation failure, no generated C and no abort.
- Compile positive fixtures as C99 and run the direct-call control, checking for `42`. Include qualified calls, linked
  externs, shadowing and constructor controls. Retain the existing arity and argument diagnostics.
- Run the focused typing, diagnostic parity and code generation tests and `make triple-test` from `l0/`. Check the same
  fixture in the wider parity comparison without counting it as a separate reporting fix.
