# Bug Fix Plan

## Validate assignment targets and preserve borrowed ARC values

- Date: 2026-12-27
- Last edited: 2026-12-28
- Status: In progress
- Title: Resolve writable storage, drop liveness and ARC ownership for assignments in L0 and L1
- Kind: Bug Fix
- Severity: High
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: Establish common diagnostics and observable ownership behavior with L0 Python Stage 1 fixtures.
- Porting rule: Match those results in L0 Stage 2. Extend the same rules in L1 for fixed arrays, slices, pointer
  indexing, function values and module constants. Keep each level's fixtures independent.
- Target status:
  - L0 Stage 1: In Progress
  - L0 Stage 2: In Progress
  - L1 canonical compiler: In Progress
- Subsystem: Assignment checking, binding resolution, definite liveness, ARC lowering and scope cleanup
- Modules:
  - `l0/compiler/stage1_py/l0_check_flow.py`, `l0/compiler/stage1_py/l0_check_expr.py`,
    `l0/compiler/stage1_py/l0_backend_module.py`, `l0/compiler/stage1_py/l0_backend_lowering.py`,
    `l0/compiler/stage1_py/l0_backend_ordering.py`
  - `l0/compiler/stage2_l0/src/expr_types/flow.l0`, `l0/compiler/stage2_l0/src/expr_types/liveness.l0`,
    `l0/compiler/stage2_l0/src/backend/output.l0`, `l0/compiler/stage2_l0/src/backend/lowering.l0`,
    `l0/compiler/stage2_l0/src/backend/ordering.l0`
  - `l1/compiler/src/expr_types/stmt.l0`, `l1/compiler/src/expr_types/liveness.l0`,
    `l1/compiler/src/expr_types/convert.l0`, `l1/compiler/src/slice_lifetimes.l0`, `l1/compiler/src/backend/stmt.l0`,
    `l1/compiler/src/backend/coerce.l0`, `l1/compiler/src/backend/expr.l0`, `l1/compiler/src/backend/lower.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/type_checker/test_control_flow.py`,
    `l0/compiler/stage1_py/tests/backend/test_codegen_lvalue_caching.py`,
    `l0/compiler/stage1_py/tests/backend/test_trace_arc.py`
  - `l0/compiler/stage2_l0/tests/expr_types_test.l0`, `l0/compiler/stage2_l0/tests/backend_test.l0`,
    `l0/compiler/stage2_l0/tests/l0c_stage2_arc_trace_regression_test.py`
  - `l1/compiler/tests/expr_types_test.l0`, `l1/compiler/tests/slice_lifetimes_test.l0`,
    `l1/compiler/tests/backend_test.l0`, `l1/compiler/tests/l1c_arc_trace_regression_test.py`,
    `l1/compiler/tests/l1c_build_run_multi_cu_test.py`
- Related:
  - *Assignment target evaluation and storage lifetime in L0 and L1*
    ([work/plans/bug-fixes/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md][companion])
  - [work/plans/bug-fixes/closed/2026-04-21-shared-arc-borrowed-param-reassignment-noref.md][params]
  - [work/plans/bug-fixes/closed/2026-04-30-shared-arc-owned-local-reassignment-semantics-noref.md][slots]
  - [work/plans/features/2026-12-17-shared-language-safety-model-noref.md][safety]
- Repro: Pass a struct with a dynamically allocated string by value. Replace only its string field, return, then read
  and clean up the caller's original value. Compare with assignment to the whole parameter.

## Summary

The joint investigation confirmed premature ARC release, missing ownership of replacements, incorrect local revival and
missing writable-target validation in both L0 stages and L1. L1 additionally loses array backing origins and accepts
mutable views of constant storage. Severity is High because ordinary, well-typed aggregate updates can break ownership
without explicit memory management. Baselines are collected on all three targets. Implementation remains pending.

## Boundary with the evaluation plan

This plan owns writable locations, binding identity and liveness, slice origins, protection of call arguments and
ownership of parameters and pattern bindings. It supplies the resolved storage path and ownership facts to lowering. The
companion plan owns when those paths are evaluated, how the selected storage stays valid and how the assignment
stabilizes its incoming value, releases the current occupant and completes or skips the store.

The companion's accepted contract applies here. Select the destination once from left to right and validate it before
the RHS. Revalidate at access after possible invalidation. In checked modes, preserve the identity of each known backing
allocation across intervening effects. Secure the incoming value before releasing the selected slot's **current**
occupant. If either operand propagates absence, the outer write and any resulting revival do not happen. Keep binding
and call rules in this plan and slot replacement in the companion when amending the ARC decisions.

The semantic handoff must distinguish the following cases. Agree on the representation before backend integration.

| Source shape                                            | Facts supplied by analysis                              | Consequence for lowering and flow                                                                                                               |
| ------------------------------------------------------- | ------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| `p` or `(p)`                                            | Resolved whole binding and incoming liveness            | Select without reading a dropped local. Revive only on a completed store.                                                                       |
| `other::p`                                              | Resolved module declaration and mutability              | A same-named local is unaffected.                                                                                                               |
| `box.inner.text` or an embedded array element           | Writable path and by-value owner                        | Protect any writable parameter copy or payload binder. Replace the selected field in place.                                                     |
| Dereference, pointer field, slice element or raw index  | Separate backing and the access path into it            | Check the base read. Capture runtime identity before a potentially invalidating operand. A pointer or slice parameter does not own its backing. |
| `slice(boxes[next()].items)` or the implicit conversion | Original array location, owner, mutability and lifetime | Evaluate the selector once and preserve that row through later effects. Track exposure of by-value parameters.                                  |

Static origin information and runtime tracking answer different questions. A miss in basic mode cannot establish that a
slice refers to a local array. A valid ARC retain cannot keep a manually managed containing object alive.

## Investigation findings

The 2026-12-28 joint report and reproducer are in
[work/plans/bug-fixes/attachments/2026-12-28-assignment-baselines/README.md][baseline]. The report records per-target
results, C-compiler differences, valid controls and uncovered cases. Native evidence covers Intel macOS with Clang and
GCC. No compiler repair is included.

- Both L0 stages and L1 release the caller's original ARC value for parenthesized and projected parameter writes. Bare
  parameter reassignment and independent read-only parameters pass. Reassigned pattern binders also release the source's
  owner. An unchanged binder or argument can dangle when its source is replaced, even with balanced traces.
- A qualified store can revive a dropped same-named local. An unconditional parenthesized whole-binding revival is
  incorrectly rejected. Bare revival followed by absent `?` passes analysis even when an active cleanup reads the
  dropped value. The flow repair must handle both false acceptance and false rejection.
- Literal and call-result stores reach native C rejection. A returned struct field silently absorbs a write in a
  temporary. L1 adds returned-array and function-declaration destinations, indexed constants and same-named qualified
  constants to the confirmed classification defects.
- L1 explicit and implicit views of constants pass analysis and can end in a native signal. An explicit mutable array
  copy is valid. An effectful projection of a mutable array writes into copied temporary backing. Its lifetime analysis
  also rejects an outer view reassignment that succeeds for the equivalent plain heap projection.

The subsequent assignment experiments are in
[work/plans/bug-fixes/attachments/2026-12-28-assignment-experiments/README.md][experiment]. The isolated lowerings
preserved the selected slot and current-occupant ARC behavior. Both the original and optimized L1 compilers still
printed `1 3 1` instead of `9 3 1` for both effectful array-to-slice probes. The selector ran once, but the write
changed a temporary. Fix origin classification in lifetime analysis and conversion lowering together. The timings
exclude argument protection, parameter promotion and binder ownership.

## Implementation order

1. Resolve storage and declaration identity, classify writable targets and L1 array origins, and propagate liveness
   through success, absence and cleanup edges. Recheck the diagnostic catalog and precedence in section 4.
2. Use those facts for caller protection, writable parameter ownership and pattern binding cleanup. Test the original
   argument and writable copy independently. Measure retains and releases with and without a proven covering owner.
3. Integrate with the companion's selected storage, validation and ARC replacement rules. Use the corrected expectations
   in level-owned tests. Corrupted strings and native signals are symptoms of the original bugs.

## Accepted ownership and view rules

- **Borrowed arguments.** The caller protects each borrowed ARC argument from evaluation through later arguments, the
  call and callee cleanup, including indirect and opaque calls. An entry retain cannot cover earlier argument
  evaluation. Release protection on every exit, including a skipped call.
- **Writable by-value parameters.** Acquire defensive ownership at function entry and clean it up on exit. Include
  writes to embedded storage and exposure of that storage through mutable views. A write through a pointer or a
  caller-backed slice alone does not promote the parameter.
- **Pattern bindings.** Give ARC payload binders independent ownership at arm entry. Balance it on each arm exit,
  including return and propagation, accounting for transfers.
- **Elision.** Reuse an existing owner only with proof that it covers the entire required interval on every path.
  Preserve independent replacement and cleanup rights. Unknown effects require protection.
- **L1 constant arrays.** Reject a mutable slice of constant storage at view creation, including implicit conversion at
  a call. Require an explicit mutable array copy before forming the view.

## ADR Impact

- Decision: Define which expressions designate writable storage and how a projection identifies its owning binding.
  - Scope: Shared
  - Disposition: New ADR
  - ADR: `docs/decisions/`
  - Rationale: Both grammars require an assignable location. The compilers need one rule for embedded values,
    indirection and temporary results that can also describe L1 indexing.
- Decision: Extend defensive ARC parameter ownership to writes inside the parameter's by-value storage.
  - Scope: Shared
  - Disposition: Amend ADR
  - ADR: `docs/decisions/0002-arc-ownership-model.md`
  - Rationale: The existing parameter rule leaves projected writes and exposure through mutable views implicit.
- Decision: Require the caller to protect borrowed ARC arguments through later operands, invocation and callee cleanup.
  - Scope: Shared
  - Disposition: Amend ADR
  - ADR: `docs/decisions/0002-arc-ownership-model.md`
  - Rationale: An alias can replace the last owner before callee entry or during the call.
- Decision: Keep ARC pattern bindings valid independently of subsequent assignments to the matched value.
  - Scope: Shared
  - Disposition: Amend ADR
  - ADR: `docs/decisions/0002-arc-ownership-model.md`
  - Rationale: The lifetime of a payload binding across mutation and arm exits needs an explicit ownership rule.
- Decision: Align L0 parameter and pattern ownership with the shared borrowing rules.
  - Scope: L0
  - Disposition: Amend ADR
  - ADR: `l0/docs/decisions/0008-arc-ownership-model.md`
  - Rationale: L0 describes defensive entry ownership in terms of direct reassignment and needs the projected cases.
- Decision: Revive only the resolved local after successful whole-binding assignment.
  - Scope: Shared
  - Disposition: Covered by ADR
  - ADR: `docs/decisions/0012-shared-for-header-control-flow-liveness-and-cleanup-semantics.md`
  - Rationale: Cleanup reads require liveness on every incoming path. A qualified store or a skipped assignment cannot
    revive a dropped local.
- Decision: Preserve L1 constant immutability through qualification and embedded fixed-array elements.
  - Scope: L1
  - Disposition: Covered by ADR
  - ADR: `l1/docs/decisions/0006-const-declarations.md`
  - Rationale: Elements and embedded fields occupy storage belonging to the declared constant.
- Decision: Reject mutable slices of L1 constant storage at explicit or implicit view creation.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0015-slice-types-and-intrinsics.md`
  - Rationale: A slice descriptor has no read-only qualifier. An explicit mutable array copy gives the view independent
    backing with a visible owner and lifetime.
- Decision: Preserve the backing origin of an L1 array location when forming a slice through an effectful projection.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0015-slice-types-and-intrinsics.md`
  - Rationale: Whether an array owns temporary storage depends on its origin. An index call alone cannot justify copying
    an existing array into a temporary.

## Defects and scope

- **Borrowed parameters.** The prologue scans for bare variable targets by spelling. It misses `(s) = value`,
  `box.inner.text = value` and L1 `items[i] = value` on a by-value array. The assignment emitter still cleans the old
  ARC slot. Shadowing can also trigger unnecessary ownership promotion.
- **Borrowed arguments.** In `replace(p, *p)`, the callee can replace `*p` before reading the second parameter. If the
  slot held the last owner, the borrowed argument can dangle despite never being assigned. L1 has the same risk in
  `replace(view, view[0])`. Ordering arguments only protects some values through argument evaluation.
- **Pattern bindings.** Both L0 stages and L1 declare payload copies as borrowed. Reassigning a binding releases its old
  payload. Replacing the original matched variable can also leave a still-used binding without a live owner.
- **Qualified writes.** After `drop p`, a store to an imported mutable `other::p` can set the local's liveness flag.
  L1's constant check similarly stops at a same-named local before resolving `other::answer`.
- **Writable destinations.** The parsers accept an expression before `=`. The checkers primarily compare types. L1's
  extra constant check descends through fields and parentheses but stops at an index.
- **L1 views.** Checking only a store through a slice loses the source array's mutability. Both slice lowering and
  lifetime analysis currently use side effects as a reason to treat the backing array as a temporary.

Implement the selected evaluation and cleanup contract with the companion. Exclude new syntax, runtime ABI changes and
L2.

## Implementation

### 1. Resolve the destination once

Classify each assignment during semantic analysis. Record the resolved declaration or pattern slot, the destination
type, whether this is a whole-binding store, and which embedded value owns the replaced slot. Use existing binding
identities where available. Carry the result into flow analysis and lowering without repeating expression inference or
re-resolving names in a different scope.

- Parentheses preserve the destination. An embedded field inherits its base's writability. A pointer dereference or
  pointer field selects separate storage, even when a call supplies the pointer. Reject writes to literals, arithmetic,
  casts, direct call results, constructors, bare variants and fields of temporary values.
- In L1, follow every fixed-array dimension back to writable value storage. Reject writes into returned array values. A
  slice element or permitted raw-pointer index selects backing storage. Preserve slice lifetime checks, unsafe
  restrictions, bounds checks and write mode. Distinguish mutable function-valued variables from function declarations.
  Only unqualified references consult local bindings. Check the resolved module symbol for `const` through parentheses,
  fields and fixed-array indexes, including mixed projections.
- For a whole local assignment, allow the target to be named while dropped. Carry the state after successful target
  selection into the RHS. The dropped binding stays dead until the store completes. A projected store must read a live
  base. Keep recovery, loop replay and branch joins consistent. A qualified reference never revives or promotes a
  same-named local.

When `?` can exit target selection or the RHS, send the state at that exit to active `with` cleanups. Skip any unreached
operand and the outer store. Only the successful store revives the binding. Check each cleanup against every reachable
incoming state, in execution order. If a cleanup overrides the exit, carry its resulting state to the new destination.
Preserve the existing registration rules for partially completed headers.

### 2. Classify L1 array backing at view creation

Use the same storage classification for implicit conversions and `slice` (including `dea::slice`). Follow fields,
fixed-array indexes, parentheses and identity casts that preserve backing. Distinguish borrowing through an identity
cast from assigning directly to a cast expression. Preserve the origin through subslices and descriptor copies.

Resolve the original declaration and reject a view into constant storage at the source expression, even when the callee
only reads the slice. Never insert an implicit copy. Allow ordinary reads, by-value arguments and views of an explicit
mutable copy such as `let copy = values;` followed by `let view: int[] = copy;`.

An effectful projection such as `boxes[next()].items` still names the selected array. Give it the same lifetime and
mutability as `boxes[i].items` for the same index. Keep genuine array rvalues subject to temporary lifetime and ARC
cleanup rules. Preserve `TYP-0818` for unprovable escapes and the restrictions on unowned nullable extractions. Supply
the origin to the companion, which implements single evaluation and verifies which array receives the write. Any
optimization that skips a backing check must prove the origin stays valid across intervening effects.

### 3. Protect borrowed arguments and balance binding ownership

Protect the original value on the caller side through later argument evaluation, the call and callee cleanup. Include
the last argument, mutations through other arguments, globals and helpers, and calls whose implementation is
unavailable. Account for any protection acquired before a later argument propagates and skips the call. Compare retain
costs with a provably independent argument.

Distinguish protection of the original argument from ownership of a writable parameter copy. Account for every acquired
owner once, including any ownership transferred with the result.

Use resolved writes to identify ARC parameters that need a defensive retain and owned cleanup on function entry. Include
nested by-value fields and L1 fixed-array elements. A pointer or slice parameter refers to separate storage. Trace a
mutable view of a by-value parameter's own array back to that parameter, including a view passed to an indirect or
interface-only callee. Treat exposure as a possible write unless the compiler can prove otherwise.

Give each bound ARC payload an independent retained copy at arm entry and register it for arm cleanup. Keep the existing
cleanup of owned scrutinee temporaries separate. This covers reassignment of either the binding or the original enum,
including through an alias. Account for ownership moved out by a return and balance cleanup on all other exits.

### 4. Diagnostics and documentation

Provisionally use the unused `TYP-0317` for "assignment target is not a writable location" at the target span. This is
one addition to the existing assignment family. Recheck the live
[docs/specs/compiler/diagnostic-code-catalog.md][catalog] and reservations at implementation time. Choose another nearby
unused code if occupied. Keep `TYP-0311` for RHS type mismatch, `TYP-0150` for dropped reads and L1 `TYP-0360` for
constant writes. Prefer the specific existing diagnostic for an invalid base, index or unresolved name. Suppress
dependent target and mismatch errors while preserving independent RHS errors.

Plan to extend L1 `TYP-0360` to mutable views of constants and update its catalog meaning. Report it once at view
creation even if the program never writes through the view. Reserve `TYP-0818` for backing lifetime failures.

Update the shared catalog, `l0/compiler/stage1_py/l0_diagnostics.py`, the Stage 1 diagnostic trigger matrix, Stage 2
parity checks and L1 diagnostic fixtures. Document the rules in both levels' grammar, ownership and C backend
references. Coordinate ARC decision edits with the companion at closure.

## Regression tests

Run each common case on all three targets. Use distinct dynamically allocated strings and observe both caller and callee
values. Check generated C for ownership and destination selection, then verify behavior with ARC traces.

- **Borrowed parameters.** Compare `s = v`, `(s) = v`, embedded and nested field replacements, self-assignment and
  repeated writes. The caller retains its original value. Use a shadowing local, a proven independent read-only argument
  and a write through an unrelated pointer as controls for unnecessary promotion.
- **Aliased arguments.** Give `*p` sole ownership of a dynamic string. Call `replace(p, *p)`, overwrite `*p` in the
  callee, then read or return the original argument. Repeat with the arguments reversed and a helper performing the
  write. Require the original string to survive, the caller's slot to contain the replacement and balanced releases.
  Include replacement through a global, a read during callee cleanup and a later argument that propagates before the
  callee runs. Verify caller protection and balanced cleanup on both paths.
- **Pattern bindings.** Replace a string binder and a nested payload field. Separately replace the source enum, then
  read or return the original binder. Cover local, temporary and optional-unwrapped scrutinees, plus a pointer alias.
- **Parameter and pattern cleanup.** Exercise a skipped branch, repeated loop, `for` update, `with` cleanup, `break`,
  `continue`, `return` and absent `?` where legal. Check one release per acquired owner, no premature release and no
  leaked replacement.
- **Qualified writes and liveness.** Drop local `p`, assign `other::p`, then read local `p`. Expect `TYP-0150`. Exercise
  branch and loop paths, a dropped RHS read, failed revival and a valid direct local reassignment.
- **Revival on propagation.** Inside an active `with` body, drop an outer `p` and assign `(p) = maybe_pointer()?`. A
  cleanup reading `p` must report `TYP-0150` if absence can reach it. Compare successful unconditional bare and
  parenthesized reassignments, a read only on the success path and cleanup that replaces the pending return with a loop
  exit. Cover both `p` and `(p)`. The companion checks runtime effects on accepted variants.
- **Writable destinations.** Reject `1 = 2`, `get_number() = 3` and `make_box().value = 4` before C emission. Accept
  parenthesized locals, embedded fields, `(*get_box_ptr()).value` and pointer-returning calls with one evaluation.

Add these L1 cases in L1-owned fixtures.

- Replace elements of `string[2]`, nested arrays and arrays of ARC structs passed by value or bound in a pattern.
  Compare direct writes and writes through a derived slice. The caller's array stays unchanged. A genuine slice
  parameter updates its backing array. Exercise a legal unsafe pointer store as a separate control.
- Repeat the aliased argument case with `replace(view, view[0])`, including named and indirect calls. Distinguish a
  mutable view passed to an opaque callee from an independent array copy. Check that effectful and plain projections
  have identical escape results, with a genuine short-lived backing as a negative control.
- With a same-named local, write to an imported mutable binding and reject writes to an imported constant through both
  full and aliased paths. Test source and interface-only imports. Require `TYP-0360` for `values[0] = 9` on
  `const values: int[2] = [1, 2]` and nested field/index projections of supported constant aggregates.
- Exercise `let view: int[] = values`, reassignment to an existing slice, `slice(values)`, `dea::slice(values, 0, 1)`
  and calls with a slice parameter, including a callee that only reads it. Repeat through identity casts, embedded
  arrays and imported constants. Expect one `TYP-0360` per rejected view at its source. Accept an explicit mutable array
  copy, mutate it through a view and verify that only the copy changes.
- Reject a store to a returned fixed array element or a function declaration. Accept mutable arrays, slice views and
  function-valued variables. Assert the original index, bounds, unsafe and slice lifetime diagnostics survive.

## Verification criteria

Record each target's baseline, focused results and final validation separately. Check diagnostic code, count, source
span and absence of C emission for rejected programs. Require the expected values and balanced ARC traces on accepted
programs. Use the owning level's directory for each command.

```sh
# l0/
make test-stage1
make test-stage2 TESTS="expr_types_test backend_test l0c_stage2_arc_trace_regression_test"
make test-extended

# l1/
make test-compiler TESTS="expr_types_test slice_lifetimes_test backend_test l1c_arc_trace_regression_test l1c_build_run_multi_cu_test"
make test-compiler-trace TESTS="expr_types_test backend_test"
make test-extended
```

Keep the plan open until each target is implemented or explicitly deferred. At closure, resolve the ADR records, update
the relevant indexes and backlinks, and record remaining platform gaps.

[baseline]: attachments/2026-12-28-assignment-baselines/README.md
[catalog]: ../../../docs/specs/compiler/diagnostic-code-catalog.md
[companion]: 2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md
[experiment]: attachments/2026-12-28-assignment-experiments/README.md
[params]: closed/2026-04-21-shared-arc-borrowed-param-reassignment-noref.md
[safety]: ../features/2026-12-17-shared-language-safety-model-noref.md
[slots]: closed/2026-04-30-shared-arc-owned-local-reassignment-semantics-noref.md
