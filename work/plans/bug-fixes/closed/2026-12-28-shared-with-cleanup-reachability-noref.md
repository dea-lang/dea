# Bug Fix Plan

## Separate normal cleanup from overriding exits

- Date: 2026-12-29
- Status: Completed
- Title: Preserve cleanup and binding liveness across propagation, returns and loop jumps
- Kind: Bug Fix
- Severity: Critical
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: Review of nested loop exits and assignment propagation.
- Porting rule: Use the Stage 1 diagnostics and normal cleanup semantics in both native compilers.
- Target status:
  - L0 Stage 1: Implemented
  - L0 Stage 2: Implemented
  - L1 canonical compiler: Implemented
- Subsystem: Control flow, liveness and ARC cleanup
- Modules:
  - `l0/compiler/stage1_py/l0_analysis.py`, `l0/compiler/stage1_py/l0_c_types.py`
  - `l0/compiler/stage1_py/l0_scope_context.py`
  - `l0/compiler/stage1_py/l0_backend_lowering.py`, `l0/compiler/stage1_py/l0_check_flow.py`
  - `l0/compiler/stage1_py/l0_check_expr.py`
  - `l0/compiler/stage1_py/l0_locals.py`, `l0/compiler/stage2_l0/src/locals.l0`, `l1/compiler/src/locals.l0`
  - `l0/compiler/stage1_py/l0_check_liveness.py`, `l0/compiler/stage1_py/l0_check_state.py`
  - `l0/compiler/stage2_l0/src/expr_types/flow.l0`, `l0/compiler/stage2_l0/src/expr_types/liveness.l0`
  - `l0/compiler/stage2_l0/src/expr_types/state.l0`
  - `l0/compiler/stage2_l0/src/expr_types/expr.l0`, `l0/compiler/stage2_l0/src/expr_types/lookup.l0`
  - `l1/compiler/src/expr_types/stmt.l0`, `l1/compiler/src/expr_types/state.l0`
  - `l1/compiler/src/expr_types/expr.l0`, `l1/compiler/src/expr_types/lookup.l0`
  - `l1/compiler/src/expr_types/liveness.l0`, `l1/compiler/src/slice_lifetimes.l0`
  - `l1/compiler/src/expr_types/startup.l0`
  - `l0/compiler/stage2_l0/src/sem_context.l0`, `l1/compiler/src/sem_context.l0`
  - `l0/compiler/stage2_l0/src/backend/lowering.l0`, `l1/compiler/src/backend/lower.l0`
  - `l0/compiler/stage2_l0/src/scope_context.l0`, `l1/compiler/src/scope_context.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/type_checker/test_control_flow.py`
  - `l0/compiler/stage2_l0/tests/expr_types_test.l0`, `l1/compiler/tests/expr_types_test.l0`
  - `l0/compiler/stage2_l0/tests/fixtures/typing/typing_with_exit_liveness.l0`
  - `l1/compiler/tests/fixtures/typing/typing_with_exit_liveness.l1`
  - `l0/compiler/stage2_l0/tests/fixtures/typing/typing_with_propagation.l0`
  - `l1/compiler/tests/fixtures/typing/typing_with_propagation.l1`
  - `l0/compiler/stage2_l0/tests/fixtures/typing/typing_with_jump_err.l0`
  - `l0/compiler/stage2_l0/tests/fixtures/typing/typing_with_jump_ok.l0`
  - `l1/compiler/tests/fixtures/typing/typing_with_jump_err.l1`
  - `l1/compiler/tests/fixtures/typing/typing_with_jump_ok.l1`
  - `l0/compiler/stage2_l0/tests/fixtures/typing/typing_with_replay_err.l0`
  - `l0/compiler/stage2_l0/tests/fixtures/typing/typing_with_replay_ok.l0`
  - `l1/compiler/tests/fixtures/typing/typing_with_replay_err.l1`
  - `l1/compiler/tests/fixtures/typing/typing_with_replay_ok.l1`
  - `l0/compiler/stage2_l0/tests/fixtures/typing/typing_with_prefix_err.l0`
  - `l0/compiler/stage2_l0/tests/fixtures/typing/typing_with_prefix_ok.l0`
  - `l1/compiler/tests/fixtures/typing/typing_with_prefix_err.l1`
  - `l1/compiler/tests/fixtures/typing/typing_with_prefix_ok.l1`
  - `l1/compiler/tests/fixtures/typing/typing_with_const_prefix_err.l1`
  - `l1/compiler/tests/fixtures/typing/typing_with_const_prefix_ok.l1`
  - `l1/compiler/tests/fixtures/typing/typing_const_scope_startup_err.l1`
  - `l1/compiler/tests/fixtures/typing/typing_startup_prefix_err.l1`
  - `l1/compiler/tests/fixtures/typing/typing_startup_prefix_indirect_err.l1`
  - `l1/compiler/tests/fixtures/typing/typing_startup_prefix_opaque_err.l1`
  - `l1/compiler/tests/fixtures/typing/typing_startup_prefix_ok.l1`
  - `l1/compiler/tests/fixtures/typing/slice_lifetime_cleanup_prefix_err.l1`
  - `l1/compiler/tests/fixtures/typing/slice_lifetime_cleanup_prefix_ok.l1`
  - `l0/tests/fixtures/assignment_ownership/main.l0`, `l1/compiler/tests/fixtures/assignment_ownership/main.l1`
- Repro: Drop a pointer before `if (maybe()?)`, revive it in both returning branches and read it in cleanup. Absence
  bypasses both revivals. A skipped `?` between a drop and a revival must still allow normal cleanup.

## Summary

A conditional exit could suppress normal cleanup. An explicit return replaced by loop control could lose the dropped
state of a binding. Native header checks missed inferred declarations, and simple constant Boolean expressions caused
spurious propagation paths. Checking only explicit returns and assignments missed earlier exits, allowing cleanup to
read a dropped pointer on propagation from a condition or a partially evaluated header. On header failure a missing
nullable local could redirect a cleanup assignment to an outer binding. Header jumps could also register later cleanups,
and conditional body jumps could bypass cleanup checks entirely. Declarations in inline cleanup also needed a separate
scope on every replay. Temporary loop-convergence states could escape into an enclosing cleanup and falsely mark a live
pointer as dropped. Partially registered cleanup also reused types and bindings from the complete chain. A skipped
declaration could make an invalid outer assignment appear valid, including in Stage 1 before these changes. Valid
prefixes could require different scalar, nullable, ARC or descriptor representations. L1 startup analysis also needed
each prefix's metadata to detect pending module reads and preserve callable signatures.

## ADR Impact

- Decision: Preserve lexical binding, definite liveness and cleanup precedence on every reachable exit.
  - Scope: Shared
  - Disposition: Covered by ADR
  - ADR: `docs/decisions/0012-shared-for-header-control-flow-liveness-and-cleanup-semantics.md`
  - Rationale: The existing contract already requires lexical exits, cleanup replacement and reachable path analysis.

## Findings and repairs

- In Stage 1 a `break` in the generated failure branch of `?` marked the normal path unreachable. The skipped-operand
  reproducer ran no cleanup and leaked a pointer and two strings. The backend now restores reachability after emitting
  that branch for both pointer and tagged nullable values.
- All three checkers save the transfer kind and binding state on each exit through a `with`. A loop inside the body
  still collects its own jumps. A jump to an enclosing loop first runs the intervening cleanups, from the inside out.
  Cleanup can replace the pending transfer. A `for` update sees the resulting state without body-local shadows. L1 also
  discards those shadows when a constant-true loop exits through a `break`. Unreachable bodies and updates contribute no
  exits.
- Both native checkers use the resolved type of each header binding. All three checkers keep skipped header bindings
  distinct from enclosing locals during block cleanup. Nullable locals start at null. A read, assignment or drop of a
  non-nullable binding that a header exit can skip reports `TYP-0156`. This includes syntactically present `?` branches
  under the existing header declaration guard. Earlier locals retain their actual drop state.
- A known Boolean identity cast, equality or inequality can exclude a skipped operand from liveness replay. The checkers
  still capture propagation in evaluated operands and behind dynamic conditions.
- All three checkers capture liveness at reachable `?` operators in each statement's own expressions, including
  initializers, standalone expressions, conditions, scrutinees, updates and nested cleanups. Loop conditions see the
  state after initialization and the fixed point across iterations.
- A header `return`, `break` or `continue` registers its own inline cleanup and cuts off later registrations.
  Propagation from a return operand happens before registration. Block cleanup runs even when the first initializer
  fails.
- All three checkers execute inline cleanup as a sequence in a fresh child scope. This preserves declaration order and
  binding identity during normal cleanup and replay, including partial header registration and replacing exits.
- Loop convergence starts from the incoming state and collects temporary exits separately from surrounding cleanups and
  loop targets. Nested cleanup still participates in local backedges. Only the settled pass exports exits.
- All three checkers type each reachable registration prefix independently and retain its expression types, intrinsic
  targets and name resolution for lowering. Later replays reuse that prefix's metadata while checking liveness against
  the current exit state. Prefix checks suppress duplicate shadow warnings and preserve ordinary type and storage
  diagnostics. Each nested cleanup selects its own metadata and restores the enclosing context afterward.
- Native declaration tracking records the exact declaring statement. Alternative declarations with the same name retain
  separate identities even when a terminal header makes later cleanup unreachable. L1 slice lifetime analysis and
  borrowed-argument lowering use the same selected binding, including module names that a skipped local would shadow.
- Terminal header statements omit later initializers and the unreachable body during lowering. Their own cleanup runs
  after registration. Failure while evaluating a return operand selects the earlier prefix. Wrapper collection includes
  types inferred only on partial cleanup paths.
- L1 resolves named Boolean gates against the active lexical declarations before capturing propagation. A cleanup
  declaration skipped by header failure cannot hide a module constant. Startup analysis retains the typed local/module
  target after lexical scopes have been popped, so a dynamic local shadow cannot suppress a pending initializer read.
- Flow analysis retains Boolean gate proofs with the selected expression metadata. Lowering omits a skipped logical
  operand and still evaluates its left operand, including side effects. This prevents unreachable propagation from
  emitting cleanup with the complete chain's types when no earlier prefix can execute.
- L1 startup analysis traverses every typed inline cleanup prefix in LIFO order with its resolved bindings and types. It
  stops after overriding cleanup and terminal headers, skips dead callees' statements and deduplicates diagnostics
  across prefixes. Direct callees use their own lexical metadata; queued indirect calls retain the prefix signature.
  Boolean short-circuit proofs and raw-array `len` retain their unevaluated operands. Named module callees record their
  resolution before intrinsic and constructor handling, so a later cleanup-local callable cannot hide them.

## Verification

The macOS x86-64 runs used Apple Clang 17 for compiler builds and L1 tests, and TCC for L0 tests.

- In `l0/`, `gmake test-stage1` passed 1,820 tests with two skips. All 60 `test-stage2` cases, the 34
  `test-stage2-trace` cases and the eight examples passed. The traces reported no leaks.
- In both levels, `gmake test-native-fixtures FULL=1` passed. Each L0 compiler checked 90 fixtures and the L1 compiler
  checked 225.
- `typing_with_replay_err` produced exactly six dropped reads, four dropped cleanups and five shadow warnings in all
  three compilers. `typing_with_replay_ok` ran with six expected shadow warnings and no trace leaks. These fixtures
  cover return, propagation, break, continue, partial registration, replacing returns, declaration order, while and for
  convergence, and propagation from loop conditions and updates. Another 172 generated cases per compiler checked
  combinations of inline declarations, overriding cleanup and settled loop states.
- `typing_with_prefix_err` produced exactly 14 errors and five shadow warnings in each compiler. `typing_with_prefix_ok`
  ran with 19 expected warnings in L0 and 21 in L1, with no trace leaks. These fixtures cover header return, break,
  continue, initializer propagation, standalone propagation, assignment operands, return operand failure and completion,
  missing bindings, module names, intrinsic targets, scalar and nullable stores, strings and pointer drops. The L1 slice
  fixtures check nine rejected lifetime transfers, accepted descriptor stores and reads, and terminal headers whose own
  cleanup declares a binding hidden by an unregistered declaration. Skipped operands cover both logical operators,
  identity casts, Boolean comparisons, negation, compound gates with evaluated calls and L1 named constants.
- L1's `typing_with_const_prefix_ok` accepted all 14 cases with exactly 12 shadow warnings and ran 42 entry paths with
  no trace leaks. It covers standalone expressions, initializers, assignment targets and values, call arguments, both
  logical operators, compound gates, qualification, and cleanup/header loop transfers. Before the lexical-binding fix it
  reported 11 false dropped-pointer errors. The negative fixture retains five dropped reads for reachable propagation,
  dynamic bindings and explicit returns. The startup fixture retains `TYP-0055` for a pending read through a typed local
  shadow after its lexical scope has been popped.
- L1's startup-prefix fixtures produced exactly 16 `TYP-0055` errors across three rejected programs. They cover header
  initializers, standalone propagation, both assignment operands, return operands, header return/break/continue,
  repeated prefixes, module stores, direct calls, callbacks, opaque providers and prefix-dependent indirect signatures.
  The accepted fixture checked 24 startup cases with exactly 33 expected warnings, then exercised successful and failed
  headers at runtime with no trace leaks. It covers skipped Boolean operands, cleanup overrides, terminal headers,
  intrinsic and constructor shadows, array lengths, block cleanup, nested contexts and dead callee statements.
- All three compilers diagnosed the 17 marked reads and drops and four uninitialized references in
  `typing_with_jump_err`. The accepted `typing_with_jump_ok` program ran with the expected cleanup order and no trace
  leaks. All 36 review examples and controls passed per compiler. Another 264 cases per compiler varied loop targets,
  cleanup overrides, binding shadows and conditional exits through `if`, `match` and `case`. A further 198 cases per
  compiler checked initialized and skipped locals, direct drops and cleanup-local shadows.
- Each L0 compiler diagnosed all 22 marked reads and drops in `typing_with_propagation`. L1 diagnosed the same cases and
  three array expressions. No other diagnostics appeared. Generated checks also covered 200 reachable and skipped
  propagation cases per compiler and 30 additional L1 array cases.
- In `l1/`, `gmake test-compiler TESTS="locals_test backend_test expr_types_test l1c_arc_trace_regression_test"` and all
  four examples passed. The focused `test-compiler-trace` runs for `backend_test` and `expr_types_test` reported no
  leaks.
- All three compilers ran the skipped-operand reproducer with one cleanup and zero leaked objects or strings. Additional
  checks covered 346 assignment target and value cases and 14 return paths, including shadowed locals, nested cleanup
  returns and mutually exclusive revivals. Traced programs checked successful, failed and skipped propagation in
  conditions, header initializers, standalone header expressions and header returns. All three compilers produced the
  expected cleanup counts without leaks.
- From the repository root, `.venv/bin/python -m pytest -n 0 -q scripts/tests` passed 713 tests with one skip.
