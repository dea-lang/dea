# Bug Fix Plan

## Improve L0 semantic error recovery and literal spans

- Date: 2026-12-17
- Status: Completed
- Title: Preserve valid bindings, highlight whole literals and recover from independent errors in both L0 stages
- Kind: Bug Fix
- Severity: Medium
- Stage: Shared
- Subsystem: Name and signature resolution, expression checking, cycle detection and diagnostic spans
- Modules:
  - `l0/compiler/stage1_py/l0_signatures.py`, `l0/compiler/stage1_py/l0_analysis.py`,
    `l0/compiler/stage1_py/l0_driver.py`
  - `l0/compiler/stage1_py/l0_locals.py`, `l0/compiler/stage1_py/l0_expr_types.py`,
    `l0/compiler/stage1_py/l0_check_*.py`
  - `l0/compiler/stage1_py/l0_lexer.py`, `l0/compiler/stage1_py/l0_parser.py`
  - `l0/compiler/stage2_l0/src/name_resolver.l0`
  - `l0/compiler/stage2_l0/src/signatures.l0`, `l0/compiler/stage2_l0/src/signature_layouts.l0`
  - `l0/compiler/stage2_l0/src/types.l0`, `l0/compiler/stage2_l0/src/type_resolve.l0`
  - `l0/compiler/stage2_l0/src/expr_types.l0`, `l0/compiler/stage2_l0/src/expr_types/`
  - `l0/compiler/stage2_l0/src/lexer.l0`, `l0/compiler/stage2_l0/src/parser/shared.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/integration/test_toplet.py`
  - `l0/compiler/stage1_py/tests/type_checker/test_type_checker_cycles.py`
  - `l0/compiler/stage1_py/tests/diagnostics/test_diagnostic_codes.py`,
    `l0/compiler/stage1_py/tests/parser/test_parser_recovery.py`
  - `l0/compiler/stage2_l0/tests/backend_test.l0`, `l0/compiler/stage2_l0/tests/name_resolver_test.l0`
  - `l0/compiler/stage2_l0/tests/expr_types_test.l0`, `l0/compiler/stage2_l0/tests/signatures_test.l0`
  - `l0/compiler/stage2_l0/tests/parser_test.l0`, `l0/compiler/stage2_l0/tests/diagnostic_inventory_parity_test.py`
  - `l0/compiler/stage2_l0/tests/fixtures/typing/`, `l0/compiler/stage2_l0/tests/fixtures/semantics/`
- Related:
  - [l0/work/plans/bug-fixes/closed/2026-12-15-stage-diagnostic-parity-gaps-noref.md](2026-12-15-stage-diagnostic-parity-gaps-noref.md)
  - [l0/docs/specs/compiler/diagnostic-format.md](../../../../docs/specs/compiler/diagnostic-format.md)
  - [l0/docs/specs/compiler/diagnostic-code-policy.md](../../../../docs/specs/compiler/diagnostic-code-policy.md)
  - [docs/specs/compiler/diagnostic-code-catalog.md](../../../../../docs/specs/compiler/diagnostic-code-catalog.md)
  - [docs/decisions/0013-compiler-diagnostic-collection-parser-recovery-and-phase-barriers.md](../../../../../docs/decisions/0013-compiler-diagnostic-collection-parser-recovery-and-phase-barriers.md)
  - [l0/docs/decisions/0026-stage2-semantic-result-and-pass-ordering.md](../../../../docs/decisions/0026-stage2-semantic-result-and-pass-ordering.md)
- Repro: Run `--check` with either compiler on the `recovery_*` entries under
  `l0/compiler/stage2_l0/tests/fixtures/semantics/`.

## Summary

Both stages now preserve a usable declaration and its own initializer, underline complete literal spellings, and
continue independent checks after a semantic failure. Each independent inline layout cycle is reported at a member.
These changes address misleading and missing diagnostics on rejected programs.

## ADR Impact

- Decision: Keep one declaration and its own resolved type together during duplicate binding recovery.
  - Scope: L0
  - Disposition: New ADR
  - ADR: `l0/docs/decisions/0029-duplicate-binding-recovery.md`
  - Rationale: Name lookup, signature tables and initializer checking need a common rule for binding identity after a
    duplicate.
- Decision: Use physical source spelling and Unicode code-point columns for literal spans.
  - Scope: Shared
  - Disposition: Covered by ADR
  - ADR: `docs/decisions/0009-logical-lexer-error-recovery-tokens-and-codepoint-columns.md`
  - Rationale: Including the delimiters applies the existing source coordinate model and preserves lexer recovery spans.
- Decision: Continue semantic checking where the required declarations and types remain usable.
  - Scope: L0
  - Disposition: New ADR
  - ADR: `l0/docs/decisions/0030-semantic-error-recovery.md`
  - Rationale: Both implementations need the same rules for incomplete semantic results and safe downstream checks.
- Decision: Report each independent by-value type cycle once at a declaration in that cycle.
  - Scope: L0
  - Disposition: New ADR
  - ADR: `l0/docs/decisions/0031-inline-layout-cycles.md`
  - Rationale: Cycle membership determines both diagnostic ownership and which layout dependencies are unusable.

## Findings and changes

- Both stages previously paired the first top-level initializer with the last resolved annotation. A declaration
  `let value: int = 0;` followed by `let value: string = "text";` now produces only `RES-0010` on the second line. Name
  resolution still diagnoses every duplicate. Stage 2 now quotes the complete module name. Signature resolution keeps
  the first resolvable pair and updates the existing symbol when an earlier candidate failed. A genuine initializer
  error stays attached to the selected declaration. Cross-kind duplicates cannot replace it. In
  `typing_toplet_initializer_err` both stages retain `TYP-0310` on line 9 and `RES-0010` on line 14, with no mismatch on
  line 13.
- Starting a line with `func bad() -> int { return "hello"; }` previously yielded five carets. The result is now
  `TYP-0315` at columns `[28, 35)`. Stage 1 retains the exclusive lexer column even when a byte escape is normalized.
  Stage 2 retains the original escape spelling alongside its decoded value. Both parsers count delimiters exactly once,
  including in an enclosing expression. Lexer recovery spans and synchronization are unchanged.
- A function parameter of unknown type previously caused an internal `TYP-0002` in Stage 1. Stage 2 skipped all bodies
  after a signature error. Both now skip the unusable function and check unrelated bodies, initializers and call
  arguments. With `func broken(x: Missing) -> int { return 0; }` and the preceding `bad` example, both report only
  `SIG-0019` and `TYP-0315`. A failed body does not invalidate its signature. An unavailable initializer still binds its
  local name for recovery. Stage 2 releases partial tables through `AnalysisResult`.
- Both stages previously reported the first blocked layout, even when it was outside a cycle. Iterative strongly
  connected component analysis now distinguishes actual members from downstream dependents. For `Dependent -> A`,
  `A -> B -> A` and `C -> C`, both report `SIG-0040` at `A` and `C`. The diagnostic follows real edges from the earliest
  member in module and declaration order. Struct fields, enum payloads and inline optionals contribute dependencies.
  Pointers break them. Failed layouts propagate only through inline dependencies. Alias cycles retain one `SIG-0020` per
  participating alias and real unresolved uses retain `TYP-0270`.

## Scope and compatibility

Only L0 diagnostic recovery changed. Lexer and parser errors still gate semantic analysis. All errors prevent code
generation and warnings permit it. The diagnostic catalog, CLI format, valid-program semantics and C ABI are unchanged.

## Reproduction and verification

Run from `l0/` with the repository environment.

```sh
make install-dev-stage2
../.venv/bin/python compiler/stage2_l0/tests/diagnostic_inventory_parity_test.py
make test-extended
```

- Both compilers agreed on 78 top-level typing and semantics fixtures. The five `recovery_*` entries also have
  independent expectations for codes, severity, multiplicity, file, line, column and rendered width. Parser and semantic
  tests cover raw exclusive ends for empty strings, escaped quotes, Unicode text, byte escapes, signed decimal spellings
  and enclosing expressions. Simulated Windows drive, UNC and mixed-separator paths with spaces matched. Different
  paths, case and POSIX backslashes stayed distinct. Native Windows execution was outside the local macOS checks.
- Both compilers returned 1 and emitted no C for all five new failing entries under `--gen`. Apple Clang 17 compiled
  clean and shadowing-warning controls as C99. All four executables returned zero and preserved the decoded value of
  `'\u0041'`. Both stages also compiled `typing_ok` and `typing_binding_identity_ok` to C99 objects, with zero and five
  L0 warnings respectively. Clang issued eight unused-value warnings for the latter Stage 2 output.
- Reversing two imports and using three Python hash seeds preserved cycle locations and paths in both stages. A separate
  reachability check on 24 generated graphs confirmed component ownership and every reported edge. Both compilers
  checked a 1,500-declaration acyclic chain.
- Local macOS validation with the existing workspace environment and an isolated offline uv cache passed
  `gmake -j 2 -o venv test-extended`. It covered 1,771 Stage 1 checks, 60 Stage 2 tests including triple bootstrap,
  eight examples and all workflows. All 34 Stage 2 trace checks reported zero leaked objects and strings.
- After the duplicate message correction, the focused name resolver trace passed with zero leaks. A fresh Stage 2 build
  passed the resolver test and all three diagnostic comparisons (code, message and inventory).
- Repository tests passed with 666 tests and one skip.
