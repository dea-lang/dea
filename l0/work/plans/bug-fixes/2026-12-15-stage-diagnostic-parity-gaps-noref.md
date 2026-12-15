# Bug Fix Plan

## Close L0 stage diagnostic parity gaps

- Date: 2026-12-15
- Status: Draft
- Title: Match Stage 2 typing and signature diagnostic inventories to the L0 Stage 1 oracle
- Kind: Bug Fix
- Severity: Medium
- Stage: Shared
- Subsystem: Semantic analysis, shadow warnings, error recovery and cycle reporting
- Modules:
  - `l0/compiler/stage1_py/l0_check_lookup.py`, `l0/compiler/stage1_py/l0_check_flow.py`
  - `l0/compiler/stage1_py/l0_check_expr.py`, `l0/compiler/stage1_py/l0_signatures.py`
  - `l0/compiler/stage2_l0/src/expr_types/lookup.l0`, `l0/compiler/stage2_l0/src/expr_types/flow.l0`
  - `l0/compiler/stage2_l0/src/expr_types/expr.l0`, `l0/compiler/stage2_l0/src/expr_types/initializers.l0`
  - `l0/compiler/stage2_l0/src/type_resolve.l0`, `l0/compiler/stage2_l0/src/signatures.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/diagnostics/test_diagnostic_codes.py`
  - `l0/compiler/stage2_l0/tests/diagnostic_code_parity_test.py`,
    `l0/compiler/stage2_l0/tests/diagnostic_message_parity_test.py`
  - `l0/compiler/stage2_l0/tests/expr_types_test.l0`, `l0/compiler/stage2_l0/tests/signatures_test.l0`
  - `l0/compiler/stage2_l0/tests/fixtures/typing/`, `l0/compiler/stage2_l0/tests/fixtures/semantics/`
- Related:
  - [l0/docs/specs/compiler/diagnostic-code-policy.md](../../../docs/specs/compiler/diagnostic-code-policy.md)
  - [l0/docs/specs/compiler/diagnostic-format.md](../../../docs/specs/compiler/diagnostic-format.md)
  - [l0/work/plans/bug-fixes/closed/2026-12-15-unsupported-function-value-acceptance-noref.md](closed/2026-12-15-unsupported-function-value-acceptance-noref.md)
- Repro: Compare `--check` output per top-level `.l0` file in the two fixture directories.

## Summary

The severity is Medium because missing warnings and inconsistent error counts make compiler feedback and tooling depend
on the selected stage. Stage 1 provides a practical oracle. The separate function-value fix resolved the acceptance
discrepancy. Both stages now reject the renamed `typing_local_call_err.l0` at the initializer with `TYP-0151`.

## ADR Impact

- Decision: Restore existing L0 diagnostic parity for equivalent source conditions.
  - Scope: N/A
  - Disposition: ADR not warranted
  - ADR: None
  - Rationale: Matching individual reports to Stage 1 preserves the existing collection model, phase boundaries,
    severity rules and code meanings.

## Review evidence

The earlier local comparison used preexisting development artifacts and 71 top-level typing and semantics fixture files.
Seven inventories differed. `typing_local_call_ok.l0` was rejected by Stage 1 and accepted by Stage 2. The remaining six
differences below describe the affected code only. An extra count is relative to Stage 1.

| Fixture stem                    | Code       | Stage 1    | Stage 2    |
| ------------------------------- | ---------- | ---------- | ---------- |
| `typing_binding_identity_ok`    | `TYP-0021` | 5 warnings | 4 warnings |
| `typing_let_diag_tail_err`      | `SIG-0019` | Baseline   | 1 extra    |
| `typing_string_concat_err`      | `TYP-0315` | Baseline   | 3 extra    |
| `typing_toplet_initializer_err` | `TYP-0310` | 2          | 1          |
| `alias_cycle_main`              | `TYP-0270` | Baseline   | 2 extra    |
| `value_cycle_main`              | `SIG-0040` | 1          | 2          |

After the function-value fix, a fresh check of the same 71 entries found matching exit statuses and confirmed the six
count differences. Seven additional entries matched on codes, severities and counts but differed on diagnostic start
positions. Recheck `amb_main`, `typing_call_err`, `typing_err`, `typing_match_validation_err`, `typing_new_err`,
`typing_nullable_assignment` and `typing_nullable_widening_err` during the location comparison.

## Reproduction and scope

Before implementation, rebuild Stage 2 with the current Stage 1 and rerun the comparison from `l0/`. For each file in
`compiler/stage2_l0/tests/fixtures/{typing,semantics}/*.l0` use its parent as the project root and its stem as the
entry. Capture standard error and exit status independently even for expected failures. For example, run both commands
for one fixture.

```sh
root=compiler/stage2_l0/tests/fixtures/typing
./scripts/l0c --check -Rp "$root" typing_string_concat_err
./build/dea/bin/l0c-stage2 --check -Rp "$root" typing_string_concat_err
```

Record the current file count, additions or renames, and any differences that disappeared. Compare multisets of code,
severity, source file, line and column, including end positions where available. Extract the location field before
normalizing native separators. Preserve drive letters, spaces and distinct paths. Compare exit status separately. Do not
discard duplicates, collapse distinct source locations or infer equality from a set of codes.

## Approach

1. Minimize each confirmed discrepancy. Check declaration order and scope ancestry for the missing shadow warning.
   Investigate whether annotation lookup reports a signature error after a local failure and whether an invalid
   concatenation leaves a type that triggers a secondary return mismatch.
2. Trace expected-type checks for top-level initializers and repeated traversal of unresolved aliases and by-value
   cycles. Verify which source sites account for the differences before changing error suppression. These are
   hypotheses.
3. Match Stage 1 at the responsible pass. Retain independent errors, original spans, successful warning-only checks and
   existing phase barriers. Add focused count and location assertions alongside the wider comparison. Avoid global
   filtering or edits that merely silence the oracle.

Keep function-value handling in its own plan. No reclassification, new codes, diagnostic format change or expansion of
language support is proposed.

## Verification criteria

- Require exact agreement on fresh artifacts for all six inventories, then repeat the full comparison. Track the seventh
  case separately until its own repair lands and require parity there afterward. Report any new mismatch explicitly.
- Run the Stage 1 diagnostic trigger matrix and the Stage 2 parity, expression and signature tests. Include independent
  errors with the same code at different locations and a clean control. Verify that errors still prevent generation and
  that warning-only input remains accepted.
