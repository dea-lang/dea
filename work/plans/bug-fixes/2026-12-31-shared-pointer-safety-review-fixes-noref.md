# Bug Fix Plan

## Fix raw memory contracts, optional construction and C representation

- Date: 2026-12-31
- Last edited: 2026-12-31
- Status: In Progress
- Title: Fix raw memory contracts, optional ownership and generated C representation gaps
- Kind: Bug Fix
- Severity: Critical
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: Use the review reproductions to define the required behavior and check each affected implementation.
- Porting rule: Preserve shared optional and storage contracts across L0 and L1. Unsafe signature enforcement applies
  only to L1.
- Target status:
  - L0 Stage 1: In Progress
  - L0 Stage 2: In Progress
  - L1 canonical compiler: In Progress
- Subsystem: Library safety contracts, optional ownership, static initialization, C declarations and raw map storage
- Modules:
  - `l0/compiler/stage1_py/l0_expr_types.py`
  - `l0/compiler/stage1_py/l0_backend_lowering.py`, `l0/compiler/stage1_py/l0_backend_convert.py`
  - `l0/compiler/stage1_py/l0_backend_lifetime.py`, `l0/compiler/stage1_py/l0_backend_ordering.py`
  - `l0/compiler/stage1_py/l0_c_types.py`
  - `l0/compiler/shared/l0/stdlib/std/linear_map.l0`
  - `l0/compiler/stage2_l0/src/backend/lowering.l0`, `l0/compiler/stage2_l0/src/backend/convert.l0`
  - `l0/compiler/stage2_l0/src/backend/lifetime.l0`, `l0/compiler/stage2_l0/src/backend/ordering.l0`
  - `l0/compiler/stage2_l0/src/c_emitter/wrappers.l0`
  - `l1/compiler/src/backend/lower.l0`, `l1/compiler/src/backend/coerce.l0`
  - `l1/compiler/src/backend/expr.l0`, `l1/compiler/src/c_emitter/wrappers.l0`
  - `l1/compiler/shared/l1/stdlib/std/string.l1`, `l1/compiler/shared/l1/stdlib/sys/rt.l1`
  - `l1/compiler/shared/l1/stdlib/sys/hash.l1`, `l1/compiler/shared/l1/stdlib/std/linear_map.l1`
- Test modules:
  - `l0/compiler/stage1_py/tests/integration/test_casts.py`
  - `l0/compiler/stage1_py/tests/integration/test_implicit_conversions.py`
  - `l0/compiler/stage1_py/tests/integration/test_toplet.py`
  - `l0/compiler/stage1_py/tests/backend/test_trace_arc.py`
  - `l0/compiler/stage1_py/tests/backend/test_codegen_type_ordering.py`
  - `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`, `l0/tests/fixtures/`
  - `l0/compiler/stage2_l0/tests/backend_test.l0`, `l0/compiler/stage2_l0/tests/c_emitter_test.l0`
  - `l0/compiler/stage2_l0/tests/linear_map_base_test.l0`
  - `l0/compiler/stage2_l0/tests/l0c_stage2_arc_trace_regression_test.py`
  - `l1/compiler/tests/l1c_build_run_multi_cu_test.py`, `l1/compiler/tests/fixtures/`
  - `l1/compiler/tests/hash_runtime_test.py`, `l1/compiler/tests/l1c_arc_trace_regression_test.py`
  - `l0/compiler/stage1_py/tests/integration/test_linear_map.py`
  - `l1/compiler/tests/pointer_safety_runtime_test.py`
  - `l1/compiler/tests/l1c_toplet_test.py`, `l1/compiler/tests/c_emitter_test.l0`
- Related:
  - [work/plans/features/closed/2026-12-19-shared-explicit-raw-pointer-recovery-noref.md][recovery]
  - [work/plans/features/2026-12-17-shared-language-safety-model-noref.md][safety]
  - [l1/work/plans/features/2026-12-31-checked-byte-slice-apis-noref.md][checked-slices]
- Repro: Use the original raw range/map cases and the four outstanding optional ownership, initialization and C
  declaration cases recorded below.

## Summary

Repair the raw memory contracts and all accepted optional construction paths across L0 and L1. The original raw API,
explicit cast, raw map and recovery hint repairs are implemented. The four follow-up compiler defects and six regression
coverage gaps now have implementation and permanent tests. All expanded host gates passed. All three targets remain In
Progress for required native platform verification and final ADR closure.

Severity is Critical because the reviewed failures included double release of heap strings in both L0 stages and silent
conversion of a present `false` into optional absence in L1. Additional accepted programs failed native C compilation
because of wrapper declaration ordering or colliding definition guards. Both the original explicit cast reproductions
and the four follow-up cases now pass focused validation. The follow-up defects also reproduced before the initial
repairs.

The verification record covers the completed implementation on macOS Intel. Native platform gates and final ADR closure
determine completion of the plan.

## Settled scope

The project maintainer selected preservation of the existing raw pointer-and-count APIs with unsafe signatures. Checked
slice companions belong to the separate later
[l1/work/plans/features/2026-12-31-checked-byte-slice-apis-noref.md][checked-slices]. That feature is independent of
closing these fixes.

- Complete the L1 raw range contract audit, update affected declarations and clients, and rebuild compiled consumers.
- Repair accepted optional injection in all three backends, including strings and aggregates with ARC-managed fields.
- Apply ownership rules to implicit construction as well as explicit casts, and preserve tags in L1 static literals,
  aggregate fields and array elements.
- Emit complete L0 wrapper declarations before aggregate storage uses and preserve case-distinct L1 definition guards.
- Align raw linear map headers in both libraries while preserving their byte payload contract and typed specializations.
- Add the missing L0 Stage 1 recovery hint without changing static initializer restrictions or diagnostic codes.
- Add permanent regressions, update the affected contracts and complete the trace-sensitive validation gates.

| Target                | Implementation status                                                        | Outstanding verification                          |
| --------------------- | ---------------------------------------------------------------------------- | ------------------------------------------------- |
| L0 Stage 1            | Implemented implicit ARC retains and complete field/payload wrapper layouts. | Native Linux, macOS ARM and Windows verification. |
| L0 Stage 2            | Implemented implicit ARC retains and complete field/payload wrapper layouts. | Native Linux, macOS ARM and Windows verification. |
| L1 canonical compiler | Implemented recursive static values and case-sensitive wrapper guards.       | Native Linux, macOS ARM and Windows verification. |

## ADR Impact

- Decision: Define the public boundary for library operations that accept an unchecked pointer and byte count.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0010-unsafe-marker-and-raw-pointer-indexing.md`
  - Rationale: The existing unsafe decision owns caller preconditions and safe wrappers that establish local proofs.
- Decision: Preserve existing optional layers when constructing additional outer optional values.
  - Scope: Shared
  - Disposition: Covered by ADR
  - ADR: `docs/decisions/0029-lifted-nullable-numeric-widening.md`
  - Rationale: The decision explicitly preserves ordinary injection when the source type is already nullable.
- Decision: Preserve optional value semantics across direct and deferred module initialization.
  - Scope: Shared
  - Disposition: Covered by ADR
  - ADR: `docs/decisions/0016-top-level-let-inference-and-runtime-initialization-boundaries.md`
  - Rationale: Repairing L1 static values retains the existing direct/deferred boundary and L0 static restrictions.
- Decision: Retain borrowed ARC contents and transfer owned contents during optional construction.
  - Scope: Shared
  - Disposition: Covered by ADR
  - ADR: `docs/decisions/0002-arc-ownership-model.md`
  - Rationale: Changing optional depth must preserve the existing ownership obligations for copies and temporaries.
- Decision: Evaluate each source and its conversion once at the original evaluation site.
  - Scope: Shared
  - Disposition: Covered by ADR
  - ADR: `docs/decisions/0031-expression-evaluation-order.md`
  - Rationale: Construction must preserve ordering, short-circuiting and cleanup across later effects.
- Decision: Preserve L0 optional wrapper and pointer niche representations at aggregate storage uses.
  - Scope: L0
  - Disposition: Covered by ADR
  - ADR: `l0/docs/decisions/0007-nullability-and-casts.md`
  - Rationale: The existing nullable representation contract requires complete wrappers for accepted finite values.
    Repair declaration dependency scheduling while retaining type names and pointer niches.
- Decision: Keep generated L1 definition guards unique for case-distinct source type identities.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0073-c-declaration-requirements.md`
  - Rationale: The declaration policy already requires unique compatible definitions. Record guard identity explicitly
    while preserving LBI names, runtime guards and separately compiled type layouts.
- Decision: Align internal raw map headers while exposing key and value payloads as byte storage.
  - Scope: Shared
  - Disposition: New ADR
  - ADR: `docs/decisions/`
  - Rationale: No indexed decision records the raw container layout boundary or the distinction between header and typed
    payload alignment.
- Decision: Keep implicit recovery diagnostics contextual and require explicit casts.
  - Scope: Shared
  - Disposition: Covered by ADR
  - ADR: `docs/decisions/0033-mutable-pointer-invariance.md`
  - Rationale: Adding a hint restores the established recovery contract without changing conversion legality.

## Review evidence

### Original reproductions

Before the initial repairs, review established the following failures.

- An ordinary L1 call to `bytes_to_s` with a one-byte allocation and a count of 32 compiles. AddressSanitizer reports a
  heap buffer over-read in the runtime copy.
- With `P = int*?`, `Q = P?` and `R = Q?`, native compilation of `let q: Q = null; let r = q as R?;` fails after
  semantic checking accepts the cast. The native backends emit a C struct cast. L0 Stage 1 executes the case.
- With `One = string?`, `Two = One?` and `Three = Two?`, casting a local `One` to `Three` fails native compilation in
  all three compilers. L0 Stage 1 retains using a destination wrapper type that differs from the natural source.
- Creating a raw L1 linear map with one-byte keys and values and inserting two distinct entries reports a misaligned
  pointer access in the default checked runtime on macOS Intel. L0 uses the same unpadded stride calculation.
- L0 Stage 1 reports `TYP-0310` without a cast hint for `let erased: void*? = null; let ptr: int*? = erased;`. The
  native compilers include the hint.

These observations come from focused review checks on macOS Intel with Apple Clang 17. Linux and native Windows
verification remain implementation requirements where platform behavior is relevant.

### Follow-up defects and repairs

Before the follow-up repairs, these four cases passed semantic checking and failed with the initial raw memory and
explicit cast fixes. Each failure also reproduced with compilers rebuilt from the preceding source baseline. L1 passes
the two L0 cases, and both L0 stages pass the case-distinct type test.

1. **L0 implicit nested optional ownership.** With `One = string?`, `Two = One?` and `Three = Two?`, bind
   `let source: One = concat_s("abc", "def"); let copy: Three = source;` in a function. Both stages omit the retain and
   release the same allocation twice at scope exit. Default execution terminates with
   `_rt_free_string: invalid string refcount state: 0`. ARC traces show `action=free` followed by
   `action=panic-invalid-state`. The corresponding `source as Three` cast passes. The owned implicit conversion helpers
   retained an exact match or one added layer. Both stages now retain the natural source before recursive conversion.
2. **L1 static optional initialization.** A module-level
   `struct Holder { inner: bool??; } let stored: Holder = Holder(false);` emits `.inner = false`, making the outer
   optional absent. A program returning 7 on `stored.inner == null` returns 7 instead of 0. The array initializer
   `let stored: bool??[2] = [true, false];` also produces wrong presence states. Direct module bindings such as
   `let stored: string?? = "hi";` and `let stored: bool?? = true;` fail C compilation. Static lowering handles numeric
   injection specially and omitted the corresponding string and Boolean wrappers. Static lowering now constructs all
   added layers around these non-null payloads.
3. **L0 nested wrapper declaration order.** With `P = int*?`, `Q = P?`, `R = Q?` and `struct Holder { inner: R; }`,
   constructing `Holder(source as R)` from a local `P` fails C compilation in both stages with
   `unknown type name 'l0_opt_n_n_p_int'`. Nested optionals of a struct containing a string fail similarly. Dependent
   structs are emitted before the full wrapper chain. Immediate optional emission after a nominal definition does not
   complete the additional wrappers required by its consumers. Both stages now complete the stored wrapper chain before
   opening each struct or enum definition.
4. **L1 case-distinct wrapper guards.** Declare `struct Box { text: string; }` and `struct BOX { text: string; }`, with
   `A = Box?` and `B = BOX?`. Construct both values and cast them to `A?` and `B?`. L1 uppercases both wrapper guards to
   the same spelling, suppresses one typedef and fails C compilation with an unknown optional type name. Guard
   generation lost the case distinction preserved in the generated type names. One type-based guard helper now preserves
   that identity across forward declarations and complete definitions, retaining runtime builtin guards.

### Regression coverage additions

| Gap                     | Permanent coverage                                                                                                                                                                                                       |
| ----------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Implicit ownership      | `implicit_nested` exercises borrowed strings and ARC aggregates at declaration, assignment, argument, return, constructor and heap boundaries, with explicit controls, propagation cleanup and balanced traces.          |
| Aggregate fields        | `nested_layout` stores nested optional pointer and nominal values in struct fields and enum payloads. Stage 1 also checks that each complete wrapper precedes its storage uses and appears once.                         |
| Static initialization   | L1 `static_nested` checks direct strings and both Boolean values, fields, enum payloads and arrays at one and multiple depths, with constant, numeric and absence controls.                                              |
| Interface isolation     | The L1 pointer safety runner excludes bundled sources with an empty system root, validates all unsafe source/interface clients and requires missing-provider errors with an empty interface root.                        |
| Map overflow boundaries | All three compilers test header-size-derived alignment rounding and spare-byte overflow separately in every runtime mode and require the specific map diagnostic.                                                        |
| Stage 1 runtime modes   | `test_nested_optional_runtime_modes` permanently runs the original, implicit and layout fixtures in default, basic and unchecked modes. The full ARC test file checks independent generated-program allocation balances. |

Case-distinct guard tests now cover C-emitter forward declarations, definitions, idempotent requests, native
optional/array/slice values and interface-only separate compilation. The map boundary probes already reject correctly.
Interface-only checks with source roots unavailable already preserve `TYP-0780` and `TYP-0782`. The original interface
runner could produce the same diagnostic results with an empty interface directory through source fallback, so the
runner now excludes bundled source roots explicitly and checks missing-provider controls.

## Implementation and bounded raw range audit

- L1 now marks the three missing raw range APIs unsafe. Existing wrappers already had narrow unsafe blocks, so no
  additional call-site escape was needed. Source regressions cover direct calls, callbacks and plain/unsafe function
  type mismatch. The compiler build regenerated all 37 bundled semantic interfaces. Independent isolated interface
  checks pass, and the permanent runner now excludes source fallback for positive and negative interface clients.
- Explicit optional injection uses the complete natural source type and recursive conversion helpers. Ownership
  classification recognizes construction across multiple new layers. Shared fixtures cover explicit casts in the listed
  value/flow contexts. Both L0 owned conversion helpers now retain the natural source before recursive implicit
  conversion. Both emitters complete the entire stored optional chain before struct fields and enum payloads. L1
  recursively wraps static strings and Booleans and uses one case-sensitive guard helper across declarations and
  definitions, preserving immediate builtin runtime guards.
- Raw maps align each stride to `sizeof(LinearMapEntryBase)`, check payload additions, rounding and capacity products,
  and copy the recorded stride on removal. An addressable spare byte handles zero-length values even at an exact
  alignment boundary. Growth uses checked capacity/allocation products. Typed layouts remain separate.
- Stage 1 adds the established hint only to implicit recovery mismatches. Negative controls retain unrelated mismatch
  wording and the independent static-initializer restriction. No diagnostic codes were added or reassigned.

The audit covers public pointer/count consumers and public records carrying such ranges in every L1 `sys.*` and `std.*`
module. It does not expand into manual ARC or a general pointer lifetime policy.

| Surface                                                                                                  | Result and extent proof                                                                                                                            |
| -------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| `std.string::bytes_to_s`, `sys.rt::rt_string_from_byte_array`, `sys.hash::rt_hash_data`                  | Missing markers repaired; the caller supplies the initialized readable range.                                                                      |
| `sys.memory` memory operations, foreign registration, element selection and standard-stream ranges       | Already unsafe; range and allocation provenance remain caller obligations. Allocation constructors do not consume an existing input range.         |
| `sys.os` entropy and standard-stream ranges; `sys.fs` file read/write ranges                             | Already unsafe, including nullable empty-buffer conventions and positional operations.                                                             |
| `sys.process::RtStrings` arguments/environment and raw process operations                                | Spawn and handle operations already unsafe; the caller supplies valid counted string storage.                                                      |
| `std.vector::vec_push_bytes`, raw `std.linear_map` operations, `std.bytes::with_raw_range`               | Already unsafe; their explicit input/callback range obligations remain documented.                                                                 |
| `std.bytes`, `std.text`, `std.io`, `std.file`, `std.pipe`, `std.entropy`, `std.process` bounded wrappers | Ordinary APIs use slices, strings, validated array/buffer ranges or owned container descriptors; private raw operations remain in unsafe contexts. |
| Typed array/vector/map/set helpers                                                                       | Ordinary APIs select storage from their own capacity and element representation; raw map payload alignment remains a separate caller proof.        |
| String-byte pointer accessors and pointer-address hashes                                                 | Returning an address or hashing the address consumes no caller-provided byte range; subsequent raw access has its own obligations.                 |
| Typed time/real output records and remaining scalar/string-only APIs                                     | No unchecked caller-selected extent; existing pointed-to type and language lifetime rules apply.                                                   |

## Implementation method

### 1. Establish regressions and complete the raw range inventory

Retain the original regressions and add each outstanding defect before repairing its implementation. Close all six
coverage gaps with level-owned fixtures and tests. L0 validation must not read successor sources or artifacts. Record
current failures separately from passing controls and preserve the original explicit cast regressions.

Inventory public raw range consumers in L1 `sys.*` and `std.*`, including ranges transported in public records. Record
whether the function validates the extent itself, receives a length-carrying value, or relies on an unchecked caller
proof. Complete this bounded audit before the signature migration. Manual ARC operations and a general pointer lifetime
redesign are outside the audit.

The minimum signature changes are `std.string::bytes_to_s`, `sys.rt::rt_string_from_byte_array` and
`sys.hash::rt_hash_data`. Already unsafe memory, I/O, process, vector, map and buffer range operations must retain their
markers. Record any further matching omission and include its direct wrappers and callers.

**Acceptance.** Each inventory entry has an explicit reason for its plain or unsafe signature. Every original and
outstanding defect has a deterministic regression in its owning level, and the coverage gap table has permanent checks.

### 2. Repair L1 raw range contracts and migrate callers

Mark the identified unchecked APIs unsafe. State that positive counts require initialized readable bytes for the entire
call, preserve current zero-count and negative-count behavior, and document lifetime and alias obligations. An unsafe
block acknowledges those obligations without adding range validation.

Migrate wrappers to narrow unsafe blocks only where they establish the extent. Keep wrappers unsafe when their callers
must supply the proof. Preserve ordinary signatures for bounded buffer/string operations such as `std.bytes::to_string`
and `std.text::cb_to_string`. Review function-pointer aliases and all source, example, fixture and foreign clients.

Runtime extern C signatures and symbol names remain unchanged. The unsafe marker changes the Dea mangled symbol of
`std.string::bytes_to_s`, its function type and interface fingerprint. Regenerate bundled semantic interfaces and
rebuild prepared modules and dependent objects. Preserve the existing preparation identity and invalidation mechanisms.
No public runtime symbol-manifest change is expected for a signature-only repair.

Make the interface lane prove its provider selection. Invoke it with `--no-managed-stdlib`, an explicit `-I` root and
`--sys-root` pointing to an empty directory. Keep only the client source in its project root. With the verified bundled
interfaces available, require the existing direct/callback diagnostics and valid unsafe contexts. Repeat with an empty
or incomplete interface root and require missing-provider diagnostics before semantic call checking. Keep the source
lane separate and verify that it still reads the updated declarations.

**Acceptance.** Source and interface-only clients reject direct and indirect ordinary calls with `TYP-0782`. Both unsafe
contexts accept valid calls. Plain/unsafe function-pointer mismatches retain `TYP-0780`. Existing bounded wrappers and
hash behavior pass native tests. Add explicit marker assertions to the hash inventory because its current extern regex
matches both plain and unsafe declarations.

### 3. Repair optional construction and ownership in all backends

Distinguish ordinary nullable injection, lifted numeric widening and explicit unwrap. When injection adds layers, place
the entire converted source inside present outer wrappers while preserving every existing presence tag. Keep exact
identity casts and the established pointer niche representation.

Use the natural source representation for ARC copies. Retain borrowed contents once before transfer into the result,
transfer owned temporaries without duplicate retains, and release every owner on normal and early exits. Apply this to
explicit casts and implicit assignment contexts. In both L0 owned conversion helpers, recognize any number of newly
added layers before retaining the complete source. Require `let copy: Three = source;` and `let copy = source as Three;`
to produce the same value and balanced ownership.

Repair L1 static initialization recursively using the expected optional type and the complete natural source type.
String and Boolean literals need present wrappers just as numeric literals do. Preserve every tag and the `false`
payload within direct module bindings, constructor fields, enum payloads and array elements. Compare static results with
equivalent deferred initializers and local values. Preserve null literals, existing optional states, constant folding,
startup ordering and the level-specific static initializer restrictions.

In both L0 emitters, finish the wrapper layout required by each stored field or enum payload before opening its
enclosing declaration. Follow nested nominal and pointer-optional wrapper dependencies while retaining pointer niche
representations and valid forward declarations. Assert declaration precedence and unique definitions without fixing the
order of unrelated types.

In L1, derive definition guards from the complete case-sensitive type identity so `Box` and `BOX` remain distinct. Keep
forward declaration and definition guard selection consistent. Preserve existing runtime builtin guards and LBI type
names. Test one and multiple optional layers for same-module and imported types, repeated wrapper requests, and separate
compilation.

Consolidate the unreachable single-layer injection branches that follow the generalized injection check in L0 Stage 2
and L1. Retain pointer, numeric conversion, ownership and unwrap controls when removing this redundant code. The repairs
must continue to respect cast legality and writable pointer invariance.

**Acceptance.** The state matrix below compiles as C99 and runs under each target. Generated code contains valid wrapper
construction, evaluates each source once, and preserves short-circuiting. Generated-program traces independently confirm
ownership, including heap strings and aggregates containing strings.

| Dimension | Required cases                                                                                           |
| --------- | -------------------------------------------------------------------------------------------------------- |
| Payload   | Pointer, numeric, Boolean, string and supported ARC-bearing aggregate.                                   |
| Depth     | Identity, one added layer and multiple added layers, including aliases.                                  |
| Presence  | Outer absence, present outer with an absent inner value, and fully present payload.                      |
| Operand   | Local place, field, call result and chained cast.                                                        |
| Context   | Implicit and explicit initialization, assignment, argument, return, constructor and heap initialization. |
| Static    | L1 direct bindings, aggregate fields and arrays with strings, `true`, `false` and absent controls.       |
| Layout    | L0 struct fields and enum payloads holding nested optional pointer and nominal wrappers.                 |
| Identity  | L1 case-distinct source types, repeated wrapper requests and imported/separately compiled types.         |
| Flow      | Short-circuit skip, propagation, return and cleanup.                                                     |
| Controls  | Existing numeric widening, checked unwrap, invalid narrowing and pointer invariance.                     |

### 4. Repair raw linear map storage in both libraries

Use checked arithmetic to compute header plus key and value sizes. Preserve zero-sized payload behavior and reject
negative sizes or unrepresentable totals before allocation. Round the raw entry stride to a multiple of
`sizeof(LinearMapEntryBase)` using the existing `std.integer::align_up`. A C struct's size preserves its alignment
across adjacent objects, avoiding fixed host widths or a new language intrinsic.

Use one consistent raw entry stride for allocation, growth, movement and full-slot clearing. Audit `lm_remove`,
`vec_zap` and replacement together. Padding must not become part of key/value hashing or equality. Preserve key and
value byte offsets and the separate `sizeof(TypedEntry)` layouts of the string/string and int/string specializations.

`lm_get` continues to return raw byte storage. Header padding does not prove arbitrary payload alignment. Typed recovery
from a returned address still requires a separate alignment and representation proof. Keep raw copies free of implicit
ARC ownership, and preserve the existing input lifetime and non-overlap obligations through growth.

**Acceptance.** Both L0 stages and actual L1 programs pass the map matrix below. Add a dedicated `.l1` native fixture
and runner because `l1/compiler/tests/linear_map_base_test.l0` exercises the bootstrap's L0 library.

| Dimension     | Required cases                                                               |
| ------------- | ---------------------------------------------------------------------------- |
| Sizes         | Byte/byte, mixed odd sizes, ordinary int pairs and zero-sized payloads.      |
| Capacity      | Empty map, multiple entries, reserve/growth and reuse after removal.         |
| Operations    | Insert, replace, lookup, missing lookup, contains by key/value and removal.  |
| Removal       | First, middle, last and sole entry, followed by reinsertion.                 |
| Payload proof | Compare or copy raw bytes without inventing typed alignment guarantees.      |
| Boundaries    | Negative sizes, addition/alignment/allocation overflow and invalid capacity. |
| Ownership     | Raw cleanup plus unchanged typed string map retention and release.           |

Add distinct boundary tests for the two uncovered arithmetic branches. With `H = sizeof(LinearMapEntryBase)` and
`M = 2147483647`, `lm_create(M - H - 1, 1, 1)` has a representable payload total whose alignment rounding overflows for
the reviewed header layout. `lm_create(M - H, 0, 1)` overflows when reserving the addressable spare byte. On the
reviewed host these use key sizes 2147483638 and 2147483639 respectively. Compute from the header size, establish the
branch preconditions on each supported layout, and assert `aligned entry size overflow` or `entry size overflow` as
appropriate. Preserve separate checks for payload addition and allocation multiplication overflow. These cases must fail
before a large allocation in default, basic and unchecked modes under all three targets.

### 5. Restore the L0 Stage 1 hint and update contracts

Append the existing recovery hint in `_check_top_level_initializer` when `TYP-0310` represents implicit recovery.
Preserve the mismatch location, code and diagnostic collection behavior. A subsequent explicit cast must still obey the
independent `TYP-0054` static initializer restriction. Cover aliases, nullable raw pointers and an unrelated mismatch
that must not receive the hint.

Update both levels' grammar/ownership/library references, the L1 unsafe contract inventory and the shared safety plan.
Document rebuilt-consumer requirements and the raw map byte payload boundary. Update L1 runtime C declaration and
definition comments when their embedded Dea signatures change, keeping definition contracts and header briefs aligned.
Align the backend references with recursive owned conversions, static optional construction and wrapper dependencies.
Record the case-sensitive guard rule in the L1 declaration ADR when closing the plan.

**Acceptance.** All implementations reject implicit recovery with the contextual code and cast guidance. Documentation
matches the resulting behavior, and no future checked slice API is described as shipped.

## Diagnostics

The live catalog includes `TYP-0310`, `TYP-0230`, `TYP-0701`, `TYP-0780`, `TYP-0781` and `TYP-0782`. Reuse these
conditions and existing contextual mismatch codes. The four outstanding reproductions are valid programs and must pass
checking and native execution after repair. Preserve `SIG-0040` for infinite layouts, `TYP-0054` for L0 non-static
initializers, and `TYP-0055` for unsafe L1 startup dependencies. No new diagnostic category or reservation is proposed.
Runtime map size failures remain runtime failures. Recheck the catalog at implementation time before any additional code
assignment.

## Validation and closure

Run focused tests during each repair, then rebuild L0 Stage 2 and use it to rebuild L1 and its bundled interfaces before
the combined gates. Native compiler builds must use a supported GCC or capability-verified Clang selected explicitly
through `L0_CC`, `L1_CC` and `L1_RUNTIME_CC`. Record the actual compiler executable and version.

1. In `l0/`, run focused cast, implicit conversion, pointer, type ordering, module initializer and map integration
   tests. Run `compiler/stage1_py/tests/backend/test_trace_arc.py` for ownership-sensitive changes and the Stage 2
   build/run, map and generated-program ARC regression suites.
2. In `l1/`, run parser/type/interface, C-emitter, top-level initializer and multi-CU tests, the hash inventory/runtime
   suite, `pointer_safety_runtime_test.py` and `l1c_arc_trace_regression_test.py`. The interface lane must disable
   source fallback and include missing-provider controls. Assert static values after module initialization and
   compile/link the case-distinct wrapper fixtures. Register all regressions in normal discovery and applicable trace
   coverage.
3. Execute accepted optional and map cases in default, `--check-basic` and `--unchecked` modes. Add full-mode
   generated-program ARC/memory traces and require balanced ownership. Permanently parameterize the Stage 1 nested
   optional tests over all three runtime modes. Compiler-process traces provide separate evidence and do not replace
   these generated-program checks.
4. Add AddressSanitizer and UndefinedBehaviorSanitizer checks for valid optional/map programs where supported. Pass
   sanitizer options through compilation and linking. Do not execute deliberately invalid unsafe reads as ordinary
   passing tests. Keep the original over-read as baseline evidence and verify its ordinary source is rejected.
5. In `l0/`, run `make test-extended`. This includes the Stage 2 trace sweep, triple bootstrap and examples. In `l1/`,
   run `make test-ci check-examples`, including applicable environment, compiler and child trace gates.
6. Require the existing supported Linux, macOS and native Windows lanes for the affected L0/L1 changes. Record any
   unavailable native evidence. Check newly added path assertions against the repository's portable path rules.
7. From the repository root, run `.venv/bin/python -m pytest -q -n 0 scripts/tests`, `python3 scripts/check_c_docs.py`
   after C contract edits and `python3 scripts/check_adr_impact.py --all-active`. Before an eventual commit, run staged
   whitespace, ADR and the required root pre-commit checks.

Close only after all four outstanding defects are repaired, all six coverage gaps have permanent regressions, all three
target statuses are implemented, the expanded matrices and applicable gates pass, and the ABI/interface migration is
documented. Rerun host gates after the outstanding repairs and obtain the required native platform evidence. Create the
new numbered shared map ADR and its index row, amend the L1 unsafe and declaration ADRs, and link this plan's closed
path from every covered ADR. Move this plan to `closed/` and repair its incoming links in the same change. The later
checked slice plan remains independent.

## Verification evidence

Host validation uses macOS Intel with `/usr/bin/clang`, Apple Clang 17.0.0, GNU Make and explicit `L0_CC`, `L1_CC` and
`L1_RUNTIME_CC`. L1 uses the rebuilt local L0 Stage 2 bootstrap. Both compilers and all 37 bundled semantic interfaces
were rebuilt after the implementation changes.

- L0 `L0_TEST_JOBS=2 PYTEST_XDIST_AUTO_NUM_WORKERS=2 gmake -k test-extended` passed with 1,917 Stage 1 tests, all 60
  normal Stage 2 cases including triple bootstrap, 224 native fixture executions, eight examples, workflow checks and
  all 34 dedicated compiler trace cases. Traces reported zero object/string leaks and zero errors.
- Both levels' generated-program ARC regression suites passed with the original optional/map fixtures and the new
  `implicit_nested` and `nested_layout` cases. L1 additionally traces `static_nested` and `case_guards`. Each fixture
  has balanced object/string ownership independently of compiler-process traces.
- The L1 pointer safety runner passed all runtime modes, all six source/interface unsafe-call rejections, the
  plain/unsafe function mismatch, valid unsafe contexts and empty ranges. Its interface lane excludes bundled source
  roots and checks missing providers. Case-distinct nominal wrappers passed interface-only separate compilation and
  linking after provider source removal.
- L1 `gmake -k test-extended test-env` passed all 107 normal compiler cases, 114 docgen tests, four examples, tooling
  validation with 53 tests and 72 subtests, productization with 289 passes and 14 skips, and environment/bootstrap
  integration.
- The L1 full native fixture gate passed all 235 fixtures and 567 executions. All 15 independent child trace fixtures
  passed with zero errors and zero object/string leaks.
- The eight L1 CI-only cases passed across the aggregate and the required authorized identity rerun. The aggregate
  passed seven cases and failed `preparation_identity_test.py` because the sandbox denied reading macOS
  `kern.osversion`. The unchanged test passed with host access. No compiler or test assertion was relaxed.
- All 14 sanitizer executions passed across Stage 1, Stage 2 and L1, including the original raw map/optional fixtures
  and each target's new fixtures. Use unchecked mode with
  `--c-options='-fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer'`. L1 also requires
  `--link-arg=-fsanitize=address,undefined`. Set `ASAN_OPTIONS=detect_leaks=0:halt_on_error=1` and
  `UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1`. These instrument emitted C with the normal runtime archives or
  header implementation. Generated-program traces provide independent leak checking.
- Shared repository validation passed `.venv/bin/python -m pytest -q -n 0 scripts/tests` with 721 passes and one skip. C
  documentation validation reported zero errors across 124 maintained files. Copyright, active ADR impact, Markdown
  formatting, repository links and whitespace checks passed during implementation.

All 53 default L1 compiler trace cases passed with zero object/string leaks and zero trace errors. The sweep invoked one
selected case at a time through `compiler/scripts/run_trace_tests.py` with `L1_TRACE_TEST_JOBS=1`, removing successful
temporary artifacts between invocations to bound disk use. The separately classified slow trace case remains outside the
default gate. Together with the normal, CI-only, full native and child selections above, this covers every prescribed
host component of L1 `test-ci`.

All four compiler repairs and all six coverage additions are implemented. Native Linux, macOS ARM and Windows evidence
and final ADR closure updates remain outstanding. Keep all three target statuses In Progress until their implementation
and verification obligations are met. The separately drafted L1 checked slice feature remains unimplemented.

## Scope boundaries

L2 implementation and validation remain deferred under repository policy. Known raw call migration sites are recorded in
[l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md][l2-catch-up]. Preserve the current runtime checking
modes and ordinary dereference rules. This plan adds no checked slice API, alignment-aware map API, manual ARC policy or
new cast syntax. It does not claim that unchecked raw calls become dynamically bounded. Remote writes, release work and
publication are outside this plan.

[checked-slices]: ../../../l1/work/plans/features/2026-12-31-checked-byte-slice-apis-noref.md
[l2-catch-up]: ../../../l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md
[recovery]: ../features/closed/2026-12-19-shared-explicit-raw-pointer-recovery-noref.md
[safety]: ../features/2026-12-17-shared-language-safety-model-noref.md
