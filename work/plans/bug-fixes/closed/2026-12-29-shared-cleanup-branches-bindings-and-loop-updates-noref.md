# Bug Fix Plan

## Preserve cleanup branches, lexical bindings and loop updates

- Date: 2026-12-29
- Status: Completed
- Title: Correct cleanup lowering and control flow across nested headers and loop updates
- Kind: Bug Fix
- Severity: Critical
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: Independent review of cleanup operand and header reachability.
- Porting rule: Match shared behavior across all three compilers. Keep raw arrays, startup analysis and slice checks in
  L1.
- Target status:
  - L0 Stage 1: Implemented
  - L0 Stage 2: Implemented
  - L1 canonical compiler: Implemented
- Subsystem: Header binding, propagation, liveness, C emission, startup dependencies and slice lifetimes
- Modules:
  - `l0/compiler/stage1_py/l0_check_expr.py`, `l0/compiler/stage1_py/l0_check_flow.py`
  - `l0/compiler/stage1_py/l0_backend_lowering.py`, `l0/compiler/stage1_py/l0_backend_state.py`
  - `l0/compiler/stage1_py/l0_scope_context.py`, `l0/compiler/stage2_l0/src/scope_context.l0`
  - `l1/compiler/src/scope_context.l0`
  - `l0/compiler/stage2_l0/src/expr_types/`, `l0/compiler/stage2_l0/src/backend/`
  - `l1/compiler/src/expr_types/`, `l1/compiler/src/backend/`
  - `l1/compiler/src/slice_lifetimes.l0`, `l1/compiler/src/expr_types/startup.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/type_checker/test_control_flow.py`
  - `l0/compiler/stage1_py/tests/backend/test_trace_arc.py`
  - `l0/compiler/stage2_l0/tests/l0c_stage2_arc_trace_regression_test.py`
  - `l1/compiler/tests/l1c_arc_trace_regression_test.py`
  - `l0/compiler/stage2_l0/tests/expr_types_test.l0`, `l1/compiler/tests/expr_types_test.l0`
  - `l1/compiler/tests/slice_lifetimes_test.l0`
  - `l0/compiler/stage2_l0/tests/fixtures/`, `l1/compiler/tests/fixtures/`
- Related:
  - `work/plans/bug-fixes/closed/2026-12-29-shared-cleanup-operand-and-header-reachability-noref.md`
  - `docs/specs/compiler/diagnostic-code-catalog.md`
- Repro: Nest `with (let n: int? = v?)` under an inline cleanup that returns. Observe the body and cleanup on success.

## Summary

The two native compilers can silently skip a successful initializer's body and cleanup, leaking an owned string. Earlier
header expressions can also select the wrong local, and L1 can let a slice of a local array escape into caller storage.
These incorrect results and lifetime risks warrant Critical severity.

## ADR Impact

- Decision: Distinguish the lexical visibility of a nullable header binding from its storage for early cleanup.
  - Scope: Shared
  - Disposition: Amend ADR
  - ADR: `docs/decisions/0012-shared-for-header-control-flow-liveness-and-cleanup-semantics.md`
  - Rationale: Specify sequential header lookup and permit type-only uses on skipped initialization paths.
- Decision: Clarify when L0 runs the single cleanup block on header failure.
  - Scope: L0
  - Disposition: Amend ADR
  - ADR: `l0/docs/decisions/0010-with-statement-cleanup.md`
  - Rationale: Only inline registration depends on completed header items. Block cleanup also runs on the first failure.
- Decision: Apply cleanup transfers to the affected path and visit loop updates only on surviving backedges.
  - Scope: Shared
  - Disposition: Covered by ADR
  - ADR: `docs/decisions/0012-shared-for-header-control-flow-liveness-and-cleanup-semantics.md`
  - Rationale: Lowering, liveness, slice checks and startup analysis must agree on executable continuations.

## Findings and repairs

### Regressions

1. A failure-only `return`, `break` or `continue` could stop native emission on success. Both native backends now save
   and restore fallthrough around propagation cleanup for tagged values and niche pointers. The nested body, remaining
   initializers and ARC cleanup run on success.
2. The skipped-binding guard rejected type-only operands. All three compilers type check `sizeof` without requiring
   storage. L1 defers the access check inside intrinsic `len` until the operand type is known. Fixed arrays need no
   read. Strings, slices and shadowing callables still require initialized arguments.

### Existing defects

1. Nullable header slots previously shadowed outer reads, writes and their own initializers as soon as the backend
   reserved storage. Each slot is now visible only to block cleanup until the initializer completes.
2. L1 slice analysis discarded inner update jumps. It now carries slice origins on `break` and `continue` to the
   enclosing loop, catching stores of a local array view into caller storage.
3. The slice checker now uses the Boolean proofs recorded for propagation, including casts, comparisons and compound
   conditions with a dynamic prefix. It still visits the evaluated prefix.
4. L1 captures loop condition failures from the converged loop head, after initialization and all reachable updates.
   This removes the spurious failure before the first assignment to stable backing.
5. Dead statements could emit undeclared C names. All backends stop block emission at unconditional transfers. L1 also
   omits branches proven unreachable by flow analysis. Source warnings remain visible.
6. A cleanup can remove the last path to an update. All checkers retain ordinary type errors and suppress impossible
   dropped reads. L1 excludes dead updates from startup and slice checks, and preserves live updates when replaying
   cleanup after a return. A terminating initializer bypasses the rest of the loop.

## Scope and diagnostics

Keep the existing cleanup order, nullable representation and loop targets. Reuse `TYP-0156`, `TYP-0150`, `TYP-0055` and
`TYP-0818` with their existing assignments. No syntax, ABI or diagnostic allocation changes are required.

## Verification

The macOS x86-64 checks used Apple Clang 17 for compiler builds and L1 tests, and TinyCC for L0 suites. L1 used the
rebuilt L0 Stage 2 compiler via `L1_BOOTSTRAP_L0C`. The level commands reused the shared virtual environment and the
separately built compilers and runtime.

- In `l0/`, `gmake test-stage1` passed 1,836 tests with two skips. The final control-flow and ARC modules passed 87 and
  45 tests respectively, including the new ARC case. `gmake test-stage2` passed all 60 cases including triple bootstrap.
  The updated `l0c_stage2_arc_trace_regression_test` also passed separately. All 34 cases in `gmake test-stage2-trace`
  passed without leaks. `gmake check-examples test-workflows` passed all eight examples and the workflow checks.
- In both levels, `gmake test-native-fixtures FULL=1` passed. Each L0 compiler accepted 37 fixtures and rejected 57 as
  expected. L1 accepted 90 and rejected 144. The negative tests distinguish an unavailable header access (`TYP-0156`), a
  reachable dropped read (`TYP-0150`) and a type error in a dead update (`TYP-0311`). L1 checks the exact locations of
  four unsafe slice stores (`TYP-0818`) and two startup reads (`TYP-0055`).
- In `l1/`, `gmake test-compiler` in selector groups passed all 105 normal cases and the additional
  `l1c_arc_trace_regression_test`. The process runtime case requires permission to bind a local loopback socket.
  `gmake check-examples` passed all four examples.
  `gmake test-docgen test-docker-wine-runner test-tooling test-productization` passed with 14 skips.
  `gmake test-compiler-trace TESTS="expr_types_test slice_lifetimes_test backend_test slice_trace_test"` passed with no
  object or string leaks.
- From each level, run `typing_with_paths_ok` with `--run --trace-memory --trace-arc` and
  `-Rp compiler/stage2_l0/tests/fixtures/typing` for L0 or `-Rp compiler/tests/fixtures/typing` for L1. All three runs
  had zero errors and leaks, as did `typing_startup_update_ok` and `slice_lifetime_cleanup_loop_ok` with L1.
- The positive review cases ran successfully on both L0 compilers and L1 where applicable. A separate generated matrix
  ran 36 combinations per compiler with no errors or leaks. It crossed return, break and continue with one or two inline
  registrations or a cleanup block, tagged or niche nullable values and successful or failed initialization. Each
  combination checked a shadowed heap string and the effects of a later initializer.
- At the root, `.venv/bin/python -m pytest -n 0 -q scripts/tests` passed 713 checks with one skip.
