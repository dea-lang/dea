# Bug Fix Plan

## Compose array checking, row slices and loop exits

- Date: 2026-12-30
- Status: Draft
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
  - L0 Stage 1: Pending
  - L0 Stage 2: Pending
  - L1 canonical compiler: Pending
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
  - `l1/compiler/tests/fixtures/typing/`, `l1/compiler/tests/fixtures/native.toml`,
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

A small, valid L1 expression can require exponentially many checks. A checked program that borrows a matrix can fail
host compilation. Both prevent routine use of supported arrays and warrant high severity. The review measured a slowdown
from trial isolation on an already expensive path. The row representation, loop join, argument parsing and diagnostic
order defects also reproduced before that change.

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

## Five witnesses

Use each body in `func main() -> int` in a matching module. For A, B and D substitute the expression for `E` and the
expected result for `want` in this common driver. Also check each expression outside the loop.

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

Start with fresh launchers and reproduce A through E before changing production code. Keep the existing
`binding_array_trial`, `typing_array_query_err`, Boolean work, cleanup depth, strict return and assignment controls
green. Introduce each focused failure with its repair. Advance only when its positive and negative controls pass and
affected earlier gates still pass. Use the commands below for each named suite.

### 1. Parse the complete argument (D)

In `ps_parse_call_argument`, recognize the existing array constructor prefix before committing to a type-only argument.
Share the primary expression lookahead, restore the cursor on a miss and let ordinary expression parsing consume all
postfix and infix operations. Avoid intrinsic-name tests.

**Gate.** Run `parser_test` and `expr_types_test`. Compare D with its parenthesized variants in the AST and at runtime.
Include a regular call, named arguments, nested dimensions, a qualified element type, an indexed result and a following
argument. Keep genuine `sizeof(int[2])`, pointer type arguments, ordinary indexing, spread syntax and malformed suffix
or delimiter recovery stable. Assert node kinds, spans and error sites.

### 2. Separate argument traversal from placement (E)

Resolve labels and completeness once. Keep the source vector immutable. Associate each source position with its
destination slot and expected type. Positional calls use the identity mapping. Use the same mapping for functions,
structs, enum variants and supported `new` forms. Keep callee evaluation first. Check each expression and conversion,
collect its deferred uses and stabilize its value in written order. Only assembly, static initialization and interface
projection need the destination order.

Replace traversal of reordered vectors from `etc_resolve_named_args`. Check agreement with liveness replay, startup,
slice analysis and lowering. A trial cannot write `field_args` into the shared AST. Keep context-dependent mappings with
their resolution facts. Report errors where the uses occur, without sorting diagnostics.

**Gate.** Run `expr_types_test`, `backend_test` and the startup and multi-unit checks. Assert E's ordered codes,
bindings and spans before formatting, including normal, return, break and continue entries. Compare an evaluated sibling
with nested type-only queries. Use heterogeneous reversed fields to catch wrong expected types, effect counters to
verify placement and an early failed `?` to skip later effects and release earlier owners. Retain unknown, duplicate,
missing and forbidden label errors.

### 3. Bound shape selection without leaking trial state (A)

Separate synthesis of a typed child from checking its compatibility with a contextual literal. Walk the literal
structure against the outer target first, then the row target only on rejection. Prefer the outer shape on a tie. A
scalar element has no row alternative. Validate omitted defaults recursively only after selection. Preserve the chosen
type for recovery and distinguish an invalid child from a shape mismatch.

- Use a per-analysis table of immutable results for natural subexpressions, shared by nested trials. Key by module and
  arena, node, binding environment including cleanup owner and completed prefix, and operation. Include the expected
  type wherever it affects the answer. Cache failure and unknown distinctly from missing. Exclude transient trial
  identity and incoming liveness. Keep Boolean proof kinds distinct.
- Reference ordered child results and deferred checks by identity. Avoid copying enclosing tables or flattening every
  descendant's effects at each level. A compatibility probe reads facts and records a private decision. Reusing just the
  chosen shape while recursively checking the children twice would preserve the bad recurrence.
- Commit the selected interpretation once. Only it can publish resolutions, types, intrinsic targets, label maps,
  storage exposure, proofs, diagnostics and pending uses. Release private data on every outcome. Type-only `sizeof` and
  fixed-array `len` retain type errors and suppress reads, propagation and runtime work. Slice `len` evaluates its
  operand. Reapply value uses to each incoming liveness state on replay. Never memoize a successful read, a completed
  store or a runtime effect.

**Gate.** In `expr_types_test` or `backend_test` count actual synthesis, compatibility visits and child traversals
across the entire analysis, including rejected trials. Require at most one computation per distinct semantic key and
work bounded by those keys and edges plus type construction. For A with fixed shapes at depths 4, 8, 12 and 24, assert a
linear bound derived from the generated node counts. Count trial creation and repeated probes too. Run the deeper cases
after the shallow bound passes. Repeat for row fallback, alternating shapes, `new`, an invalid leaf and a value context.
Check one committed use per written occurrence, selected padding errors (`TYP-0819`), overlong lists, contextual type
errors, shadowed partial headers, address exposure and stable mapping after rejection. Run `array_test`, the checker and
backend tests and their traces. Timing is supplementary.

### 4. Use one storage type for a borrowed element (B)

Derive the C storage type from the element and its representation. A fixed array value has a wrapper. An embedded row is
a raw C array. Use a generated row typedef for this storage, e.g. `typedef dea_int Row[1];` with `Row *data;` for B.
Order definitions after the required element definitions. Share that type across descriptor fields,
`be_slice_array_data`, explicit ranges, implicit conversion, argument packs, temporary pointers, checked indexing,
stride, alignment and access size. Preserve descriptor field order, length, LBI names and the layout of existing scalar
views. Verify the corrected C declarations across headers and translation units.

Derive the result of a projection from its backing. A row selected through either a slice or a matrix stays raw through
indexing, borrowing and stores. Wrap only when loading a value. Never cast raw storage to a wrapper pointer or copy a
live location to obtain a view. Only rvalues need scoped temporary owners. Preserve origin through fields, parentheses,
identity casts and nested ranges. Slice analysis checks escape, while lowering captures data, length and selectors once,
checks the original integer widths and revalidates the selected storage after possible invalidation. Secure incoming ARC
values before releasing current occupants. Propagation skips the remaining assignment and cleans acquired owners.

**Gate.** Run B through `--check`, `--gen`, strict C99 compilation and `--run`. Include non-unit and unequal dimensions,
another nesting level, a nominal element, a temporary, implicit conversion, spread and ordinary packs where supported.
Read and write whole rows and elements in both directions through the original and a subview. Check nonzero offsets, an
empty range, descriptor rebinding during the RHS, aliasing string rows, failed `?`, invalidation before a store and
retained `TYP-0360` and `TYP-0818` negatives. Run emitter, backend, array, slice lifetime, multi-unit and trace checks.
Require compatible data pointers on both hosts without a cast between a raw row and a wrapper.

### 5. Meet liveness at its actual destination (C)

Implement one loop transfer rule per compiler for both `while` and `for`. In order, gate Stage 1, Stage 2 and then L1.
Separate the state propagated along an edge from the choice of its destination.

1. Entry follows successful initialization. Iterate the head to the meet of entry and surviving backedges. Recheck
   condition reads and transfers at the settled head. Speculative iterations cannot publish diagnostics, dead statements
   or transfers to an enclosing scope.
2. Run registered cleanups in reverse order. Only fallthrough resumes a pending exit. A replacement has its own lexical
   target. Project state to the destination scope. Only body fallthrough and surviving continues reach update. Only
   successful update fallthrough reaches the next head. Header jumps target enclosing loops.
3. Exit liveness meets surviving breaks targeting this loop and the settled condition-false state when feasible. Never
   add a raw continue or update state directly to this meet. Treat an omitted condition as having no false edge. For
   explicit conditions use literal true through parentheses in L0 and the existing statement proof in L1. Unknown allows
   a false edge. An operand proof such as the result of `effect() && false` cannot silently strengthen statement flow.
4. Keep conservative policy explicit. Retain L0's entry floor for zero iterations separately from the backedges and L1's
   existing exception for a proved true condition with a surviving break. With no feasible exit preserve the existing
   conservative continuation policy separately from the edge set. Never infer definite return from iteration or meet an
   empty vector. Keep definite returns in initialization and type checks in unreachable updates. A whole-slot assignment
   revives only on successful replacement.

Compare the settled destinations with L1 `sl_loop`, startup reads and backend labels. Share the reachability decision
where needed. Each consumer still owns its state, including slice regions, cleanup registrations and ARC.

**Gate.** Run C and a `for (; true; i = i + 1)` variant with the body increment removed and guard `i < 1`. Check two
passes, one update in the latter and one release per allocation. Reject a dropped surviving break, a possible
condition-false exit after drop, a read before revival on re-entry and a dropped read in the condition or reachable
update. Test a failed RHS before revival, zero trips, omitted conditions, nested header jumps, a cleanup replacing
continue with break, and a loop with no surviving break. Pin existing `TYP-0010` expectations. In L1 pair reachable and
skipped startup reads and slice escapes. Run the respective flow, backend and trace checks.

## Generated combinations

Extend the existing `cleanup_matrix` with deterministic products and named controls. Derive expected results from small
tables of observable events independent of compiler helpers. Assert the generated names, product sizes and coverage in
runner tests. Keep each level's source generation and execution independent.

- **Shared flow.** Cross two loop forms, two cleanup forms, pending break or continue, replacement break or continue and
  literal true or dynamic condition (32 cases per target). Drop before the first transfer, revive at the next body entry
  and break on the second pass. The final drop succeeds only when the condition is literal true and cleanup continues.
  Check update counts and include matching controls with a live break and with a dropped read before revival.
- **Shared Boolean effects.** Cross four left operands (`tag() && false`, `tag() || true`, `!(false == true)`,
  `!(false != true)`), both logical operators, both cleanup forms and both jumps (32 per target). Assign the result with
  `fail()?` on the right before the jump. Record the left effect, optional propagation, outer cleanup and update count.
  A failed operand replaces the pending transfer.
- **L1 arrays and queries.** Cross outer literal or row fill, constructor or allocation, type-only `sizeof`, fixed-array
  `len` or evaluated `len(slice(...))`, and normal cleanup, surviving continue to update or break skipping update (36
  routes). Include live effectful children and a dropped-use twin. Only a reached evaluated operand reads the dropped
  binding. Compare direct and grouped constructor spellings. In runnable allocation cases use an effectful helper that
  owns and drops the array pointer and returns the copied value. Keep bare `*new` witnesses in type-only or isolated
  checker tests.
- **L1 interactions.** Cross `if`, `case`, `match` and a short-circuit gate with return, break, continue, string
  assignment or propagating assignment in the body and break, continue, return or fallthrough store in cleanup (80
  routes). Exercise presence and absence, impossible byte and int arms, owned scrutinees and effectful updates. Add a
  combined witness using reversed named fields inside a nested constructor, a sliced row and a cleanup overriding break
  to reach the update. Swap to fixed-array `len` and to a surviving break independently. Check field values, order,
  update count and ARC balance. For example, a reached slice query records `y, x` once and updates the result to the
  outer length. A fixed-array query still updates the result with no field effects. A surviving break leaves the result
  untouched.

Cap runnable batches at 100 cases with separate work directories and one-based exit codes local to each batch. Keep
isolated check-only and marked single-error cases. Test boundaries and failure attribution beyond 255 total cases,
concurrent runs, individual `FIXTURE=cleanup_matrix/<name>` selection and source output on failure. Assert ordered
multiple diagnostics in checker tests. Keep the existing depth, warning and strict return assertions independent of
batch membership. Run positive controls with memory and ARC tracing and require zero trace errors and zero leaked
objects and strings.

## Verification commands and completion

Use GNU Make (`gmake` on macOS) and record actual toolchain paths and versions. Set `L0_CC`, `L1_CC` and `L1_RUNTIME_CC`
explicitly. Run `make install-dev-stage2` in `l0/`, export the absolute `l0/build/dea/bin/l0c-stage2` as
`L1_BOOTSTRAP_L0C` and run `make build` in `l1/`. Rebuild affected launchers after changes. Compile generated C in
separate directories with Clang and GCC using `-std=c99` and `-Werror=incompatible-pointer-types`. Confirm that a
mismatched pointer control fails.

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
make test-compiler TESTS="l1c_toplet_test l1c_build_run_multi_cu_test l1c_arc_trace_regression_test"
make test-compiler-trace TESTS="parser_test expr_types_test array_test backend_test c_emitter_test slice_lifetimes_test slice_trace_test"
make test-native-fixtures FIXTURE=cleanup_matrix
make test-native-fixtures FULL=1
```

Run `.venv/bin/python -m pytest -q scripts/tests/test_native_fixtures.py` from the root before exercising the expanded
matrix. On the final inputs run `.venv/bin/python -m pytest -q scripts/tests` from the root and `make test-extended`
separately in `l0/` and `l1/`. Record work counts, diagnostic sequences, generated totals, host results, trace health
and any unverified platforms. Reuse unchanged passing checks.

Keep [docs/specs/compiler/diagnostic-code-catalog.md][catalog] unchanged. No new or reassigned codes are planned. Update
the level ownership references and L1 grammar, array, named-call and slice documentation with the implemented contracts.
Close only after all targets pass or have an explicit deferral. Amend the decisions above, link the closed plan from
each affected ADR and run the active and staged ADR checks and repository hooks.

## Non-goals

No new syntax, implicit conversions, general constant folding, broader return proofs, new runtime ownership model or
cross-level compiler dependency. L2 catch-up, release work and remote operations are outside this plan.

[backedges]: closed/2026-12-30-shared-cleanup-backedges-type-queries-and-emission-noref.md
[catalog]: ../../../docs/specs/compiler/diagnostic-code-catalog.md
[flow]: ../../../docs/decisions/0036-shared-flow-facts-and-cleanup-composition.md
[index]: ../../../l1/docs/decisions/0072-indexed-access-failure-order.md
[order]: ../../../docs/decisions/0031-expression-evaluation-order.md
[previous]: closed/2026-12-30-shared-cleanup-branch-emission-boolean-proofs-and-speculative-typing-noref.md
[storage]: ../../../docs/decisions/0035-writable-storage.md
