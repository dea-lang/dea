# Bug Fix Plan

## Assignment target evaluation and storage lifetime

- Date: 2026-12-28
- Last edited: 2026-12-28
- Status: Completed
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
- Porting rule: Apply the selected contract to both L0 stages and L1. Keep L1 indexing and its fixtures in L1.
- Target status:
  - L0 Stage 1: Implemented
  - L0 Stage 2: Implemented
  - L1 canonical compiler: Implemented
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
    ([work/plans/bug-fixes/closed/2026-12-27-shared-assignment-targets-and-borrowed-arc-noref.md][companion])
  - [work/plans/bug-fixes/closed/2026-12-15-shared-expression-evaluation-order-noref.md][prior]
  - [work/plans/features/2026-12-17-shared-language-safety-model-noref.md][safety]
  - [docs/decisions/0031-expression-evaluation-order.md][order]
  - [docs/decisions/0010-checked-runtime-pointer-access-validation.md][checks]
  - [docs/decisions/0002-arc-ownership-model.md][arc]
- Repro: Start with `holder.child` pointing to A. In `holder.child.value = redirect(holder, b)`, have `redirect` set
  `holder.child` to B and return 42. Keep both objects live and observe both fields. Repeat with
  `get_child(holder).value` and a successful optional RHS followed by `?`.

## Summary

Both L0 stages and the canonical L1 compiler now select and validate the target before the RHS, then revalidate before
access after possible invalidation. In checked modes, known tracked backing must retain continuous allocation identity.
A successful store replaces the current ARC occupant of the original slot.

Previously, Clang and GCC could select different objects. A stale write could bypass the runtime checks or release the
wrong ARC value. L1 could also write through a slice after its registration disappeared.

## Accepted assignment contract

1. **Select the location.** Evaluate each reached target operand exactly once, left to right, before the RHS. Capture
   every mutable component needed to identify the destination. Check intermediate accesses at their point of use.
   Preserve embedded storage, including fields, parenthesized locations and array rows. Naming a whole local for
   replacement does not read its old value. A pointer read selects separate backing for subsequent projections.
2. **Check early.** Establish the backing identity available in the active mode before any intervening effect, including
   an effectful index. In L1, capture the base, including both slice fields, then the index. Complete the required
   bounds or offset check, conversion and destination checks before starting the RHS. A detectable invalid destination
   fails before RHS effects even when the RHS would propagate absence. If an index completes after invalidating
   recognized backing, fail before any dependent access or RHS. Preserve the same protection on shared indexed reads.
3. **Evaluate and secure the incoming value.** Finish the RHS, conversions and any necessary ARC protection. A `?` that
   propagates from either operand preserves completed effects, skips remaining evaluation and the outer replacement, and
   cleans up acquired owners and active `with` resources once. A skipped access needs no final validation. For example,
   if the RHS drops an initially valid target and returns absence, the absence still propagates.
4. **Replace the current occupant.** Before each actual access after possible invalidation, revalidate the selected
   storage, including permission, range, alignment and the identity rule below. Check before reading or releasing the
   current ARC occupant. Release that occupant once and install the secured value in the same slot. Never re-evaluate
   the target or release an occupant saved before the RHS. Preserve inner writes if the outer assignment propagates.

The rule applies to simple stores, mixed field/index paths and `for` updates. The redirection repro writes A for both
target spellings, including a present `?`. An absent RHS still runs the getter once. This deliberately changes the Clang
plain-field result and both compilers' direct-field propagation result. In the stale-target probe, early validation
leaves only the target marker before failure. RHS-first would change L1's established index, bounds and propagation
behavior without solving invalidation during the index.

### Identity by runtime mode

| Mode      | Required behavior for a pending access                                                                                                                                                                                       |
| --------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Full      | Preserve a recognized exact or interior allocation or foreign registration through use. Keep the existing allowance for initially untracked slice backing, including valid local arrays. Ordinary pointer rules still apply. |
| Basic     | Preserve every known owner, including a field or row reached through a recognized enclosing base. A fresh exact-base lookup can miss an interior address. Such a miss retains basic mode's existing caller obligations.      |
| Unchecked | No allocation tracking. Callers maintain valid lifetimes. Preserve sequencing, propagation, ARC and language checks, including bounds and wide-index conversions.                                                            |

A known owner must remain the same live allocation or registration from capture through every required access. Reject
loss, eviction, replacement or successful reallocation even at the same address. Never fall back to untracked access or
adopt a replacement owner. Repeating an identical live registration remains valid. Ordinary release operations take
effect immediately. The rule protects each location still needed, so dropping a parent after selecting its independently
live child does not invalidate the child. No guarantee recovers history lost before selection.

## Boundary with the targets plan

The companion supplies the resolved storage path, binding identity, liveness and original array backing. It also covers
call-duration protection and ownership of parameters and pattern bindings. This plan covers dynamic selection, runtime
checks, slot replacement and propagation. Both plans contributed to shared ADR-0002 and L0 ADR-0008.

## Investigation findings

The 2026-12-28 joint report and reproducible corpus are in
[work/plans/bug-fixes/attachments/2026-12-28-assignment-baselines/README.md][baseline]. All three targets were exercised
under Clang and GCC at `-O0` and `-O2`, with valid Clang controls in full, basic and unchecked modes. Host coverage is
Intel macOS. These findings describe the original compilers.

- For the direct redirection repro with a plain RHS, Clang writes B and GCC writes A. A successful `?` makes both write
  B. The pointer getter selects A once in both cases. Absence skips the store after any reached target effects. Inline C
  operands explain the host difference, and emitted RHS preparation explains the propagation difference.
- With a getter-selected field and a plain RHS that drops the object, Clang reports use after free. GCC checks the
  pointer before the RHS drop and then performs the stale store without another check.
- An already-stale target with a present propagating RHS fails after RHS effects. With an absent RHS it returns without
  checking the final access. The accepted rule makes the detectable target failure win in both cases.
- L1 captures descriptor and index snapshots correctly in the nested descriptor-array control. Base/index/RHS markers
  and bounds-versus-absence controls satisfy the existing indexed order.
- L1 fixed-array writes through a heap object complete after either the index or RHS drops it. The saved field address
  has no validation at the eventual store. The corresponding read with an invalidating index reports use after free.
- L1 slices permit stores after an index or RHS unregisters exact or interior foreign backing that stays allocated.
  Re-registration at the same address also permits the store. A saved descriptor carries no tracking history.
- The current-occupant ARC replacement and self-assignment controls pass with balanced traces.

## Experimental evidence

[work/plans/bug-fixes/attachments/2026-12-28-assignment-experiments/README.md][experiment] records both isolated
prototypes, timing controls, coverage, limitations and reproduction. The optimized lowering matched all 886 original
observations and 157 fixture and counter controls. All 88 additional checks passed. The separate L1 effectful
array-to-slice probes still selected a copy. The companion restored the original backing in production.

The optimized Stage 2 build kept 85 of 423 allocation guards. With matched pointer-check inlining, basic-mode median
overhead was 1.93% to 2.62% across three Hamurabi blocks and 0.38% for self-generation. Basic text grew 0.225%. These
results support the guarantee on the measured workloads. The 3% engineering target applies to the paired median.
Individual runs and slice-heavy applications can exceed it. Keep the semantic contract independent of any specific guard
layout, cache or inlining strategy.

## Failure precedence and exhaustion

- **L1 indexed reads and writes.** Once an index expression completes, check the captured backing identity before
  converting the result to an offset or checking bounds. If the index both invalidates known backing and returns an
  invalid offset, report the lost backing first. A failure or propagation inside the expression still stops evaluation
  there. Both checks precede the RHS. Test both outcomes with paired reads and writes and a live-base control.
- **Both checked runtimes.** Panic before a generation increment can wrap into reuse. Never issue a recycled identity or
  publish a registration with a reused generation. Exercise the boundary with forced counters.

## ADR Impact

- Decision: Evaluate each reached assignment target operand once from left to right before the RHS.
  - Scope: Shared
  - Disposition: Amend ADR
  - ADR: `docs/decisions/0031-expression-evaluation-order.md`
  - Rationale: Extend eager operand sequencing and propagation to assignment statements.
- Decision: Preserve L1 fixed-array index selection and bounds checks before the RHS.
  - Scope: L1
  - Disposition: Covered by ADR
  - ADR: `l1/docs/decisions/0011-fixed-size-array-policy.md`
  - Rationale: The checked index remains stable when the RHS changes its source.
- Decision: Keep L1 raw-pointer index conversion checks in every mode.
  - Scope: L1
  - Disposition: Covered by ADR
  - ADR: `l1/docs/decisions/0010-unsafe-marker-and-raw-pointer-indexing.md`
  - Rationale: Even unchecked assignment must convert the index into its runtime domain before the RHS.
- Decision: Validate during selection and revalidate before access after any possible invalidation.
  - Scope: Shared
  - Disposition: Amend ADR
  - ADR: `docs/decisions/0010-checked-runtime-pointer-access-validation.md`
  - Rationale: Early failure suppresses later effects. The first use after an effect can be an ARC cleanup.
- Decision: Require continuous identity for known tracked backing within each checked mode's lookup coverage.
  - Scope: Shared
  - Disposition: Amend ADR
  - ADR: `docs/decisions/0010-checked-runtime-pointer-access-validation.md`
  - Rationale: Current accessibility and bounded quarantine cannot distinguish a replacement at the same address.
- Decision: Keep the selected L1 slice descriptor and forbid fallback to untracked access after a known hit.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0015-slice-types-and-intrinsics.md`
  - Rationale: The descriptor preserves the view but cannot establish continuity of its backing by itself.
- Decision: Secure the incoming ARC value before releasing the current occupant of the selected slot.
  - Scope: Shared
  - Disposition: Amend ADR
  - ADR: `docs/decisions/0002-arc-ownership-model.md`
  - Rationale: Correct the release-first consequences and cover reentrant replacement and skipped stores on propagation.
- Decision: Apply the shared slot replacement order to both L0 stages.
  - Scope: L0
  - Disposition: Amend ADR
  - ADR: `l0/docs/decisions/0008-arc-ownership-model.md`
  - Rationale: The L0 consequences section repeats the release-first wording.
- Decision: Report loss of recognized backing before final index conversions or bounds errors after an L1 index returns.
  - Scope: L1
  - Disposition: New ADR
  - ADR: `l1/docs/decisions/0072-indexed-access-failure-order.md`
  - Rationale: One precedence rule covers fixed arrays, raw pointers and slices across reads and writes.
- Decision: Panic before generation exhaustion could permit a tracked allocation identity to repeat.
  - Scope: Shared
  - Disposition: Amend ADR
  - ADR: `docs/decisions/0010-checked-runtime-pointer-access-validation.md`
  - Rationale: Counter reuse can make a retired allocation appear live to an active evaluation.

## Lowering and runtime constraints

A C expression for a target can still read a mutable field after emitted RHS preparation. Each backend captures the slot
before that preparation. The L1 index and slice paths preserve the storage selected by `boxes[next()].items` through
range arguments and later writes as specified in [l1/docs/reference/grammar.md][grammar].

Recursive calls can refresh the same static `_rt_ptr_site`. Each evaluation therefore keeps its own allocation evidence.
A lookup miss alone cannot prove stack origin. The production implementation preserves the access location in runtime
failures and requires no new entry in [docs/specs/compiler/diagnostic-code-catalog.md][catalog]. General temporal safety
for arbitrary escaped pointers, new L0 indexing syntax and L2 remain outside this plan.

## ARC and control flow

Use the slot replacement contracts in [l0/docs/reference/ownership.md][own0] and [l1/docs/reference/ownership.md][own1]
throughout lowering. They require a stable incoming value before release. Reuse an existing owner when it covers the
required interval. Keep the companion's call and binding protection separate from assignment ownership.

- Separate selection of a slot from reading its occupant. In `*p = replace_and_return(p)`, start with A, let the call
  install B and return C. The inner replacement releases A. The outer replacement must release B once and install C.
  Saving A for later cleanup would release the wrong value.
- Protect an incoming borrowed value across any later mutation. Transfer an owned result once. Check access before
  touching the current occupant and use the same selected slot for cleanup and storage. Cover self-assignment and
  aggregates with multiple ARC fields. Retaining a string does not keep a manually managed containing allocation live.
- On propagation from either operand, preserve completed effects, skip the outer replacement and clean up acquired
  owners and active `with` resources once. Distinguish propagation from a runtime panic. Balance temporary protection on
  each normal or propagating exit.

## Regression tests

Run the common cases as generated programs under L0 Stage 1, L0 Stage 2 and canonical L1. Use distinct mutations and
event counters. Use the accepted contract for order-dependent expectations.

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
  propagates before a string-producing RHS can run. Use dynamic strings. Verify exact releases and transfers, surviving
  aliases, cleanup order and balanced generated-program traces on normal and propagating exits.
- **Lifetime.** Exercise callee-side `drop`, raw release and reallocation through aliases. Include a still-live interior
  target and a reentrant call through the same source site. Check the specified failure before any access to invalid
  storage, including the first ARC release. Retain a valid control for every failure.
- **Identity.** Unregister and register the same live foreign buffer during evaluation to create a deterministic new
  registration at the same address. Compare with an identical repeated live registration. Exercise record reuse,
  eviction and generation exhaustion in runtime fixtures. Avoid relying on allocator address reuse.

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
  observe missing records without dereferencing freed storage. For known backing, verify rejection occurs before forming
  a stale address or releasing an ARC occupant.

## Production implementation and verification

- All three backends finish target selection before emitting RHS preparation. A projected store saves one slot and
  secures the incoming value before any ARC cleanup. When evaluation can invalidate backing, the checked runtimes save
  the owner's stable record, generation and byte offset in the current evaluation. Resumption checks identity before
  deriving an address. The same validated slot supplies the current occupant and receives the new value. Absence skips
  the final access. A conservative proof for simple reads, literals and scalar operations avoids redundant checks.

- L1 carries the enclosing owner through inline slice ranges, array rows and embedded fields. Delayed indexed reads and
  writes check identity after the index returns and before conversion or bounds checks. Reading a separate pointer or a
  stored descriptor starts a new selection. The indexed lookup cache records allowed misses only until the next
  registration. Neither runtime allows generation wraparound.

- A nested fixed row has a raw C array type. The L1 backend selects that exact storage, copies a row used as a value
  into a wrapper and moves the secured elements after cleanup. `evaluation_order` covers copying a row, self-assignment,
  replacing the source and retaining an independent copy of ARC-bearing elements.

- The shared native runner matches the exact flushed event sequence, abort category and marked access line for competing
  failures. Tests distinguish the access site from the release site and exercise POSIX, Windows drive, mixed and UNC
  paths. Both trackers have forced exhaustion probes, including a repeated live registration.

- On Intel macOS, the programs in
  [work/plans/bug-fixes/attachments/2026-12-28-assignment-experiments/README.md][experiment] passed 440 executions
  across both L0 stages and 528 in L1. Clang 20.1.8 and GCC 15.3.0 ran the main cases at `-O0` and `-O2` and additional
  L1 cases at `-O2`, with the modes and zero-quarantine variants applicable to each case. All 60 L1 programs regenerated
  byte-identical C after the nested array view and whole-row corrections.

- Separate memory and ARC traces of generated programs passed on 12 cases per L0 stage and 20 in L1, including
  `evaluation_order` and `assignment_ownership`. The compiler traces of `backend_test` and `c_emitter_test` also passed
  without object or string leaks on both native compilers.

- L0 Stage 1 passed 1,785 tests and six subtests. Both stages passed 66 native runtime checks each. Stage 2 passed all
  60 compiler tests, including the triple bootstrap and generated-program ARC regressions. The extended gate passed all
  34 trace checks, 82 native fixtures per stage, example checks and workflow tests. The shared repository checks passed
  713 tests with one skip.

- L1 passed all 208 native fixtures (79 compiled and 129 expected rejections), with 182 executions. Focused runs
  verified 164 native runtime checks and all three `typing_conversions_ok` modes. The tracker and multi-unit suites
  passed. The tooling and predecessor compatibility checks passed 53 tests and 72 subtests.

- The L1 pointer suite passed with normal preparation and with explicitly supplied runtime archives. The L1
  `l1c_arc_trace_regression_test` suite passed with explicit runtime archives after the whole-row correction.

- The level-owned `evaluation_order` and `assignment_ownership` programs passed 72 additional executions across all
  three targets, both host compilers, both optimization levels and all three runtime modes.

### Production measurements

Compare the ARC implementation with the new lowering using the same Stage 2 sources for both Stage 1 compilers. Compile
each generated C file with its own header, MacPorts Clang 20.1.8 at `-O2`, ordinary inlining and a 256-entry quarantine.
Check identical generated output outside each timed interval. Time elapsed from process startup through output for
`--gen hamurabi` and `--gen l0c`. Randomize the first of each two pairs and reverse the second. Report the median of the
paired percentage differences. Generated C grew from 9,533,097 to 9,617,634 bytes (0.89%). The Mach-O `__text` section
grew from 1,422,112 to 1,431,136 bytes in basic mode and from 1,423,728 to 1,432,768 in full (0.63% in each).

For the L1 comparison, link each version of a generated loop against its matching runtime with Clang 20.1.8 at `-O2`.
Use a slice over either of two tracked `int[2]` arrays, call an external identity function for the RHS in a separate
translation unit and store at index zero. Compare one fixed owner with alternating owners. Warm up 16,384 stores, time
1,048,576 stores with a monotonic clock and verify both arrays.

The first timings overlapped the test suites. The middle half of four self-generation pairs spanned -12.2% to +6.5% in
basic and -23.5% to +7.9% in full. This spread exceeds the engineering budget. The following block began after L0
validation finished, while some L1 tests continued. For comparison with the prototype, force the pointer check and the
capture, selection and resumption helpers out of line in private copies of the headers. This reduced code growth to
0.28% in both modes.

[work/plans/bug-fixes/attachments/2026-12-28-assignment-experiments/production-pairs.csv][pairs] records all measured
pairs. `concurrent` identifies the first block under load. `steady` and `rotate` are the fixed and alternating owner
loops. The table uses the `ordinary` and `out_of_line` blocks. Each timing is a paired median against the corresponding
ARC build. The parentheses give the middle half of paired percentage changes. Warm up twice per build for Hamurabi and
the L1 loops, once for self-generation.

| Workload                     |           Pairs |                               Basic |                                Full |
| ---------------------------- | --------------: | ----------------------------------: | ----------------------------------: |
| Hamurabi                     |              20 |           +1.55% (-2.47% to +4.77%) |           +2.11% (-1.10% to +3.99%) |
| Stage 2 self-generation      | 8 basic, 4 full |           +1.72% (+1.02% to +3.32%) |           -4.43% (-9.39% to +0.73%) |
| Hamurabi, out-of-line checks |              20 |           +0.75% (-2.19% to +4.64%) |           -2.33% (-4.40% to +1.00%) |
| L1 fixed owner               |              20 | +4.54 ns/store (+69.31% to +71.32%) | +5.21 ns/store (+72.77% to +77.88%) |
| L1 alternating owners        |              20 | +5.16 ns/store (+19.36% to +22.86%) | +5.76 ns/store (+18.91% to +31.40%) |

The ordinary build met the basic median budget on both compiler workloads. Three of the eight self-generation pairs
exceeded 3%. The basic sample combines two blocks of four pairs, each with a separate warmup. The small full sample does
not establish a speedup. The L1 loops isolate deliberately frequent delayed stores. They show why the compiler workload
cannot establish a general percentage bound. Keep ordinary inlining for now. An application using many changing owners
needs separate measurement before making further performance claims.

### Final validation

Unified CI passed `make -C l0 test-extended` and `make -C l1 test-ci` on Linux x86_64, Intel and ARM64 macOS and Windows
UCRT64. The L1 gate included the extended suite, compiler traces and child fixtures. All four platforms passed the
native fixture suites. The production benchmarks and separate Clang/GCC optimization comparisons cover Intel macOS only.

The [work/plans/bug-fixes/attachments/2026-12-28-assignment-review/README.md][review] records the toolchains, coverage
limits and final cross-compiler traces. L1 ADR-0072 records indexed failure order. The shared decisions cover target
selection, allocation identity and ARC replacement. The separate L1 issue with computed rows in nested array literals
also reproduces during initialization and is outside this repair.

## Reproducing validation

Run valid programs in full, basic and unchecked modes. Exercise invalid lifetime cases only where the mode promises
detection. Compare generated C and observable results under supported GCC and Clang at `-O0` and `-O2`. Inspect
sequencing and lifetime without requiring a particular temporary name or helper. Distinguish compiler traces from
generated-program traces.

Keep named failures in the native fixture directories' `failures.toml` and run each in an isolated process. The runner
checks the abort status and panic text. For competing failures, capture flushed event markers on a separate channel and
check their exact order and absence of later effects. Assert the first failure category and the source file and line of
the failing access independently of allocation and release locations. Include two sites with the same panic category so
a failure at the wrong site cannot pass.

Run `typing_conversions_ok` explicitly in all runtime modes. The default L1 sample omits it. The full native suite in
`test-ci` exercises its runtime assertions.

Run the focused checks from the owning level. The hosted L1 gate adds CI-only cases to extended validation.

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
make test-ci
```

[arc]: ../../../../docs/decisions/0002-arc-ownership-model.md
[baseline]: ../attachments/2026-12-28-assignment-baselines/README.md
[catalog]: ../../../../docs/specs/compiler/diagnostic-code-catalog.md
[checks]: ../../../../docs/decisions/0010-checked-runtime-pointer-access-validation.md
[companion]: 2026-12-27-shared-assignment-targets-and-borrowed-arc-noref.md
[experiment]: ../attachments/2026-12-28-assignment-experiments/README.md
[grammar]: ../../../../l1/docs/reference/grammar.md
[order]: ../../../../docs/decisions/0031-expression-evaluation-order.md
[own0]: ../../../../l0/docs/reference/ownership.md
[own1]: ../../../../l1/docs/reference/ownership.md
[pairs]: ../attachments/2026-12-28-assignment-experiments/production-pairs.csv
[prior]: 2026-12-15-shared-expression-evaluation-order-noref.md
[review]: ../attachments/2026-12-28-assignment-review/README.md
[safety]: ../../features/2026-12-17-shared-language-safety-model-noref.md
