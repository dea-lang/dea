# Bug Fix Plan

## Assignment target evaluation and storage lifetime

- Date: 2026-12-27
- Last edited: 2026-12-28
- Status: In progress
- Title: Assignment target evaluation and storage lifetime in L0 and L1
- Kind: Bug Fix
- Severity: High
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: Compare all three lowerings against the shared expression and ownership contracts and L1's indexed assignment
  rule.
- Porting rule: Agree on observable behavior before choosing a lowering. Apply the common cases to both L0 stages and
  L1. Keep L1 indexing and its fixtures in L1.
- Target status:
  - L0 Stage 1: In Progress
  - L0 Stage 2: In Progress
  - L1 canonical compiler: In Progress
- Subsystem: Assignment lowering, expression sequencing, checked pointer access and ARC slot replacement
- Modules:
  - `l0/compiler/stage1_py/l0_backend_lowering.py`, `l0/compiler/stage1_py/l0_backend_convert.py`,
    `l0/compiler/stage1_py/l0_backend_lifetime.py`
  - `l0/compiler/stage2_l0/src/backend/lowering.l0`, `l0/compiler/stage2_l0/src/backend/convert.l0`,
    `l0/compiler/stage2_l0/src/backend/lifetime.l0`
  - `l1/compiler/src/backend/lower.l0`, `l1/compiler/src/backend/expr.l0`, `l1/compiler/src/backend/lifetime.l0`
  - `l0/compiler/shared/runtime/l0_runtime.h`, `l1/compiler/shared/runtime/include/dea_rt.h`,
    `l1/compiler/shared/runtime/src/dea_rt_alloc.c`
- Test modules:
  - `scripts/dea_tooling/native_fixtures.py`, `l0/compiler/stage2_l0/tests/fixtures/native/failures.toml`,
    `l1/compiler/tests/fixtures/native/failures.toml`
  - `l0/tests/fixtures/evaluation_order/main.l0`, `l0/compiler/stage2_l0/tests/fixtures/native/runtime_checks.l0`
  - `l0/compiler/stage1_py/tests/backend/test_codegen_lvalue_caching.py`,
    `l0/compiler/stage1_py/tests/backend/test_codegen_semantics.py`,
    `l0/compiler/stage1_py/tests/backend/test_trace_arc.py`,
    `l0/compiler/stage1_py/tests/backend/test_runtime_pointer_validation.py`,
    `l0/compiler/stage1_py/tests/backend/test_runtime_alloc_tracker.py`
  - `l0/compiler/stage2_l0/tests/backend_test.l0`, `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`,
    `l0/compiler/stage2_l0/tests/l0c_stage2_arc_trace_regression_test.py`
  - `l1/compiler/tests/backend_test.l0`, `l1/compiler/tests/l1c_build_run_multi_cu_test.py`,
    `l1/compiler/tests/l1c_arc_trace_regression_test.py`, `l1/compiler/tests/runtime_pointer_validation_test.py`,
    `l1/compiler/tests/runtime_alloc_tracker_test.py`
  - `l1/compiler/tests/fixtures/evaluation_order/main.l1`, `l1/compiler/tests/fixtures/typing/typing_conversions_ok.l1`,
    `l1/compiler/tests/fixtures/native/runtime_checks.l1`
- Related:
  - *Resolve writable storage, drop liveness and ARC ownership for assignments in L0 and L1*
    ([work/plans/bug-fixes/2026-12-27-shared-assignment-targets-and-borrowed-arc-noref.md][companion])
  - [work/plans/bug-fixes/closed/2026-12-15-shared-expression-evaluation-order-noref.md][prior]
  - [work/plans/features/2026-12-17-shared-language-safety-model-noref.md][safety]
  - [docs/decisions/0031-expression-evaluation-order.md][order]
  - [docs/decisions/0010-checked-runtime-pointer-access-validation.md][checks]
  - [docs/decisions/0002-arc-ownership-model.md][arc]
- Repro: Start with `holder.child` pointing to A. In `holder.child.value = redirect(holder, b)`, have `redirect` set
  `holder.child` to B and return 42. Keep both objects live and observe both fields. Repeat with
  `get_child(holder).value` and a successful optional RHS followed by `?`.

## Summary

Assignment lowering must define when the destination is selected, how intervening side effects affect that selection,
and whether the selected storage remains valid until the assignment completes.

The joint investigation confirmed that equivalent target spellings and RHS forms select different objects in all three
compilers. Native C compiler choice also changes destination selection and whether a stale field write is rejected. L1
fixed-array stores can bypass access-time validation, and formerly tracked slices can fall back to untracked access.
Severity is High because assignment can write to invalid storage or release the wrong ARC value. Baselines are
collected. The contract, lowering and runtime repairs remain pending.

## Boundary with the targets plan

The companion plan *Validate assignment targets and preserve borrowed ARC values* supplies the resolved storage path,
slice origin and ownership facts. It owns writable destinations, call argument protection, parameter and pattern
ownership, and definite liveness through cleanup. This plan consumes those facts to evaluate each reached operand once,
validate the selected storage, stabilize the incoming assignment value and replace the current occupant.

Use the joint baselines when changing a shared path. Follow the proposed handoff below before backend work. This plan
owns the slot replacement wording in shared ADR-0002 and L0 ADR-0008, plus the runtime cases for effectful views and
propagation. Coordinate edits with the companion's binding and call rules. Reuse fixtures within each level.

## Investigation findings

The 2026-12-28 joint report and reproducible corpus are in
[work/plans/bug-fixes/attachments/2026-12-28-assignment-baselines/README.md][baseline]. All three targets were exercised
under Clang and GCC at `-O0` and `-O2`, with valid Clang controls in full, basic and unchecked modes. Host coverage is
Intel macOS. No compiler or runtime repair is included.

- For the direct redirection repro with a plain RHS, Clang writes B and GCC writes A. A successful `?` makes both write
  B. The pointer getter selects A once in both cases. Absence skips the store after any reached target effects. Inline C
  operands explain the host difference, and emitted RHS preparation explains the propagation difference.
- With a getter-selected field and a plain RHS that drops the object, Clang reports use after free. GCC checks the
  pointer before the RHS drop and then performs the stale store without another check. Explicitly sequence validation
  after effects that can invalidate the selected backing.
- An already-stale target with a present propagating RHS fails after RHS effects. With an absent RHS it returns without
  checking the final access. Early target validation would change this observable failure precedence.
- L1 captures descriptor and index snapshots correctly in the nested descriptor-array control. Base/index/RHS markers
  and bounds-versus-absence controls satisfy the existing indexed order.
- L1 fixed-array writes through a heap object complete after either the index or RHS drops it. The saved field address
  has no validation at the eventual store. The corresponding read with an invalidating index reports use after free.
- L1 slices permit stores after an index or RHS unregisters exact or interior foreign backing that stays allocated.
  Re-registration at the same address also permits the store. A saved descriptor carries no tracking history.
- The current-occupant ARC replacement and self-assignment controls pass with balanced traces. Preserve those results
  while repairing selection, borrowed ownership and lifetime handling.

The companion supplies declaration/binding identity, writable storage paths, by-value ownership roots and original array
origins. This plan uses those facts to capture reached operands once and enforce access-time lifetime checks. Keep both
probe families together when changing a shared lowering path.

## Open decisions

- **Operand order.** Recommend target-first, left-to-right selection, preserving L1's indexed contract and selecting A
  for both repro spellings. Uniform RHS-first would change indexed behavior. An indexing exception complicates mixed
  paths. Document the selected contract before converting disputed baseline values into regression expectations.
- **Check timing.** Recommend checking intermediate reads and the selected destination during selection, then
  revalidating before each actual access after intervening effects. The final validation must be explicitly sequenced
  after the RHS. Read the current ARC occupant only after securing the incoming value. Early rejection of an invalid
  target changes the observed RHS-effects and absence behavior and requires a documented compatibility decision.
- **Storage lifetime.** Prototype evaluation-local evidence for known tracked backing before the next effectful operand.
  Preserve the record, generation and checked offset, and reject disappearance or replacement at use instead of
  rebinding to a new owner or the untracked path. Preserve the existing exception for backing already untracked when
  selected. Prefer detection over deferring `drop` or changing reclamation semantics.
- **Cost and scope.** Measure the prototype before adopting continuous allocation identity. Full mode can capture
  interior owners. Basic mode can preserve exact hits but needs a defined interior-miss boundary. Unchecked mode keeps
  explicit lifetime obligations. Resolve generation exhaustion and reentrancy. No guard implementation, alternative
  ownership strategy, timing benchmark or code-size comparison is established by this investigation.

These are recommendations. Keep the ADR dispositions pending until the contract and its mode boundaries are selected.

## ADR Impact

- Decision: When does an assignment evaluate its destination relative to the RHS and propagation?
  - Scope: Shared
  - Disposition: Pending
  - ADR: None
  - Rationale: ADR-0031 specifies eager expression operands. Assignment is a statement and needs an explicit rule.
- Decision: How does the shared assignment rule interact with L1's existing indexed assignment order?
  - Scope: L1
  - Disposition: Pending
  - ADR: None
  - Rationale: A uniform RHS-first rule would change observable behavior for array, slice and raw-pointer writes.
- Decision: Which pointer checks run during target selection and which run when storage is accessed?
  - Scope: Shared
  - Disposition: Pending
  - ADR: None
  - Rationale: The timing determines whether later effects run and which failure or propagation wins.
- Decision: Does a delayed access require the same tracked allocation that was live when the base was evaluated?
  - Scope: Shared
  - Disposition: Pending
  - ADR: None
  - Rationale: ADR-0010 describes validation and bounded quarantine. Preserving identity across address reuse would
    strengthen that contract.
- Decision: Can an L1 slice captured with tracked backing later use the untracked access path?
  - Scope: L1
  - Disposition: Pending
  - ADR: None
  - Rationale: A lookup miss after unregistration or eviction can resemble a valid stack-backed slice. Decide how each
    mode distinguishes these cases independently of address reuse.
- Decision: Secure the incoming ARC value before releasing the current occupant of the selected slot.
  - Scope: Shared
  - Disposition: Amend ADR
  - ADR: `docs/decisions/0002-arc-ownership-model.md`
  - Rationale: The release-first wording conflicts with self-assignment and the ownership references.
- Decision: Apply the shared slot replacement order to both L0 stages.
  - Scope: L0
  - Disposition: Amend ADR
  - ADR: `l0/docs/decisions/0008-arc-ownership-model.md`
  - Rationale: The L0 consequences section repeats the release-first wording.
- Decision: How does ARC replacement interact with a target or RHS that can replace the same slot or exit early?
  - Scope: Shared
  - Disposition: Pending
  - ADR: None
  - Rationale: Operand order determines when to secure a borrowed value and which owners need cleanup on propagation.

## Lowering mechanism and remaining evidence

L0 Stage 1 builds a C target string in `_emit_lvalue_with_caching`. L0 Stage 2 and L1 use `be_emit_lvalue`. All three
construct the target before lowering the RHS. They save some pointer-producing calls in temporaries, while a mutable
field read can remain in the final C expression. Constructing that expression does not perform the read. RHS preparation
for `?` or ARC can run first. With both operands inline, the host C compiler can determine the order. ARC cleanup and
the store can also expand the same target expression twice.

Compare the two target spellings in the repro with a plain RHS, a propagating RHS and an ARC-bearing field. Trace the
order of effects and the destination of the store. A getter that simply returns the same pointer should not change which
object receives the value. A second example, `p[compute_index()] = compute_value()` in L1, isolates lifetime. Let the
index or RHS independently invalidate the original allocation through an alias.

[l1/docs/reference/grammar.md][grammar] requires base evaluation, index evaluation and the bounds or offset check before
the RHS. A slice uses its original data pointer and length. L1's `be_emit_index` already captures slice and pointer
bases, nonliteral indices and some array addresses. `be_emit_checked_index_lvalue` separates bounds checks and wide
offset conversion from the eventual pointer access. Check both the saved address of a fixed array inside a heap object
and the saved descriptor of a slice. Neither alone keeps its backing storage alive.

Compare implicit array-to-slice conversion with explicit `slice`. Both lowering paths can copy an array when selecting
it has side effects. For a resolved mutable array location, evaluate the selection once and preserve its destination
across any later operands, including range arguments. Only materialize independent backing for a genuine array value
with the lifetime established by the companion.

L1 sets `_RT_ACCESS_UNTRACKED_OK` for slice indexing. After `rt_unregister_foreign` or quarantine eviction, a lookup can
miss a previously known owner and accept the address as untracked. This can happen without any address reuse. Compare
this transition with backing that was already untracked when selected.

## Alternatives to evaluate

### Assignment order

For the field repro, observe which object receives 42. For `base()[index()] = rhs()?` in L1, record calls on success and
on absence. Assume the base and index succeed.

| Candidate                               | Field written | Calls on success | Calls on absence |
| --------------------------------------- | ------------- | ---------------- | ---------------- |
| Target first, left to right             | A             | base, index, rhs | base, index, rhs |
| RHS first throughout                    | B             | rhs, base, index | rhs              |
| RHS first except for L1 indexed targets | B             | base, index, rhs | base, index, rhs |

Target-first preserves L1's indexed order. Uniform RHS-first changes which index is used if the RHS mutates it, and
which checks run if the RHS propagates. An exception for indexing needs a rule for mixed targets such as
`p.items[i].field` and `rows[i].child.value`. No candidate performs the outer store on absence.

For each candidate, specify the sequence for a direct store, dereference, pointer field, embedded value and nested
index. Preserve writes into the selected embedded storage. Copying an aggregate into a temporary can lose the write.
RHS-first removes one interval of possible invalidation. An effectful index can still invalidate a previously evaluated
base, even in a read such as `let x = p[compute_index()]`.

### Check timing and allocation identity

Compare the following choices independently of operand order. A check needed to read an intermediate pointer such as
`holder.child` belongs at that read. Distinguish such reads, explicit unwraps, index conversions and bounds checks from
permission to access the final slot.

- **Validate at the final access.** Delay the final pointer check until the first actual use of the slot, including ARC
  cleanup. Earlier effects can run even if the destination will fail. If `?` skips the store, the final check may never
  run. Establish how generated C represents the pending location safely across release of the payload.
- **Check early and revalidate.** Diagnose an invalid target before later effects and check again after any evaluation
  that could invalidate it. Define what can be checked before the index is known and what happens if the index itself
  invalidates the base. Repeating an address lookup can accept a new allocation at the same address.
- **Protect the allocation while selected.** Compare preventing release, rejecting a conflicting release and deferring
  reclamation. Specify when `drop`, raw release, reallocation and foreign unregistration take effect. Keeping bytes
  allocated alone does not preserve a live object or its ARC fields. Account for nested accesses and early exits.

For each choice, decide whether the contract checks current accessibility or also requires continuous allocation
identity from capture to use. Check the first observable failure for an already invalid target, an invalidation during
the index, a failing RHS and an absent RHS. Distinguish recording identity from reporting an early failure.

### Evidence for storage lifetime by mode

Compare checking current accessibility, requiring continued tracking and requiring the same live allocation or
registration. Distinguish backing that was untracked at selection, a known record that disappears and a new owner at the
same address. For each policy, specify whether the untracked slice path is available and what callers must guarantee.
Account for the limits of detecting a release or address reuse that predates selection.

- **Full.** Compare exact and interior bases, registered foreign storage and valid stack-backed slices. Check
  compatibility with existing raw-pointer diagnostics and the slice exception for untracked storage.
- **Basic.** Compare existing lookup behavior with retaining evidence of an exact hit. Assess interior misses separately
  and identify the cost of any stronger guarantee.
- **Unchecked.** Document caller obligations without a tracker. Preserve language-level sequencing, index checks and ARC
  replacement. Use only valid lifetime cases.

Measure representative direct, indexed and ARC stores against the current lowering in each mode. Record lookup counts,
execution time and generated code size. Compare behavior on existing valid programs, failure locations, runtime helper
interfaces and archive compatibility before selecting a policy.

### Temporary allocation guards as one possible implementation

Both runtimes pool allocation records. A static `_rt_ptr_site` caches an owner and generation. A cache miss can look up
the address again and refresh the cache. Recursive evaluation can also overwrite the same static site.

One option for continuous identity is a separate local guard for each active evaluation. It could capture the stable
record, its generation and a checked byte offset for an interior base before the next effectful operand. For
`p[f()] = g()`, capturing after `f()` would miss invalidation inside `f()`. For a nested pointer load, identify which
allocation backs each subsequent access.

- At each required access, check liveness and the saved generation before using the payload. A mismatch would fail
  without rebinding to a new owner. Validate range, offset arithmetic, alignment and access mode before deriving the
  address from the live record. Avoid evaluating a dangling C pointer or forming an invalid field address.
- Assess whether existing helpers can capture metadata without changing failure order. Compare generated local state,
  runtime helper and archive compatibility, lookup costs and opportunities to omit redundant work. A local guard could
  leave pointer layouts and C calling conventions unchanged.
- Both counters currently wrap to one. A strict guarantee needs a policy for exhaustion or safe reuse. Include
  quarantine, recycled records, registered foreign lifetimes and the current single-threaded tracker assumption.
- A guard cannot recover an alias's history if its address was reused before capture. Full checks can resolve tracked
  interiors. Basic checks can miss them. Some slice backing is untracked even in full mode. Unchecked mode has no
  tracker. Define the guarantee and caller obligations separately for each case.

## ARC and control flow

Use the slot replacement contracts in [l0/docs/reference/ownership.md][own0] and [l1/docs/reference/ownership.md][own1]
when evaluating every option. They require a stable incoming value before release. Reuse an existing owner when it
covers the required interval. Keep the companion's call and binding protection separate from assignment ownership.

- Separate selection of a slot from reading its occupant. In `*p = replace_and_return(p)`, start with A, let the call
  install B and return C. The inner replacement releases A. The outer replacement must release B once and install C.
  Saving A for later cleanup would release the wrong value.
- Protect an incoming borrowed value across any later mutation. Transfer an owned result once. Check access before
  touching the current occupant and use the same selected slot for cleanup and storage. Cover self-assignment and
  aggregates with multiple ARC fields. Retaining a string does not keep a manually managed containing allocation live.
- On propagation from either operand, preserve completed effects, skip the outer replacement and clean up acquired
  owners and active `with` resources once. Distinguish propagation from a runtime panic. Specify the cleanup of any
  temporary protection if that alternative is selected.

## Work sequence

1. Use the collected generated-C and native baselines on all three targets. Extend coverage for the remaining
   reallocation, eviction, reentrancy, cleanup and competing-failure cases identified in the joint report. Keep observed
   differences separate from behavior already specified by the language.
2. Compare the candidates in a table of effects, failure precedence, destination identity, ARC ownership and mode
   coverage. Include measured costs and compatibility findings. Document the selected contract before fixing expected
   results for disputed cases.
3. Apply that contract to the three lowerings and any affected runtimes. Inspect L1's shared read and write paths for
   the same base/index lifetime gap. Keep L0 tests independent of L1. Update both levels' grammar, ownership, backend
   and runtime references where affected, and reconcile the shared safety inventory and ADRs with the companion plan.

No new compiler diagnostic is proposed. Use existing runtime failure reporting and preserve source locations. If a
candidate requires static rejection, revisit [docs/specs/compiler/diagnostic-code-catalog.md][catalog] before extending
scope. General temporal safety for arbitrary escaped pointers, changes to writable-target classification, new L0
indexing syntax and L2 are outside this plan.

## Regression tests

Run the common cases as generated programs under L0 Stage 1, L0 Stage 2 and canonical L1. Use distinct mutations and
event counters. Set order-dependent expectations from the chosen contract. Keep existing specified behavior covered
throughout the comparison.

- **Selection and effects.** Compare the repro, `*(holder.child)` with a compatible pointee, parenthesized targets,
  pointer-returning calls, nested embedded fields and an unrelated store. Assert the exact effect sequence, one
  evaluation per reached operand and the final values of both live objects. Repeat in a loop and a `for` update.
- **Propagation and failure.** Use successful and absent `?` on either side where legal. Pair a failing target unwrap
  with an absent RHS, and a read-only destination with an effectful RHS. Check which effects ran, the first failure and
  its source location, and the absence of an outer store on propagation.
- **Cleanup after revival.** In an accepted variant of the companion's `(p) = maybe_pointer()?` case, have an active
  `with` cleanup record an event without reading the dropped pointer. Observe the replacement on success only. Verify
  one cleanup and no outer store on absence, including a cleanup that overrides the pending exit.
- **ARC.** Exercise the A/B/C replacement, self-assignment, an alias of the incoming string, a fresh owned result,
  nested ARC fields and propagation out of a `with` scope. Include a target that mutates the RHS owner and a target that
  propagates after an owned RHS under RHS-first evaluation. Use dynamic strings. Verify exact releases and transfers,
  surviving aliases, cleanup order and balanced generated-program traces on normal and propagating exits.
- **Lifetime.** Exercise callee-side `drop`, raw release and reallocation through aliases. Include a still-live interior
  target and a reentrant call through the same source site. Check the specified failure before any access to invalid
  storage, including the first ARC release. Retain a valid control for every failure.
- **Identity, if promised.** Unregister and register the same live foreign buffer during evaluation to create a
  deterministic new registration at the same address. Compare with an identical repeated live registration. Exercise
  record reuse, eviction and generation exhaustion in runtime fixtures. Avoid relying on allocator address reuse.

Add these L1-owned cases.

- **Indexed access.** Cover fixed arrays inside pointer-backed structs, nested rows, slice descriptor replacement,
  mutable indices, ARC elements and raw indexing inside `unsafe func`. Invalidate backing separately in the index and
  RHS. Pair each delayed write with a read when the index can invalidate the base. Include wide signed and unsigned
  offsets and out-of-bounds indices competing with an absent RHS.
- **Array views.** Compare `slice(boxes[i].items)[0] = v` with `slice(boxes[next()].items)[0] = v` for the same row.
  Repeat with implicit conversion into a mutating helper and an explicit range whose arguments change the row index.
  Require one call per reached operand, a write to the original row, an untouched neighbor and balanced ARC ownership.
  Use an actual array rvalue as a temporary-backing control.
- **Lost tracking.** Start with a slice into a live registered foreign array. Unregister it in the index or RHS, leave
  the buffer allocated and keep it unregistered. Separately retire tracked heap backing and force eviction before use.
  Compare a still-registered buffer, a quarantined record and a valid stack-backed slice. Exercise both exact and
  interior bases. Keep the no-record cases separate from re-registration at the same address. Use runtime fixtures to
  observe how each candidate handles a missing record without dereferencing freed storage. Where the selected contract
  requires rejection, verify it occurs before forming a stale address or releasing an ARC occupant.

## Verification criteria

Run valid programs in full, basic and unchecked modes. Exercise invalid lifetime cases only where the mode promises
detection. Compare generated C and observable results under supported GCC and Clang at `-O0` and `-O2`. Inspect
sequencing and lifetime without requiring a particular temporary name or helper. Distinguish compiler traces from
generated-program traces.

Keep named failures in the native fixture directories' `failures.toml` and run each in an isolated process. The current
runner checks the abort status and panic text. For competing failures, require a harness that also captures flushed
event markers on a separate channel and checks their exact order and absence of later effects. Assert the first failure
category and the source file and line of the failing access independently of allocation and release locations. Include
two sites with the same panic category so a failure at the wrong site cannot pass.

Run `typing_conversions_ok` explicitly in all runtime modes. The L1 aggregate selects a native sample that omits it, and
semantic analysis alone cannot verify the fixture's runtime assertions.

Run the following from the owning level after implementation.

```sh
# l0/
make test-stage1
make test-stage2 TESTS="backend_test l0c_build_run_test l0c_stage2_arc_trace_regression_test"
make test-native-fixtures FIXTURE=runtime_checks
make test-extended

# l1/
make test-compiler TESTS="backend_test l1c_build_run_multi_cu_test l1c_arc_trace_regression_test runtime_pointer_validation_test runtime_alloc_tracker_test"
make test-native-fixtures FIXTURE=runtime_checks
make test-native-fixtures FULL=1 FIXTURE=typing_conversions_ok
make test-compiler-trace TESTS="backend_test"
make test-extended
```

Record baseline and final evidence per target, runtime mode and host compiler, including gaps. Resolve each ADR question
and account for every target as implemented or explicitly deferred before closure.

[arc]: ../../../docs/decisions/0002-arc-ownership-model.md
[baseline]: attachments/2026-12-28-assignment-baselines/README.md
[catalog]: ../../../docs/specs/compiler/diagnostic-code-catalog.md
[checks]: ../../../docs/decisions/0010-checked-runtime-pointer-access-validation.md
[companion]: 2026-12-27-shared-assignment-targets-and-borrowed-arc-noref.md
[grammar]: ../../../l1/docs/reference/grammar.md
[order]: ../../../docs/decisions/0031-expression-evaluation-order.md
[own0]: ../../../l0/docs/reference/ownership.md
[own1]: ../../../l1/docs/reference/ownership.md
[prior]: closed/2026-12-15-shared-expression-evaluation-order-noref.md
[safety]: ../features/2026-12-17-shared-language-safety-model-noref.md
