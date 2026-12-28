# Bug Fix Plan

## Preserve lexical loop targets and reachable cleanup exits

- Date: 2026-12-28
- Status: Completed
- Title: Repair nested cleanup control, assignment propagation and assignment experiment replay
- Kind: Bug Fix
- Severity: Critical
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
  - Assignment experiment replay
- Origin: Verify the common semantics in L0 Stage 1 and reproduce the historical benchmark from its original inputs.
- Porting rule: Match lexical jumps, ARC lifetime and diagnostic behavior in both native compilers. Respect L1
  constants.
- Target status:
  - L0 Stage 1: Implemented
  - L0 Stage 2: Implemented
  - L1 canonical compiler: Implemented
  - Assignment experiment replay: Implemented
- Subsystem: Control flow, ARC cleanup, definite liveness and benchmark reproduction
- Modules:
  - `l0/compiler/stage1_py/l0_backend_lowering.py`, `l0/compiler/stage1_py/l0_check_liveness.py`
  - `l0/compiler/stage2_l0/src/backend/lowering.l0`, `l0/compiler/stage2_l0/src/expr_types/liveness.l0`
  - `l1/compiler/src/backend/lower.l0`, `l1/compiler/src/expr_types/stmt.l0`
  - `work/plans/bug-fixes/attachments/2026-12-28-assignment-experiments/replay.py`
- Test modules:
  - `l0/tests/fixtures/assignment_ownership/main.l0`, `l1/compiler/tests/fixtures/assignment_ownership/main.l1`
  - `l0/compiler/stage1_py/tests/type_checker/test_control_flow.py`
  - `l0/compiler/stage2_l0/tests/expr_types_test.l0`, `l1/compiler/tests/expr_types_test.l0`
- Repro: Run `redirect(false)` and `redirect(true)` in the assignment ownership fixtures with ARC tracing.

## Summary

All three compilers could release a live function owner and jump back into a loop already unwound by a return. The
resulting use after release made this critical. A skipped `?` could also trigger a spurious cleanup diagnostic, and the
assignment replay applied prototype patches to incompatible production sources.

## ADR Impact

- Decision: Apply the existing lexical loop and cleanup rules to overriding exits.
  - Scope: Shared
  - Disposition: Covered by ADR
  - ADR: `docs/decisions/0012-shared-for-header-control-flow-liveness-and-cleanup-semantics.md`
  - Rationale: Exit replacement, iteration cleanup and the exclusion of impossible paths already follow this contract.

## Findings and repairs

- The `redirect` reproducer returns a heap string from a `while` inside a `with` inside a `for`. The old cleanup emitted
  `rt_string_release(outer);` followed by `goto __lbrk_6;` into the inner loop's exit. Repeated cleanup of the header
  string produced `rc_before=0 rc_after=0 action=panic-invalid-state`. Each loop body now owns its labels. The cleanup
  walk releases the abandoned result and stops at the loop body that supplies the jump target. Both overriding jumps
  preserve the outer string and run cleanup once per iteration.
- Between `drop p` and revival, `false && maybe()?` caused `TYP-0062` at a cleanup drop. Assignment replay now checks
  whether a logical operand can execute. A dynamic gate or a reachable left operand still permits propagation. The
  separate header declaration guard checks all emitted branches because C requires visible declarations even in an
  untaken branch.
- The replay exports the parent of the prototype attachment from local Git history. The compiler inputs matched across
  that boundary. Stock and candidate share the historical workload, standard library and native support. The candidate
  patches apply only to its private Stage 1 and runtime.

## Verification

On macOS x86-64, compiler builds and replay used `/opt/local/bin/clang-mp-20` (Clang 20.1.8). The L0 suites used
`/usr/local/bin/tcc` (0.9.28rc) with a Clang-built Stage 2. L1 persistent preparation requires native compiler and
archiver executables. For the affected cases, set `L1_CC` and `L1_RUNTIME_CC` to `/opt/local/libexec/llvm-20/bin/clang`,
set `SDKROOT` with `xcrun --show-sdk-path` and put the directory of `xcrun --find ar` first on `PATH`. The Clang
compatibility test passed with `xcrun --find clang` (Apple Clang 17.0.0) under its 500 ms probe timeout.

To reproduce the coverage, run `gmake test-extended` in each of `l0/` and `l1/`. In `l1/`, also run
`gmake test-compiler TESTS=l1c_arc_trace_regression_test` and
`gmake test-compiler-trace TESTS="backend_test expr_types_test"`. Run `.venv/bin/python -m pytest -q -n 0 scripts/tests`
from the root and follow the replay commands in
[work/plans/bug-fixes/attachments/2026-12-28-assignment-experiments/README.md](../attachments/2026-12-28-assignment-experiments/README.md).

- L0 `test-stage1` passed 1,798 tests with two skips. All 60 Stage 2 tests, including triple bootstrap, and all eight
  examples passed. Both stages passed all 82 native fixtures. The workflow tests passed and the 34 Stage 2 trace tests
  reported zero leaks.
- All 105 L1 normal compiler cases passed across the suite and focused reruns. The I/O, link, Clang compatibility and
  preparation support cases used native tools on rerun. The process case required permission to bind a loopback socket.
  The tooling, productization, native fixture and example checks passed. Both `backend_test` and `expr_types_test`
  reported zero leaks under `run_trace_tests.py`, and `l1c_arc_trace_regression_test.py` passed.
- All three compilers passed an additional traced probe with a skipped assignment target operand and an inline `break`
  overriding `?` in an inner loop condition. The non-nullable header guard still reported `TYP-0156`.
- Replay produced 0 stock, 423 initial and 85 optimized guards. Paired Hamurabi and Stage 2 self-generation checks
  produced identical C within each pair. The full prototype patches also applied to the historical compiler trees.
  Simulated shallow history without the baseline failed before generation. The documented 20-pair run checked
  compatibility under concurrent test load. Historical timing results are unchanged.
- The shared `scripts/tests` suite passed 713 tests with one skip.
