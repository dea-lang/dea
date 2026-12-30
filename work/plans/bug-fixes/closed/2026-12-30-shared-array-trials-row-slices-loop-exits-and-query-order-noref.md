# Bug Fix Plan

## Compose array checking, row slices and loop exits

- Date: 2026-12-30
- Status: Completed
- Title: Bound contextual array checking, preserve row storage and align argument and loop flow across cleanup paths
- Kind: Bug Fix
- Severity: High
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: Review of cleanup branch emission, Boolean proofs and isolated expression trials. Establish the shared loop
  transfer rules in L0 Stage 1 and the array and named argument rules in L1.
- Porting rule: Match the L0 oracle in Stage 2, then apply the same destination rules to L1 with its statement proofs.
  L1 owns constructor parsing, contextual arrays, named calls, slices and startup analysis.
- Target status:
  - L0 Stage 1: Implemented
  - L0 Stage 2: Implemented
  - L1 canonical compiler: Implemented
- Subsystem: Parsing, expression checking, flow, assignment, storage lifetime and C emission
- Modules:
  - `l0/compiler/stage1_py/l0_check_flow.py`, `l0/compiler/stage1_py/l0_check_liveness.py`
  - `l0/compiler/stage2_l0/src/expr_types/flow.l0`, `l0/compiler/stage2_l0/src/expr_types/liveness.l0`
  - `l1/compiler/src/parser/expr.l0`, `l1/compiler/src/expr_types/`, `l1/compiler/src/sem_context.l0`
  - `l1/compiler/src/slice_lifetimes.l0`, `l1/compiler/src/interface_projection.l0`
  - `l1/compiler/src/backend/`, `l1/compiler/src/c_emitter/types.l0`, `l1/compiler/src/c_emitter/wrappers.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/type_checker/test_control_flow.py`
  - `l0/compiler/stage1_py/tests/backend/test_codegen_overflow_and_control_flow.py`,
    `l0/compiler/stage1_py/tests/backend/test_trace_arc.py`
  - `l0/compiler/stage2_l0/tests/expr_types_test.l0`, `l0/compiler/stage2_l0/tests/backend_test.l0`
  - `l1/compiler/tests/parser_test.l0`, `l1/compiler/tests/expr_types_test.l0`, `l1/compiler/tests/array_test.l0`
  - `l1/compiler/tests/backend_test.l0`, `l1/compiler/tests/c_emitter_test.l0`,
    `l1/compiler/tests/slice_lifetimes_test.l0`, `l1/compiler/tests/slice_trace_test.l0`
  - `l1/compiler/tests/runtime_pointer_validation_test.py`, `l1/compiler/tests/fixtures/driver/slice_trace_main.l1`
  - `l1/compiler/tests/fixtures/evaluation_order/main.l1`, `l1/compiler/tests/fixtures/typing/`,
    `l1/compiler/tests/l1c_toplet_test.py`, `l1/compiler/tests/l1c_build_run_multi_cu_test.py`
  - `scripts/dea_tooling/cleanup_cases.py`, `scripts/dea_tooling/native_fixtures.py`,
    `scripts/tests/test_native_fixtures.py`
- Related:
  - [work/plans/bug-fixes/closed/2026-12-30-shared-cleanup-branch-emission-boolean-proofs-and-speculative-typing-noref.md][previous]
  - [work/plans/bug-fixes/closed/2026-12-30-shared-cleanup-backedges-type-queries-and-emission-noref.md][backedges]
  - [docs/decisions/0036-shared-flow-facts-and-cleanup-composition.md][flow]
  - [docs/decisions/0031-expression-evaluation-order.md][order]
  - [docs/decisions/0035-writable-storage.md][storage]
  - [l1/docs/decisions/0072-indexed-access-failure-order.md][index]
- Repro: Run the five witnesses below with fresh compilers. Compare checking, generated C and execution separately.

## Summary

A small, valid L1 expression could require exponentially many checks. A checked program that borrowed a matrix could
fail host compilation. Both blocked routine use of supported arrays. The review measured a slowdown from trial isolation
on an already expensive path. The row representation, loop join, argument parsing and diagnostic order defects also
reproduced before that change.

Keep four decisions independent. Syntax determines the expression. Resolution determines its type, use and destination
slot. Control flow determines when its effects reach each successor. Lowering determines how to access the selected
storage. Each pass should consume the settled decision it needs and own its own state.

## ADR Impact

- Decision: Bound nested shape selection by sharing pure expression facts across tentative interpretations.
  - Scope: Shared
  - Disposition: Amend ADR
  - ADR: `docs/decisions/0036-shared-flow-facts-and-cleanup-composition.md`
  - Rationale: Specify which computations can be shared while only the selected check publishes effects.
- Decision: Represent slice data using the actual element storage type, including a raw array row.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0015-slice-types-and-intrinsics.md`
  - Rationale: The descriptor contract needs to distinguish an addressable row from a first-class array value.
- Decision: Separate loop head convergence from the liveness meet at the loop exit.
  - Scope: Shared
  - Disposition: Amend ADR
  - ADR: `docs/decisions/0012-shared-for-header-control-flow-liveness-and-cleanup-semantics.md`
  - Rationale: Define when a backedge can reach a condition-false exit and preserve conservative return checking.
- Decision: Recognize fixed-array constructors as expressions in argument position.
  - Scope: L1
  - Disposition: Covered by ADR
  - ADR: `l1/docs/decisions/0011-fixed-size-array-policy.md`
  - Rationale: This restores the existing constructor grammar in a context that already accepts expressions.
- Decision: Use written argument order for semantic checks and replay, with a separate mapping to declaration slots.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0024-named-call-syntax-completeness-and-evaluation-order.md`
  - Rationale: Extend the written-order guarantee to deferred uses and their diagnostics during cleanup.

## Five original witnesses

For the pre-fix behavior, use each body in `func main() -> int` in a matching module. For A, B and D substitute the
expression for `E` and the expected result for `want` in this common driver. Also check each expression outside the
loop.

```dea
let n = 0;
for (let i = 0; i < 1; n = E) {
    i = 1;
    with (let g = 0 => continue) {}
}
return n - want;
```

- **A. Nested trials, L1.** Start with `e = 1`. Repeatedly replace it with `int[1][1]([[e]])[0][0]` by textual
  substitution. Use `sizeof((e))` and expect `sizeof(int)`. The parentheses isolate D. Both the successful outer trial
  and the selected check descend into the same child. At depths 8, 10 and 12 the review measured median check times of
  0.159, 0.514 and 2.035 seconds, up from 0.122, 0.369 and 1.380 on the same host. Use counts for acceptance.
- **B. Row slices, L1.** Prepend `let rows = int[2][1]([1]);` and use `len(slice(rows))`. Expect 2. Repeat with `[[1]]`.
  Checking succeeds but the host rejects initialization of a pointer to a wrapper struct from raw `dea_int[2][1]`
  storage (`L1C-0010`).
- **C. A dropped backedge, all targets.** The following body reports `TYP-0062` at the final drop. Cleanup replaces the
  first break with a continue. The second iteration replaces the whole slot before the only surviving break. Expect
  successful checking, two iterations and a balanced run. The initial nullable slot is live.

```dea
let p: int*? = null;
let i = 0;
while (true) {
    i = i + 1;
    (p) = new int(7);
    if (i < 2) {
        drop p;
        with (let g = 0 => continue) { break; }
    }
    break;
}
drop p;
return 0;
```

- **D. Constructor arguments, L1.** Use `len(int[2]([1, 2]))`, `sizeof(int[2]([1, 2]))` and
  `len(slice(int[2]([1, 2])))`. Expect 2, `sizeof(int[2])` and 2. All report `PAR-0210`. Wrapping the constructor in
  parentheses succeeds.
- **E. Ordered uses, L1.** Declare `struct Pair { x: int; y: int; }` at module scope. Move the final return into the
  empty body for the second run. Normal checking reports `a, b` and exit replay reports `b, a`. Expect exactly two
  `TYP-0150` errors at the respective uses in written order `b, a` on both paths.

```dea
let a = new int(0);
let b = new int(0);
drop a;
drop b;
let n = 0;
with (let g = 0) {} cleanup {
    n = len(slice(Pair[1]([Pair(y: *b, x: *a)])));
}
return 0;
```

## Implementation and incremental gates

Reproduced A through E with fresh launchers. The fixes preserve the existing
[docs/specs/compiler/diagnostic-code-catalog.md][catalog], syntax, assignment order and return policy. The focused
checks below precede the broader integration gates.

### 1. Constructor arguments (D)

The call parser consults the primary expression constructor lookahead before choosing a type argument. A constructor
continues through normal expression parsing, including indexing and infix operators. Parser and typing tests cover
grouped and direct arguments, spans, nested and qualified types, labels, spread, a following argument, genuine type
arguments, indexing and malformed delimiters. All three D expressions run without extra parentheses.

### 2. Written order and destination slots (E)

Resolution retains the source vector and records a two-way mapping in the active analysis context. Positional arguments
use identity. Checking and lowering visit source arguments in order and select expected types by slot. Functions,
structs, enum variants and their supported allocation forms use the same operations. Static initialization and interface
projection retain a declaration-order projection for committed constructors. A trial owns its private mapping and cannot
publish it to the AST.

The diagnostic test checks two `TYP-0150` errors, first at `b` and then at `a`, including exact spans, on normal,
return, break and continue entry. A nested type query adds no reads. The earlier normal path reported `a` first.
Startup, backend, multi-unit and ARC checks cover label errors, field values, left-to-right effects and a reversed
heterogeneous call whose failed second argument must release a string and skip the last argument.

### 3. Bounded shape selection (A)

Each analysis owns a table shared with its private trials. A natural element type or an invalid result is keyed by
module-local expression identity and resolution context, including the cleanup owner and completed prefix. A separate
outer compatibility decision includes the resolved target. A nested trial can consume a successful decision directly. A
rejected outer shape can reuse child types while checking against a row. The outer shape wins ties. Scalar elements need
no trial. The selected check walks the syntax in the enclosing context, validates padding and commits resolutions,
conversions, diagnostics and uses. Replay checks liveness afresh. Type-only queries suppress reads and propagation.

The backend test counts work across accepted and rejected probes. For each depth D in 4, 8, 12 and 24, outer, row,
alternating, allocation and invalid-leaf inputs required D outer probes (one trial each), D private natural syntheses
and at most 4D literal and 4D element visits. Rechecking valid cases added no probes or private syntheses. The invalid
leaf produced one diagnostic. Checker, array and backend tests and traces cover recovery and isolation. On this host,
single check times for A at depths 8, 10 and 12 went from 0.162, 0.530 and 2.115 seconds to 0.056, 0.045 and 0.049
seconds. The acceptance criterion is the work bound.

### 4. Borrowed row storage (B)

A slice of arrays points to a typedef of the raw row. The descriptor layout and LBI name are unchanged. Indexing, range
pointers, alignment and access size use the same storage type. A borrowed projection preserves the original location. A
value load produces a wrapper. Local literals and ordinary variadic packs protect acquired row values until the
aggregate succeeds. A static matrix initializer emits nested braces inside a single wrapper.

The original matrix and a larger probe pass checking, C generation, strict host compilation and execution. Runtime and
multi-unit controls cover unequal dimensions, subranges, empty ranges, deeper nesting, nominal and string rows,
temporary backing, aliasing stores, identity casts, ordinary packs and spread. A failed `?` skips the store. Rebinding a
descriptor during the RHS preserves the selected row. Dropping its backing reports `assignment backing changed` before
the write.

### 5. Loop destinations (C)

Each compiler uses one exit rule for both loop forms. Entry and surviving backedges meet at the head. Only a surviving
break or a feasible condition-false edge reaches the exit. In particular a continue redirected by cleanup and a
completed update never contribute directly to the exit. An omitted condition is true, including for L1 slice lifetimes.
L0 recognizes literal true through parentheses. L1 uses the existing statement proof independently of logical operand
proofs.

For an unconditional loop with surviving breaks, L0 retains its entry floor and L1 meets the breaks alone. With no
feasible exit the settled head remains available for conservative checking. Definite returns and type checking of
unreachable updates are unchanged. Successful whole-slot replacement revives a binding. Propagation leaves it dropped.

Stage 1 reproduced three false rejections with seven passing controls. Its focused flow, backend and trace gate then
passed 166 tests. Stage 2 passed its four focused suites and the shared native matrix before the L1 port. L1 typing,
backend, startup and slice checks pair re-entry and skipped updates with reachable reads and escapes. The omitted
condition test stores a view into caller-owned storage only after the surviving break selects stable backing.

## Generated combinations

The independent event tables extend the existing `cleanup_matrix` for each compiler. Every target adds 32 loop exits
(loop form, cleanup form, pending jump, replacement jump and condition), two live and early-read controls and 32 Boolean
routes (four prefixes, two operators, both cleanup forms and both jumps). The cases check the observed update count,
cleanup order, short-circuit effects, propagation and marked diagnostic sites.

L1 adds 72 query cases (two shapes, construction or allocation, three query modes, three cleanup destinations and live
or dropped leaf), 80 interactions (four branch kinds, five body actions and four cleanup actions) and four named row
controls. These cover failed and present assignments, impossible integer arms, owned scrutinees, type-only queries,
evaluated slice lengths, reversed fields and a cleanup that can cancel a break.

| Target     | Total | Runnable | Isolated |
| ---------- | ----: | -------: | -------: |
| L0 Stage 1 |   173 |      140 |       33 |
| L0 Stage 2 |   173 |      140 |       33 |
| L1         |   500 |      352 |      148 |

Isolated controls include marked errors and check-only programs. Runnable batches have private directories and at most
100 cases each. Exit codes are local to the batch. The 55 focused runner tests include concurrent selection, product
counts, failure attribution past 255 cases and source output. The native runner requires zero trace errors and no leaked
objects or strings. Warning, depth and strict return checks run in every applicable batch.

## Verification and completion

The host was macOS x86-64 with GNU Make 4.4.1 (`/opt/local/bin/gmake`). L0 used `L0_CC=/usr/local/bin/tcc` (0.9.28rc).
L1 used `L1_CC=/usr/bin/clang` and `L1_RUNTIME_CC=/usr/bin/clang` (Apple Clang 17.0.0). Run `gmake install-dev-stage2`
in `l0/`, export the absolute `l0/build/dea/bin/l0c-stage2` path as `L1_BOOTSTRAP_L0C` and run `gmake build` in `l1/`.
The incremental gates used the corresponding compiler build helpers and test runners directly where the runtime was
unchanged. The following commands reproduce the selections with GNU Make.

From `l0/` run the Stage 1 checks before the Stage 2 port and the shared native controls after both pass.

```sh
../.venv/bin/python -m pytest -q \
    compiler/stage1_py/tests/type_checker/test_control_flow.py \
    compiler/stage1_py/tests/backend/test_codegen_overflow_and_control_flow.py \
    compiler/stage1_py/tests/backend/test_trace_arc.py
make test-stage2 TESTS="expr_types_test backend_test c_emitter_test l0c_stage2_arc_trace_regression_test"
make test-native-fixtures FIXTURE=cleanup_matrix
```

From `l1/` select the relevant subsets at each gate. Run the complete list for integration, including the explicit ARC
regression and full native inventory.

```sh
make test-compiler TESTS="parser_test expr_types_test array_test backend_test c_emitter_test slice_lifetimes_test"
make test-compiler TESTS="l1c_toplet_test l1c_build_run_multi_cu_test l1c_arc_trace_regression_test runtime_pointer_validation_test"
make test-compiler-trace TESTS="parser_test expr_types_test array_test backend_test c_emitter_test slice_lifetimes_test slice_trace_test"
make test-native-fixtures FIXTURE=cleanup_matrix
make test-native-fixtures FULL=1
```

The focused runner tests passed with `.venv/bin/python -m pytest -q scripts/tests/test_native_fixtures.py` before the
expanded matrix. The final integration gates also passed.

- At the repository root, `.venv/bin/python -m pytest -q scripts/tests` reported 721 passes and one skip.
- In L0, `gmake test-extended` reported 1,863 Stage 1 passes, two skips, 60 Stage 2 passes and 34 clean traces. Both
  stages passed the full 94-fixture inventory.
- In L1, `gmake test-extended NATIVE_FIXTURE_ARGS=--full` passed 105 normal compiler tests and the full 235-fixture
  inventory, with 90 compiled and 145 expected rejections. Productization tests had 289 passes and 14 skips.
- All seven focused L1 compiler trace selections passed with zero leaked objects or strings. After the static
  initializer change, the backend and slice traces and the dedicated ARC regression suite passed again. The other five
  trace selections did not depend on the changed backend module.
- Apple Clang and GCC 15.3.0 (`/opt/local/bin/gcc-mp-15`) accepted generated C for the matrix, larger row probe,
  rebinding and invalidation cases with `-std=c99 -O2 -Werror=incompatible-pointer-types -c`. Both compilers rejected
  the control assigning a raw matrix to a wrapper pointer. Native execution used Clang.

Linux and Windows were not exercised. No diagnostic codes changed. The ownership references, L1 grammar, design notes
and linked decisions record the contracts.

## Non-goals

No new syntax, implicit conversions, general constant folding, broader return proofs, new runtime ownership model or
cross-level compiler dependency. L2 catch-up, release work and remote operations are outside this plan.

[backedges]: 2026-12-30-shared-cleanup-backedges-type-queries-and-emission-noref.md
[catalog]: ../../../../docs/specs/compiler/diagnostic-code-catalog.md
[flow]: ../../../../docs/decisions/0036-shared-flow-facts-and-cleanup-composition.md
[index]: ../../../../l1/docs/decisions/0072-indexed-access-failure-order.md
[order]: ../../../../docs/decisions/0031-expression-evaluation-order.md
[previous]: 2026-12-30-shared-cleanup-branch-emission-boolean-proofs-and-speculative-typing-noref.md
[storage]: ../../../../docs/decisions/0035-writable-storage.md
