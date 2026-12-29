# Bug Fix Plan

## Check evaluated operands and available header bindings in cleanup

- Date: 2026-12-29
- Status: Completed
- Title: Preserve evaluated propagation, cleanup precedence and header binding identity
- Kind: Bug Fix
- Severity: Critical
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: Review of cleanup exit capture and registration prefixes.
- Porting rule: Match Stage 1 for shared semantics. L1 also resolves intrinsic calls and checks slice and startup paths.
- Target status:
  - L0 Stage 1: Implemented
  - L0 Stage 2: Implemented
  - L1 canonical compiler: Implemented
- Subsystem: Expression typing, cleanup flow, binding availability, slice lifetimes and C lowering
- Modules:
  - `l0/compiler/stage1_py/l0_check_flow.py`, `l0/compiler/stage1_py/l0_check_liveness.py`
  - `l0/compiler/stage1_py/l0_check_state.py`, `l0/compiler/stage1_py/l0_backend_lowering.py`
  - `l0/compiler/stage2_l0/src/expr_types/`, `l0/compiler/stage2_l0/src/backend/lowering.l0`
  - `l1/compiler/src/expr_types/`, `l1/compiler/src/sem_context.l0`
  - `l1/compiler/src/slice_lifetimes.l0`, `l1/compiler/src/backend/lower.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/type_checker/test_control_flow.py`
  - `l0/compiler/stage2_l0/tests/expr_types_test.l0`, `l1/compiler/tests/expr_types_test.l0`
  - `l1/compiler/tests/slice_lifetimes_test.l0`
  - `l0/compiler/stage2_l0/tests/fixtures/typing/`, `l1/compiler/tests/fixtures/typing/`
  - `l0/compiler/stage2_l0/tests/fixtures/native.toml`, `l1/compiler/tests/fixtures/native.toml`
- Related:
  - `work/plans/bug-fixes/closed/2026-12-28-shared-with-cleanup-reachability-noref.md`
  - `docs/specs/compiler/diagnostic-code-catalog.md`
- Repro: Check `shadow` in `typing_with_operands_err`. A null result from `maybe` skips the declaration of `later`.

## Summary

The first cleanup could write 71 into a shadowed outer local initialized to 37 when the second initializer failed. This
silent wrong result warrants Critical severity. Without an outer declaration, all three compilers emitted invalid C.
Separate false positives rejected valid programs whose only apparent propagation was inside an unevaluated operand or
whose slice store followed an overriding cleanup.

## ADR Impact

- Decision: Follow only evaluated operands and preserve the first overriding transfer in each cleanup sequence.
  - Scope: Shared
  - Disposition: Covered by ADR
  - ADR: `docs/decisions/0012-shared-for-header-control-flow-liveness-and-cleanup-semantics.md`
  - Rationale: Impossible exits must not affect liveness, ownership or the pending continuation.
- Decision: Keep the lexical identity of header bindings when an exit skips their initialization.
  - Scope: Shared
  - Disposition: Amend ADR
  - ADR: `docs/decisions/0012-shared-for-header-control-flow-liveness-and-cleanup-semantics.md`
  - Rationale: State which bindings have storage on partial inline cleanup paths and preserve nullable block cleanup.

## Findings and repairs

- Capturing a propagation exit for `sizeof(maybe()?)` before a dropped pointer was revived caused `TYP-0150`. L0
  recognizes the bare intrinsic. L1 records the resolved `sizeof` or fixed-array `len` call separately in each cleanup
  context. The operands remain type checked. Runtime lengths and ordinary shadowing callables still evaluate arguments.
  The syntactic block guard for short-circuited logical branches is unchanged.
- In L1 a spurious shorter registration prefix could expose a pending module binding (`TYP-0055`) or a local slice
  backing (`TYP-0818`). Startup and slice analysis use the same call facts as propagation capture. Capture happens after
  call resolution and before a store, declaration, branch or inline return registration.
- L1 slice analysis applied each inline cleanup to every exit produced by the previous statement. It now carries the
  original exit separately and advances only fallthrough. A replacing transfer ends the sequence even when two returns
  have the same kind. A successful `?` still reaches the rest of the sequence.
- All three checkers guard skipped declarations by binding identity for each registered prefix. An unavailable header
  variable hides any outer local, including its dropped state. Reads, writes and drops report the existing `TYP-0156`,
  including for nullable inline bindings. Block cleanup retains its predeclared nullable slots. Each backend stops
  emitting inline cleanup at an unconditional transfer, so dead uses cannot produce invalid C.

## Verification

The macOS x86-64 checks used Apple Clang 17 for compiler builds and L1 tests, and TCC for L0 suites. L1 used the rebuilt
L0 Stage 2 compiler via `L1_BOOTSTRAP_L0C`.

- In `l0/`, `gmake test-stage1` passed 1,828 tests with two skips. All 60 `gmake test-stage2` cases passed, including
  triple bootstrap. All 34 `gmake test-stage2-trace` cases passed without leaks. The workflow checks and all eight
  examples passed.
- In each level, `gmake test-native-fixtures FULL=1` passed. Each L0 compiler checked 92 fixtures and L1 checked 228.
  The new `typing_with_operands_ok` checks call counts and cleanup results. Its negative counterpart checks seven
  unavailable references and genuine dropped reads. L1 also checks reachable and unreachable slice stores.
- In `l1/`, focused `gmake test-compiler` runs passed the eight smoke cases and four additional cases selected by
  `TESTS="locals_test slice_lifetimes_test l1c_cleanup_policy_ice_test l1c_arc_trace_regression_test"`. All four
  examples passed. The documentation, Wine runner, tooling and productization checks passed with 14 skips.
- In `l1/`, `gmake test-compiler-trace TESTS="expr_types_test slice_lifetimes_test backend_test slice_trace_test"`
  passed all four cases with zero leaked objects or strings.
- Per compiler, 80 generated combinations of cleanup overrides and local shadows compiled and ran. All 20 matching
  unguarded reads and stores reported `TYP-0156` at the expected source locations. The cases covered initializer and
  return propagation, explicit return, break and continue.
- Review probes and controls matched the expected diagnostics in 17 cases per L0 compiler and 38 cases in L1. Running
  `typing_with_operands_ok` on all three compilers and `slice_lifetime_cleanup_override_ok` on L1 with
  `--run --trace-memory --trace-arc` produced no errors, object leaks or string leaks.
- Four L1 checks varied the type of `data` in `len((data)?)` between fixed array and string across cleanup prefixes.
  Only the all-array case could reach the pointer revival without possible propagation.
- At the root, `.venv/bin/python -m pytest -n 0 -q scripts/tests` passed 713 tests with one skip.
