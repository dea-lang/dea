# Bug Fix Plan

## Preserve row selection and contextual C dependencies

- Date: 2026-12-30
- Status: Completed
- Title: Preserve row access order, recursive callback declarations, variadic packs and initializer ownership
- Kind: Bug Fix
- Severity: High
- Subsystem: Indexed access, Assignment, cleanup resolution, module initialization, generated types and C emission
- Modules:
  - `l1/compiler/src/backend/lower.l0`, `l1/compiler/src/backend/output.l0`, `l1/compiler/src/backend/state.l0`,
    `l1/compiler/src/backend/types.l0`
  - `l1/compiler/src/c_emitter/wrappers.l0`, `l1/compiler/src/c_emitter/declarations.l0`
  - `l1/compiler/src/types.l0`, `l1/compiler/src/signatures/cycles.l0`
- Test modules:
  - `l1/compiler/tests/row_dependency_composition_test.py`
  - `l1/compiler/tests/runtime_pointer_validation_test.py`, `l1/compiler/tests/backend_test.l0`
  - `l1/compiler/tests/c_emitter_test.l0`, `l1/compiler/tests/wrapper_emitter_test.l0`
  - `l1/compiler/tests/slice_trace_test.l0`, `l1/compiler/tests/l1c_arc_trace_regression_test.py`
  - `l1/compiler/tests/signatures_test.l0`, `l1/compiler/tests/l1c_toplet_test.py`,
    `l1/compiler/tests/l1c_compile_only_test.py`, `l1/compiler/tests/l1c_build_run_multi_cu_test.py`,
    `l1/compiler/tests/l1c_generated_c_identity_test.py`
  - `l1/compiler/tests/fixtures/typing/`, `l1/compiler/tests/fixtures/driver/`, `l1/compiler/tests/fixtures/interface/`
- Related:
  - [work/plans/bug-fixes/closed/2026-12-30-shared-array-trials-row-slices-loop-exits-and-query-order-noref.md][previous]
  - [l1/work/plans/bug-fixes/closed/2026-12-15-composite-type-declaration-ordering-noref.md][ordering]
  - [l1/docs/decisions/0072-indexed-access-failure-order.md][access]
  - [l1/docs/decisions/0011-fixed-size-array-policy.md][arrays]
  - [l1/docs/decisions/0015-slice-types-and-intrinsics.md][slices]
  - [l1/docs/decisions/0017-l1-variadic-functions.md][variadics]
  - [l1/docs/decisions/0020-per-module-backend-and-lifecycle-abi.md][lifecycle]
  - [l1/docs/decisions/0069-module-binding-availability.md][availability]
  - [docs/decisions/0002-arc-ownership-model.md][arc]
  - [docs/decisions/0036-shared-flow-facts-and-cleanup-composition.md][flow]
- Repro: Check, generate and run witnesses A to D. The permanent regressions also cover array-mediated cycles.

## Summary

The compiler now preserves intermediate row selection, emits recursive callback declarations in a valid order and
registers each emitted variadic pack during lowering. Every deferred initializer has a temporary ownership scope. These
rules share existing storage, typing and cleanup decisions across their consumers.

The row storage repair introduced two regressions. A raw row could remain an unevaluated C expression while its next
index executed, losing the original backing identity and changing failure order. Recursive callbacks accepting arrays of
row slices could require nominal layouts before those layouts were available. Both are supported combinations. The
review also reproduced an older failure to collect a variadic pack used only by an early cleanup prefix.

Severity was High because checked nested reads and stores could accept a changed backing identity, and valid APIs could
fail native compilation. The repair belongs to L1. L0 supplies its bootstrap compiler, while L2 catch-up remains outside
this plan.

## In scope

Each rule has one shared implementation. Passing controls preserve existing behavior while the failing witnesses and
combined cases check composition. Borrowing, copying, declaration and ownership remain distinct operations.

| Rule                           | Consumers                                | Keep separate                              |
| ------------------------------ | ---------------------------------------- | ------------------------------------------ |
| A. Finish selection            | Reads, writes, views and row loads       | Borrowing, copying and replacing           |
| B. Request a name or layout    | Fields, payloads, wrappers and callbacks | By-value containment and C declarations    |
| C. Register a constructed pack | Direct and indirect calls in any context | Call resolution, declaration and ownership |
| D. Scope temporary owners      | Every deferred top-level initializer     | Temporary cleanup and global finalization  |

## ADR Impact

- Decision: Complete a row selection and capture recognized backing before evaluating its next index.
  - Scope: L1
  - Disposition: Covered by ADR
  - ADR: `l1/docs/decisions/0072-indexed-access-failure-order.md`
  - Rationale: This restores the existing indexed access contract for raw rows, including nested reads and Assignment.
- Decision: Follow fixed arrays when identifying a nominal type embedded by value.
  - Scope: L1
  - Disposition: Covered by ADR
  - ADR: `l1/docs/decisions/0011-fixed-size-array-policy.md`
  - Rationale: Fixed arrays store their elements by value. Cycle detection and nominal ordering need the same answer.
- Decision: Propagate C declaration requirements separately from semantic containment and storage representation.
  - Scope: L1
  - Disposition: New ADR
  - ADR: `l1/docs/decisions/0073-c-declaration-requirements.md`
  - Rationale: Name availability, complete storage and deferred completion form a durable contract for nominal,
    synthesized and callable types. The ADR records that contract and its relationship to row descriptors.
- Decision: Register an ordinary pack's type when lowering constructs the pack for an emitted call.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0017-l1-variadic-functions.md`
  - Rationale: One decision covers direct and indirect calls in every cleanup prefix. The module needs one declaration
    per distinct type while each call retains its own runtime ownership.
- Decision: Give each deferred module initializer its own temporary ownership scope.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0020-per-module-backend-and-lifecycle-abi.md`
  - Rationale: Specify when temporary owners end within `I4init` and which owners survive for `I4fini`. The external
    lifecycle ABI and startup availability rules remain unchanged.

## Findings and witnesses

The baseline reproduced A to D on macOS x86-64 with Apple Clang 17.0.0. Array-mediated cycles also passed checking
incorrectly. The descriptions below record behavior before repair. Permanent tests use private temporary directories.

### A. Nested row selection loses backing identity

Save this module as `row_identity.l1`. Supply `foreign_value` from a C object that declares the matching tagged array
wrapper, with one raw `int32_t[1][1] data` field initialized to `7`, and returns a pointer to that wrapper.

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

### D. Deferred initialization lacks a temporary scope

Source inspection found that `be_emit_module_lifecycle_functions` lowers deferred initializers without creating a scope.
Ordinary packs require one (`ICE-1313`). Managed row construction can try to register an owner even earlier in
`be_finalize_initializer`. Registering the C type alone cannot supply that owner. The baseline reproduced `ICE-1313` for
the scalar witness and an absent-scope failure for managed row construction.

```dea
module startup_pack;
func count(xs: int...) -> int { return len(xs); }
let n: int = count(1, 2);
func main() -> int { return n - 2; }
```

Expect a successful check, native build and zero exit status. Use the same call in a function as a control.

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

**Shared implementation.** `analysis_storage_root` identifies the source location. `be_location_type` names its actual C
storage and preserves the declared object's const qualification. `be_capture_location` completes the projection for
indexed reads, writes, views and Assignment. Value loads consume the completed selection through conversion lowering. A
raw row uses its actual dimensions, even in a module with no slice typedef. A genuine temporary keeps its enclosing
owner. Use `be_preserves_backing` only to omit redundant lifetime tracking. Even a constant next index can fail bounds,
so it cannot postpone a preceding pointer check.

For `rows[0][renew(p)]`, finish the check for `rows[0]` and save its typed address before emitting `renew(p)`. Carry the
same pending access evidence through inline projections. Loading a stored descriptor starts a new selection. An index
that only changes an element in the live row must expose the new element to the read. An earlier by-value copy must
still contain the old element. This pair catches a repair that silently copies the selected row.

### Names, layouts and completion

Represent each dependency's C requirement explicitly. A pointer to a tagged descriptor can need its name, while an array
of descriptors needs the descriptor layout. A raw row typedef requires its ultimate element layout. A function pointer
declaration can name incomplete tagged aggregate parameters. Propagate these requirements through each constructor and
defer legal completion until its prerequisites are available.

Use the existing collection and declaration machinery for nominal types, arrays, nullable wrappers, slices and
callables. Forward declarations, active traversal and completed definitions remain distinct states. A legal recursive
callback must not be diagnosed as a by-value cycle. Genuine recursive storage remains invalid. Preserve tags, guards,
LBI names, descriptor fields, raw dimensions, calling conventions and cross-unit type compatibility.

**Shared implementation.** `type_storage_nominal` supplies signature cycle detection and nominal ordering. The old
signature query skipped fixed arrays. `struct Node { children: Node[1]; }` now fails with `SIG-0040` before C emission.
Arrays and value optionals contain their elements. Pointers, slices and callables stop that walk. Keep slice escape and
opaque visibility checks independent.

For B, a name request can stop at the tagged outer array without inspecting its descendants. One valid order is to
declare the array name, define `Visit`, complete `Node`, declare the raw row, then complete the descriptor and outer
array. A callable typedef or anonymous wrapper still needs its own definition to supply a name. Test the required
precedence and unique definitions without prescribing the order of unrelated declarations.

Audit existing generated C assertions that require a full definition before a prototype. Where a forward declaration
suffices, check that the name precedes the prototype and the layout precedes storage use. Keep exact representation,
tag, guard and ABI checks. Preserve rejection of prohibited slice results and nullable or pointer storage.

### Register pack types during lowering

Resolve a call once in its semantic context, including the cleanup owner and completed prefix. In witness C, `run(null)`
calls the module `sink` with two rows and needs one pack type. `run(1)` calls the local binding of `other` and needs no
pack. Emit the type once for the module. Construct and clean up the pack only on the short path. Reachable prefix
discovery remains independent of metadata presence.

**One decision per emitted call.** Analysis supplies the selected binding, signature and operand uses. In
`be_emit_positional_call_args`, pass the same `pack_ty` used for construction to `cem_collect_wrappers_from_type` after
the empty and spread cases have returned. Direct and indirect calls share this path. Remove
`be_prepare_variadic_pack_wrappers`. No second syntax walk or pack metadata table is needed.

**One declaration per C type per module.** The collector keeps its own copy of the type and deduplicates by canonical C
name. A reused declaration never shares the pack's contents or ARC owner across calls. A failed trial, type-only operand
or omitted call cannot request a pack. Keep variadic and fixed-slice signatures distinct in analysis and LBI even where
their C parameter types coincide.

**Emit the module once.** Preserve the public output order in `be_generate_output` while allowing lowering to finish
before the last wrapper declarations are written.

1. Select the module and its required layouts. Share the value inclusion rule used by `be_target_includes_value_key` and
   `cem_module_target_includes_value_key`, preserving the emitter's untargeted test mode. Prepare wrappers once.
2. Emit the header, forward declarations and nominal definitions. The header initializes trace settings. Ensure that
   types used by imported packs already have the required visible layouts from consumed signatures.
3. Use a separate line buffer with the same emitter for bindings, prototypes, lifecycle functions, function bodies and
   the entry bridge. Lower in the existing order with one temporary counter and the active line directives.
4. Emit the remaining wrappers in deterministic dependency order before appending the buffered lines once. Retain the
   existing declaration state throughout. Release the extra buffer and check identical generated C across CLI modes with
   matching settings.

### Deferred initializers

**One temporary scope per deferred initializer.** In `be_emit_deferred_top_level_let_assignment`, push the ordinary
backend scope before lowering any operand. Evaluate once, secure the incoming value, release the current occupant and
install the result. Clean up the remaining temporary owners in reverse order and pop the scope before starting the next
initializer. Never register the global or a transferred owner for temporary cleanup.

Preserve `LetDecl.is_deferred`, direct C initializers, source order and startup diagnostics. Nested condition scopes
still clean up on their own edges. A skipped operand creates no runtime owner. The new scope supplies neither a function
return target nor extra lifetime for borrowed data.

Test a prior initializer that writes a heap string to a pending global. Let the global's own initializer call a function
that returns an element from a pack of two dynamically built string rows. Check generated C and ARC traces.

| Point                           | Expected behavior                                                            |
| ------------------------------- | ---------------------------------------------------------------------------- |
| Before the global's initializer | A premature read still fails with `TYP-0055` in a separate negative control. |
| During replacement              | Secure the result before releasing the previous occupant.                    |
| Before the next initializer     | Store the result and release the temporary pack once.                        |
| Next initializer and `main`     | Both read the retained string.                                               |
| Module finalization             | Release the stored owner once.                                               |

## Implementation and regression coverage

Each repair shares one decision across its consumers. Location capture retains the original storage. C emission uses
explicit name and layout requests. Each deferred initializer has an ordinary temporary scope. Call lowering registers
packs with the same type it uses to construct them, and one buffered module body follows the collected declarations. The
ordinary call scan was removed. Backend and emitter collection use the same module inclusion rule.

Expected event sequences and destinations are independent of compiler helpers. Runtime tests assert the first failure
and skipped effects. Normally completing ownership cases require zero trace errors and no leaked objects or strings.

| Area                       | Permanent coverage                                                                                                                                 |
| -------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| Access selection           | 96 checked combinations across read/store, fixed/slice rows, raw/view forms and six index outcomes.                                                |
| Additional access controls | Twelve initially stale cases, sixteen unchecked cases, and a standalone matrix with three unequal dimensions and wide indices.                     |
| C declarations             | Twelve struct/enum, declaration-order and enclosing-array combinations, plus aliases, nullable elements and pointer recursion.                     |
| Value cycles               | Eight rejected struct/enum cases through direct fields, arrays and optionals.                                                                      |
| Const storage              | Local and imported constant matrices, embedded array fields and mutable locals shadowing constants.                                                |
| Cleanup packs              | Eight scalar/managed, direct/indirect and propagation/header-return combinations, each executing both prefixes.                                    |
| Context identity           | One call needs packs of widths three and two in different prefixes. Type-only and unreachable uses have distinct excluded widths.                  |
| Initializer ownership      | Scalar packs, managed row transfer, nested ordinary calls, temporary slice backing, aggregate field extraction and short-circuit operands.         |
| Returned row ownership     | Six array/slice cases preserve a pending row through replacement or return a replacement row or an earlier snapshot from cleanup.                  |
| Combined behavior          | Six replacement exits from loop bodies/updates, reversed named arguments around a propagating pack call, and one startup program combining A to D. |
| Module boundaries          | The same client executes with source and interface providers. Provider-only packs stay out of client C.                                            |
| Generated C                | Repeated generation and retained C agree across generation, compile, build and run with all six existing codegen settings.                         |

The constant-matrix control exposed qualifier loss during address capture. Preserving qualification in the shared
storage-type helper fixes both raw rows and embedded array fields. Copying a row still constructs a mutable value. A
local that shadows the constant retains writable storage.

Existing shape-work bounds, trial isolation, type-only read suppression, named argument order, row ownership,
empty/spread variadics and cleanup liveness controls remain in the broad suite. The strict mismatched-row-pointer
control remains rejected by both Clang and GCC.

## Verification and completion

Verification used macOS x86-64, GNU Make 4.4.1 at `/opt/local/bin/gmake`, and Apple Clang 17.0.0 at `/usr/bin/clang`.
`L0_CC`, `L1_CC` and `L1_RUNTIME_CC` explicitly selected Clang. L0 Stage 2 was prepared with `gmake use-dev-stage2` in
`l0/` and selected through an absolute `L1_BOOTSTRAP_L0C`. L1 was rebuilt after production changes. GCC 15.3.0 at
`/opt/local/bin/gcc-mp-15` also compiled and executed the focused generated L1 programs against the matching runtime
headers and developer archives. No native Windows or Linux results are claimed.

From `l1/`, the final validation included the following commands.

```sh
gmake test-extended NATIVE_FIXTURE_ARGS=--full
../.venv/bin/python compiler/scripts/run_tests.py l1c_arc_trace_regression_test
L1_TRACE_TEST_JOBS=2 ../.venv/bin/python compiler/scripts/run_trace_tests.py backend_test slice_lifetimes_test slice_trace_test
../.venv/bin/python compiler/tests/row_dependency_composition_test.py
```

- The extended gate passed 114 docgen checks, 106 normal compiler cases, all 235 native fixtures (90 compiled and 145
  rejected), the 500-case cleanup matrix, four examples, six Docker/Wine runner checks, 53 tooling checks with 72
  subtests, and 289 productization checks. Fourteen productization cases were skipped under the existing policy.
- The complete ARC regression runner passed. Final backend, slice lifetime and slice trace checks reported no errors,
  leaked objects or leaked strings.
- Reused the completed `c_emitter_test`, `wrapper_emitter_test` and `signatures_test` trace cases from the focused
  `run_trace_tests.py backend_test c_emitter_test wrapper_emitter_test signatures_test slice_trace_test` gate. Their
  source, imported implementations, fixtures and L0 toolchain were unchanged after those checks.
- Reused the completed `expr_types_test` trace case from the selection
  `run_trace_tests.py expr_types_test backend_test slice_lifetimes_test slice_trace_test`. The subsequent changes were
  confined to lowering and its tests, outside that checker's imported implementation and fixtures.
- Clang and GCC passed the composition matrix, including the six returned-row cleanup cases, and the targeted
  source/interface callback checks with `-std=c99 -Werror=incompatible-pointer-types`. Both rejected the intentionally
  mismatched row-pointer control.
- The access matrix passed with both hosts, including the final foreign provider with a matching C wrapper declaration.
  Expected runtime aborts were checked separately from normally completing ownership cases.
- Existing working C controls remained byte-identical across output buffering. The generated-C identity regression
  passed for generation, compile, build and run with default, line-directive, ARC, memory, basic and unchecked settings.

No diagnostic codes were introduced or reassigned. The checks retain `TYP-0744`, `TYP-0360`, `TYP-0810`, `TYP-0814`,
`TYP-0818`, `TYP-0055` and `SIG-0040`. The shared diagnostic catalog remains unchanged. The backend and ownership
references, variadic ADR, lifecycle ADR and declaration ADR record the final contracts.

## Non-goals

No new syntax, C ABI, runtime allocation model, lifetime extension, broader Boolean or return proofs, named variadics,
general analysis cache, L0 changes, L2 implementation, release work or remote operations.

[access]: ../../../../docs/decisions/0072-indexed-access-failure-order.md
[arc]: ../../../../../docs/decisions/0002-arc-ownership-model.md
[arrays]: ../../../../docs/decisions/0011-fixed-size-array-policy.md
[availability]: ../../../../docs/decisions/0069-module-binding-availability.md
[flow]: ../../../../../docs/decisions/0036-shared-flow-facts-and-cleanup-composition.md
[lifecycle]: ../../../../docs/decisions/0020-per-module-backend-and-lifecycle-abi.md
[ordering]: 2026-12-15-composite-type-declaration-ordering-noref.md
[previous]: ../../../../../work/plans/bug-fixes/closed/2026-12-30-shared-array-trials-row-slices-loop-exits-and-query-order-noref.md
[slices]: ../../../../docs/decisions/0015-slice-types-and-intrinsics.md
[variadics]: ../../../../docs/decisions/0017-l1-variadic-functions.md
