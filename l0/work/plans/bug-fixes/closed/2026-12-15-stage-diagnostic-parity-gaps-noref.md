# Bug Fix Plan

## Align L0 typing and signature diagnostics across stages

- Date: 2026-12-16
- Status: Completed
- Title: Match Stage 2 typing and signature diagnostic inventories to the L0 Stage 1 oracle
- Kind: Bug Fix
- Severity: Medium
- Stage: Shared
- Subsystem: Semantic analysis, shadow warnings, error recovery and cycle reporting
- Modules:
  - `l0/compiler/stage2_l0/src/expr_types/lookup.l0`, `l0/compiler/stage2_l0/src/expr_types/flow.l0`
  - `l0/compiler/stage2_l0/src/expr_types/expr.l0`, `l0/compiler/stage2_l0/src/expr_types/patterns.l0`
  - `l0/compiler/stage2_l0/src/parser/shared.l0`, `l0/compiler/stage2_l0/src/name_resolver.l0`
  - `l0/compiler/stage2_l0/src/type_resolve.l0`, `l0/compiler/stage2_l0/src/signatures.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/diagnostics/test_diagnostic_codes.py`, `scripts/diagnostic_message_parity.py`
  - `l0/compiler/stage2_l0/tests/diagnostic_inventory_parity_test.py`
  - `l0/compiler/stage2_l0/tests/diagnostic_code_parity_test.py`,
    `l0/compiler/stage2_l0/tests/diagnostic_message_parity_test.py`
  - `l0/compiler/stage2_l0/tests/expr_types_test.l0`, `l0/compiler/stage2_l0/tests/signatures_test.l0`
  - `l0/compiler/stage2_l0/tests/fixtures/typing/`, `l0/compiler/stage2_l0/tests/fixtures/semantics/`
- Related:
  - [l0/docs/specs/compiler/diagnostic-code-policy.md](../../../../docs/specs/compiler/diagnostic-code-policy.md)
  - [l0/docs/specs/compiler/diagnostic-format.md](../../../../docs/specs/compiler/diagnostic-format.md)
  - [l0/work/plans/bug-fixes/closed/2026-12-15-unsupported-function-value-acceptance-noref.md](2026-12-15-unsupported-function-value-acceptance-noref.md)
- Repro: Compare `--check` output per top-level `.l0` file in the two fixture directories.

## Summary

Stage 2 now matches Stage 1 on the typing and semantics fixture inventories. Missing warnings, extra errors and
misplaced highlights affected compiler feedback and tooling, warranting Medium severity. The separate function-value
repair already restored rejection of `typing_local_call_err.l0` with `TYP-0151`. No diagnostic codes, severity rules or
accepted language constructs changed.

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

Rebuilding Stage 2 with the current Stage 1 confirmed all six count differences across the same 71 entries. All exit
statuses agreed. Seven other entries had different start positions (`amb_main`, `typing_call_err`, `typing_err`,
`typing_match_validation_err`, `typing_new_err`, `typing_nullable_assignment` and `typing_nullable_widening_err`).
Comparing rendered caret widths also caught `typing_case_diag_err`. In total, 14 fixtures differed.

## Changes

- Check shadowing before binding a validated match arm. The nested `BoxedText(value)` arm now warns at the arm start.
- Resolve local annotations, casts and allocation types using completed signatures. Report unknown types at their use
  sites and keep the independent annotation error. Failed arithmetic and ordered comparisons produce no result type for
  a secondary return mismatch. The message tests exercise `SIG-0010` on a parameter type and `TYP-0271` on a cast
  target, matching the diagnostic phase for each.
- Keep the first top-level binding and check its initializer against the last successfully resolved type after a
  duplicate. Release the replaced table entry. The duplicate definition still fails name resolution.
- Report alias cycles at their declarations and unresolved aliases at actual uses. The shared `TYP-0270` trigger uses a
  top-level cast because Stage 2 skips function bodies after signature errors. A separate Stage 1 test retains the
  original function-body case. Report one by-value cycle at the first affected declaration in Stage 1 order, visiting
  structs before enums.
- Point ambiguity warnings at the conflicting import. Highlight the supplied argument, local initializer, assigned value
  or returned expression for type mismatches. Measure AST spans using token text and count Unicode code points in
  strings. Parser recovery still includes literal delimiters.

## Scope boundary

Stage 2 still skips function bodies after signature errors. In separate probes, Stage 1 reported additional errors in
those bodies after a cyclic alias. An unknown parameter type also produced an additional location-free `TYP-0002` in
Stage 1. Both stages rejected these programs. Aligning that recovery behavior would change the phase boundary.

## Reproduction and verification

Run from `l0/` with the repository environment.

```sh
make install-dev-stage2
../.venv/bin/python compiler/stage2_l0/tests/diagnostic_inventory_parity_test.py
```

The test checks each top-level `.l0` file in the typing and semantics fixture directories with both compilers, using
`--check -Rp` with the absolute parent directory and module stem. It compares exit status and multisets of code,
severity, file, line, column and rendered caret width. Multiline snippets expose only the first line. Diagnostic wording
and report order are outside this comparison.

- All 73 entries and 183 diagnostics agreed after adding `alias_cycle_use_main` and `typing_argument_spans_err`.
  Replaying the original output detected all 14 differences. Synthetic Windows drive, UNC and mixed-separator paths with
  spaces matched equivalent spellings. Distinct paths, case, POSIX backslashes and duplicate reports stayed distinct.
  Native Windows execution was outside the local macOS checks.
- Both compilers generated C for `typing_ok` without diagnostics and `typing_binding_identity_ok` with five warnings.
  Apple Clang 17 compiled all four outputs as C99 objects. The Stage 2 warning fixture also produced eight unused-value
  warnings in Clang. Both compilers returned 1 and emitted no C for `typing_let_diag_tail_err`,
  `typing_string_concat_err`, `typing_toplet_initializer_err`, `typing_local_call_err` and `typing_argument_spans_err`.
- Local macOS validation passed `make test-stage1` (1,760 tests), `make test-stage2-trace` (34 checks with zero leaked
  objects or strings), `make check-examples` (eight examples) and `make test-workflows`.
- All 60 Stage 2 cases passed across `make test-stage2` and the focused rerun. The full run passed 59 cases including
  triple bootstrap. After separating the signature and cast message cases, the code, message and inventory parity tests
  all passed together. Repository tests (`python -m pytest -q -n 0 scripts/tests`) passed with 666 tests and one skip.
