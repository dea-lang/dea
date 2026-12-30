# Bug Fix Plan

## Preserve row selection and contextual C dependencies

- Date: 2026-12-30
- Status: Draft
- Title: Preserve nested row access order, recursive callback declarations and variadic packs in cleanup prefixes
- Kind: Bug Fix
- Severity: High
- Subsystem: Indexed access, Assignment, cleanup resolution, generated type dependencies and C emission
- Modules:
  - `l1/compiler/src/backend/lower.l0`, `l1/compiler/src/backend/expr.l0`, `l1/compiler/src/backend/types.l0`
  - `l1/compiler/src/c_emitter/wrappers.l0`, `l1/compiler/src/c_emitter/types.l0`,
    `l1/compiler/src/c_emitter/declarations.l0`
  - `l1/compiler/src/sem_context.l0`, `l1/compiler/src/expr_types/expr.l0`, `l1/compiler/src/expr_types/stmt.l0`
- Test modules:
  - `l1/compiler/tests/runtime_pointer_validation_test.py`, `l1/compiler/tests/backend_test.l0`
  - `l1/compiler/tests/c_emitter_test.l0`, `l1/compiler/tests/wrapper_emitter_test.l0`
  - `l1/compiler/tests/slice_trace_test.l0`, `l1/compiler/tests/l1c_arc_trace_regression_test.py`
  - `l1/compiler/tests/l1c_build_run_multi_cu_test.py`, `l1/compiler/tests/fixtures/typing/`,
    `l1/compiler/tests/fixtures/driver/`
- Related:
  - [work/plans/bug-fixes/closed/2026-12-30-shared-array-trials-row-slices-loop-exits-and-query-order-noref.md][previous]
  - [l1/work/plans/bug-fixes/closed/2026-12-15-composite-type-declaration-ordering-noref.md][ordering]
  - [l1/docs/decisions/0072-indexed-access-failure-order.md][access]
  - [l1/docs/decisions/0015-slice-types-and-intrinsics.md][slices]
  - [l1/docs/decisions/0017-l1-variadic-functions.md][variadics]
  - [docs/decisions/0036-shared-flow-facts-and-cleanup-composition.md][flow]
- Repro: Check, generate and run the three source modules below with a freshly built L1 compiler.

## Summary

The row storage repair introduced two regressions. A raw row can remain an unevaluated C expression while its next index
executes, losing the original backing identity and changing failure order. Recursive callbacks accepting arrays of row
slices can require nominal layouts before those layouts are available. Both are supported combinations. The review also
reproduced an older failure to collect a variadic pack used only by an early cleanup prefix.

Severity is High because checked nested reads and stores can accept a changed backing identity, and valid APIs can fail
native compilation. The repair belongs to L1. L0 supplies its bootstrap compiler, while L2 catch-up remains outside this
plan. No implementation is included in this planning change.

## ADR Impact

- Decision: Complete a row selection and capture recognized backing before evaluating its next index.
  - Scope: L1
  - Disposition: Covered by ADR
  - ADR: `l1/docs/decisions/0072-indexed-access-failure-order.md`
  - Rationale: This restores the existing indexed access contract for raw rows, including nested reads and Assignment.
- Decision: Propagate C declaration requirements separately from semantic containment and storage representation.
  - Scope: L1
  - Disposition: New ADR
  - ADR: `l1/docs/decisions/`
  - Rationale: Name availability, complete storage and deferred completion form a durable contract for nominal,
    synthesized and callable types. Record that contract and its relationship to row descriptors when closing the plan.
- Decision: Collect variadic pack requirements from every selected call context that lowering can emit.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0017-l1-variadic-functions.md`
  - Rationale: Extend the existing caller-owned pack contract to contextual dependency collection and partial cleanup.

## Findings and witnesses

The review used macOS x86-64, Apple Clang 17.0.0 and GCC 15.3.0. The witnesses describe observed behavior, without
claiming verification of the proposed repairs. Keep permanent tests independent of the temporary review files.

### A. Nested row selection loses backing identity

Save this module as `row_identity.l1`. Supply `foreign_value` from a C object containing a static `int32_t[1][1]`
initialized to `7`, returned as `void *`.

```dea
module row_identity;
import sys.memory;
unsafe extern func foreign_value() -> int[1][1]*;
unsafe func renew(p: int[1][1]*) -> int {
    rt_unregister_foreign(p as void*);
    rt_register_foreign(p as void*, sizeof(int[1][1]), false);
    return 0;
}
unsafe func exercise() -> int {
    let p = foreign_value();
    rt_register_foreign(p as void*, sizeof(int[1][1]), false);
    let rows = slice(*p);
    let value = rows[0][renew(p)];
    rt_unregister_foreign(p as void*);
    return value - 7;
}
func main() -> int { return exercise(); }
```

The program returns zero in full and basic checked modes. Replacing the read with `rows[0][renew(p)] = 9` also permits
the store. Both should report `assignment backing changed`. Changing the base to `slice(rows[0])` reports that error.
The registration replacement is deterministic and requires no allocator address reuse.

Two companion witnesses isolate failure order. If the second index drops the heap backing and returns an out-of-range
value, the compiler reports bounds first. If backing is already stale on entry and the second index propagates absence,
the program can return absence without validating the intermediate row. The original row must be selected and checked
before either index effect. The review confirmed the earlier eager capture in predecessor-generated C. Executing that C
required allowing its separately known incompatible row-pointer warning, so it is supporting evidence for sequencing.

`be_raw_array_row` now recognizes a slice element as raw storage. `be_emit_index` skips the intermediate address
temporary on that path. The eventual pointer check remains embedded in the final C expression, while preparation for the
next index and its propagation or bounds branches is emitted earlier.

### B. A callback requires an incomplete nominal layout

```dea
module callback_cycle;
type Visit = func(Node[1][][1]) -> int;
struct Node { visit: Visit; }
func main() -> int { return 0; }
```

Checking succeeds. Clang and GCC reject generated C because `Node[1]` and the raw row typedef precede the definition of
`Node`. The predecessor compiles and runs the module. A callback taking `Node[1][]` alone remains a passing control. The
extra array of descriptors exposes the missing composition rule.

`cem_emit_type_dependency` requests a complete array element for a row descriptor. An enclosing array then forces that
request through a callable signature during emission of the nominal field. The generated definitions need a valid
completion order across the callable and descriptor boundaries.

### C. An early cleanup prefix needs an uncollected pack

```dea
module prefix_pack;
let seen = 0;
func sink(xs: int[1]...) { seen = len(xs); }
func other(x: int[1], y: int[1]) { seen = 5; }
func run(gate: int?) -> int? {
    let a: int[1] = [1];
    with (let g = 1 => sink(a, a), gate? => let sink = other) {}
    return 0;
}
func main() -> int {
    if (run(null) != null || seen != 2) return 1;
    if (run(1) == null || seen != 5) return 2;
    return 0;
}
```

Checking succeeds with the expected shadowing warning. Native compilation fails because the generated two-row pack type
is undeclared. Adding an unrelated array of that type allows compilation. Both the current compiler and its predecessor
have this defect, including a scalar-element variant.

`be_prepare_variadic_pack_wrappers` visits calls using ordinary expression metadata. The complete cleanup sees the
nonvariadic local `sink`. The earlier prefix resolves the same syntax to the module variadic function and needs a pack.
Dependency collection must consume the interpretations that emission can actually select.

## Composable contracts

### Storage selection and value construction

A projection selects an existing location. Finish each intermediate access once before evaluating its next selector.
Carry the selected raw storage type, dimensions, alignment and recognized backing evidence through that sequence.
Capturing a raw row address preserves aliasing. Construct an owning wrapper only when a value copy is required.

Preserve the indexed access order in [l1/docs/decisions/0072-indexed-access-failure-order.md][access]. A live selected
base followed by a propagating index skips final revalidation and the RHS. An already invalid intermediate base fails
before that index runs. A completed index that changes recognized backing fails before final bounds or offset checks.
Assignment retains the selected slot through RHS evaluation, acquires incoming ARC owners before releasing occupants,
and revalidates before the store. Descriptor rebinding cannot redirect an established selection.

### Names, layouts and completion

Represent each dependency's C requirement explicitly. A pointer to a tagged descriptor can need its name, while an array
of descriptors needs the descriptor layout. A raw row typedef requires its ultimate element layout. A function pointer
declaration can name incomplete tagged aggregate parameters. Propagate these requirements through each constructor and
defer legal completion until its prerequisites are available.

Use the existing collection and declaration machinery for nominal types, arrays, nullable wrappers, slices and
callables. Forward declarations, active traversal and completed definitions remain distinct states. A legal recursive
callback must not be diagnosed as a by-value cycle. Genuine recursive storage remains invalid. Preserve tags, guards,
LBI names, descriptor fields, raw dimensions, calling conventions and cross-unit type compatibility.

### Selected call facts and emitted requirements

Resolve a call in its semantic context once. Record its callee signature and required ordinary pack type, if any, with
the selected expression facts. Include the cleanup owner and completed prefix in identity. Later dependency collection
and lowering must agree on those facts. Reachable prefix discovery remains independent of metadata presence.

Trials own private decisions and cannot publish pack requirements to the enclosing analysis. A selected type-only query
can retain typing facts while emitting no call or pack. A complete prefix cannot overwrite an earlier prefix's
signature. Deduplicate identical C types by canonical identity after collecting the contextual requirements. Keep
collection local to the emitted module and use imported signatures and available layouts for its dependencies. Preserve
written argument order, named argument placement, propagation and per-path ARC cleanup.

## Implementation sequence and gates

1. **Establish the baseline.** Rebuild the bootstrap and L1 launcher. Add focused failing tests for A, B and C beside
   their existing passing controls. Check typing, generated C and runtime behavior separately. Pin the expected
   shadowing warning and existing negative diagnostic codes. Do not repair by adding an incidental pack variable,
   copying a borrowed row, casting raw rows to wrappers, relaxing C diagnostics or rejecting the callback type.
2. **Repair row selection.** Stabilize checked intermediate raw addresses using their actual storage types. Reuse the
   existing pending access evidence through nested projections. Gate on the pointer validation test and backend tests,
   including raw/view controls, failed propagation, replaced backing and Assignment. Run the backend and slice traces
   before proceeding.
3. **Repair declaration dependencies.** Implement and document the name/layout/completion rules in the existing type
   traversal. Gate on emitter, wrapper, backend and signature tests. Compile B and the existing composite ordering
   controls as strict C99 with both supported hosts. Verify a source provider and an interface-backed consumer in
   separate translation units. Repeat A's focused gate and affected traces.
4. **Repair contextual pack collection.** Publish selected requirements at the existing semantic commit boundary and
   collect every emittable cleanup prefix. Gate on C with both gate outcomes, direct and indirect variadics, scalar and
   managed rows, and nested constructor trials. Run checker, backend, startup, multi-unit, slice and ARC regression
   checks. Repeat B's host gate and A's pointer checks.
5. **Integrate and close.** Run the generated combinations below and the final L1 extended gate. Reuse passing checks
   whose inputs remain unchanged. Update the backend and ownership references and the variadic design notes. Complete
   the ADR records, create and index the L1 declaration-dependency ADR, move this plan to `closed/` and update its
   roadmap entry only after the verification evidence is recorded.

## Regression combinations

Keep the expected event order and destinations in small tables independent of compiler helpers. Assert generated case
names, counts and individual selection. Use the existing native test harnesses and private temporary directories.
Runtime failures belong in the pointer validation harness, with their expected failure message and skipped effects.

- **Access sequencing.** Cross read or store, fixed-array or slice row, six index outcomes and full or basic mode (48
  combinations). Outcomes are stable success, retired backing, same-address replacement, replacement plus an
  out-of-range result, absence, and replacement followed by absence. Run each through the raw row and equivalent
  explicit subview. Replacement followed by absence skips final access. Add initially stale backing plus absence, a
  third dimension, non-unit offsets, wide indices, effect counters and descriptor rebinding. Unchecked controls use live
  backing to verify source order and bounds without asserting checked backing identity.
- **Declaration composition.** Cross struct or enum, both declaration orders, and callback parameters consisting of a
  row slice or one or two enclosing array dimensions (12 programs). Include a callback field or payload referencing its
  enclosing nominal. Exercise aliases, nullable nominal elements, direct row callbacks, pointer-frontier recursion and
  rejected genuine by-value cycles. Compile retained per-module C and consumers of generated headers.
- **Cleanup packs.** Cross scalar or ARC row elements, propagation or an explicit early header return, and direct or
  indirect variadics in the short prefix (eight programs). Exercise the short and complete paths of each program. Add
  omitted and spread tails, different pack lengths, an unreachable prefix and a selected call inside a nested array
  constructor. Compare evaluated slice length with fixed-array `len` and `sizeof`. Only the evaluated query executes the
  callee and acquires the pack. Ensure requirements cannot depend on an unrelated declaration.
- **Combined controls.** Put the pack call in cleanup reached from a loop body and from an update, with replacement
  break, continue and return. Pass projected rows through reversed heterogeneous named arguments to an ordinary function
  around the variadic call. Propagation must skip later arguments and release earlier owners exactly once. Preserve the
  existing linear shape-work bounds, type-only read suppression and failed-trial isolation tests.

Every normally completing ownership control must report zero trace errors and no leaked objects or strings. Assert the
first failure and skipped effects separately for expected runtime aborts. Keep rejected cases isolated and positive
process exit codes within the native runner's existing batch bound.

## Verification commands

Use GNU Make and explicit supported `L0_CC`, `L1_CC` and `L1_RUNTIME_CC` selections. Record executable paths and
versions. Prepare L0 Stage 2 as a build prerequisite, export its absolute path as `L1_BOOTSTRAP_L0C`, and rebuild L1
after each production change. Commands below run from `l1/`. On macOS use `gmake` for `make`.

```sh
make build
make test-compiler TESTS="runtime_pointer_validation_test backend_test"
make test-compiler TESTS="c_emitter_test wrapper_emitter_test signatures_test"
make test-compiler TESTS="expr_types_test array_test slice_lifetimes_test l1c_toplet_test"
make test-compiler TESTS="l1c_build_run_multi_cu_test l1c_arc_trace_regression_test"
make test-compiler-trace TESTS="expr_types_test backend_test c_emitter_test wrapper_emitter_test slice_lifetimes_test slice_trace_test"
make test-extended NATIVE_FIXTURE_ARGS=--full
```

For A, compile the small foreign provider with the selected host, pass its object with `--foreign-object` and run both
default and `--check-basic`. Use `--no-managed-stdlib` with the matching explicit development runtime include/library
paths when reproducing outside the normal harness. For B and C, require successful checking, C generation and native
execution. Compile retained C with Clang and GCC using `-std=c99 -Werror=incompatible-pointer-types`; verify that an
intentionally mismatched row-pointer control still fails. Record unavailable host/platform coverage without claiming
native Windows or Linux results from a macOS run.

No diagnostic codes are introduced or reassigned. Preserve `TYP-0744` for named variadic calls, `TYP-0360` for const
views and `TYP-0818` for invalid slice escapes, together with the existing true-cycle diagnostics. The runtime failure
messages above remain runtime diagnostics. Keep [docs/specs/compiler/diagnostic-code-catalog.md][catalog] unchanged.

The planning change requires Markdown formatting, link checks, `git diff --check`, the active and staged ADR impact
checks, and repository pre-commit hooks. Compiler implementation gates run during implementation.

## Non-goals

No new syntax, C ABI, runtime allocation model, lifetime extension, broader Boolean or return proofs, named variadics,
general analysis cache, L0 changes, L2 implementation, release work or remote operations.

[access]: ../../../docs/decisions/0072-indexed-access-failure-order.md
[catalog]: ../../../../docs/specs/compiler/diagnostic-code-catalog.md
[flow]: ../../../../docs/decisions/0036-shared-flow-facts-and-cleanup-composition.md
[ordering]: closed/2026-12-15-composite-type-declaration-ordering-noref.md
[previous]: ../../../../work/plans/bug-fixes/closed/2026-12-30-shared-array-trials-row-slices-loop-exits-and-query-order-noref.md
[slices]: ../../../docs/decisions/0015-slice-types-and-intrinsics.md
[variadics]: ../../../docs/decisions/0017-l1-variadic-functions.md
