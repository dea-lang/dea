# Bug Fix Plan

## Fix raw memory contracts, optional construction and C representation

- Date: 2026-12-31
- Last edited: 2026-12-31
- Status: Completed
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
  - L0 Stage 1: Implemented
  - L0 Stage 2: Implemented
  - L1 canonical compiler: Implemented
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
- Repro: Use the original raw range/map cases and the four follow-up optional ownership, initialization and C
  declaration cases recorded below.

## Summary

Completed the raw memory contract, optional construction and generated C repairs across L0 Stage 1, L0 Stage 2 and L1.
All four follow-up compiler defects and all six regression coverage gaps have permanent tests. Expanded host gates and
native Unified CI passed on Linux, macOS Intel, macOS ARM and Windows UCRT64.

Severity is Critical because the reviewed failures included double release of heap strings in both L0 stages and silent
conversion of a present `false` into optional absence in L1. Additional accepted programs failed native C compilation
because of wrapper declaration ordering or colliding definition guards. The original and follow-up reproductions now
pass, with generated-program ownership traces independent of compiler-process traces.

All targets are implemented and verified. ADR-0037 records raw map storage; the L1 unsafe and declaration ADRs are
amended, and each covered ADR links this closed plan. Checked byte slice companions remain a separate draft feature.

## Settled scope

The project maintainer selected preservation of the existing raw pointer-and-count APIs with unsafe signatures. Checked
slice companions belong to the separate later
[l1/work/plans/features/2026-12-31-checked-byte-slice-apis-noref.md][checked-slices]. That draft remains subject to API
and implementation design review and a separate request to proceed.

- Complete the L1 raw range contract audit, update affected declarations and clients, and rebuild compiled consumers.
- Repair accepted optional injection in all three backends, including strings and aggregates with ARC-managed fields.
- Apply ownership rules to implicit construction as well as explicit casts, and preserve tags in L1 static literals,
  aggregate fields and array elements.
- Emit complete L0 wrapper declarations before aggregate storage uses and preserve case-distinct L1 definition guards.
- Align raw linear map headers in both libraries while preserving their byte payload contract and typed specializations.
- Add the missing L0 Stage 1 recovery hint without changing static initializer restrictions or diagnostic codes.
- Add permanent regressions, update the affected contracts and complete the trace-sensitive validation gates.

| Target                | Result                                                           | Verification                                   |
| --------------------- | ---------------------------------------------------------------- | ---------------------------------------------- |
| L0 Stage 1            | Implicit ARC retains and complete field/payload wrapper layouts. | Host gates and four-platform native CI passed. |
| L0 Stage 2            | Implicit ARC retains and complete field/payload wrapper layouts. | Host gates and four-platform native CI passed. |
| L1 canonical compiler | Recursive static values and case-sensitive wrapper guards.       | Host gates and four-platform native CI passed. |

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
  - ADR: `docs/decisions/0037-raw-linear-map-storage-and-alignment.md`
  - Rationale: The shared ADR records raw container layout and distinguishes header alignment from typed payload proofs.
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

Focused review used macOS Intel with Apple Clang 17. Native platform results are recorded below.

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
optional/array/slice values and interface-only separate compilation. The map boundary probes confirm both overflow
diagnostics. Interface-only checks with source roots unavailable already preserve `TYP-0780` and `TYP-0782`. The
original interface runner could produce the same diagnostic results with an empty interface directory through source
fallback, so the runner now excludes bundled source roots explicitly and checks missing-provider controls.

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

## Method and compatibility

Regressions remain level-owned. Each compiler preserves the complete natural source value, optional tags, single source
evaluation and cleanup when constructing additional layers. Owner-producing conversions retain borrowed contents once;
owned temporaries transfer. Pointer niches, numeric widening and explicit unwrap restrictions are unchanged. L0
completes stored wrappers after their nominal dependencies and before aggregate storage declarations. L1 preserves
static Boolean/string tags and case-distinct wrapper identities without changing LBI names or layouts.

The raw range audit retains ordinary signatures for wrappers that establish their bounds. Unsafe marker changes alter
Dea function types, the mangled `std.string::bytes_to_s` symbol and semantic interface fingerprints. Rebuild dependent
objects and prepared modules using the regenerated interfaces. Runtime extern C signatures and symbol names are
unchanged. Existing preparation identity and invalidation mechanisms remain in force.

Raw map keys start after the header and values start after the key. Zero-length values receive an addressable spare
byte; the recorded stride is rounded to a multiple of the header size. Copies, growth, removal and clearing use that
stride. Padding does not participate in hashes or equality, and typed specializations keep their own layouts.

With `H = sizeof(LinearMapEntryBase)` and `M = 2147483647`, regressions separately reject `lm_create(M - H - 1, 1, 1)`
for alignment rounding overflow and `lm_create(M - H, 0, 1)` for spare-byte overflow. Header-derived sizes avoid
assuming a host width. Both failures occur before allocation in every runtime mode.

## Diagnostics

No diagnostic codes were added or reassigned. Regressions retain `TYP-0310`, `TYP-0230`, `TYP-0701`, `TYP-0780`,
`TYP-0781` and `TYP-0782`. The four follow-up reproductions are valid programs and pass checking and native execution.
`SIG-0040` still rejects infinite layouts, `TYP-0054` retains L0 static initializer restrictions, and `TYP-0055`
protects L1 startup dependencies. Map size failures remain runtime failures.

## Reproducible validation

Select a supported compiler explicitly through `L0_CC`, `L1_CC` and `L1_RUNTIME_CC`. Rebuild L0 Stage 2, select its
absolute path through `L1_BOOTSTRAP_L0C`, and rebuild L1 and its bundled interfaces before the combined gates.

- In `l0/`, run `make test-extended` for both compiler stages, native fixtures, generated ARC regressions, triple
  bootstrap, examples and the dedicated compiler trace sweep.
- In `l1/`, run `make test-ci check-examples` for normal and CI-only cases, full native fixtures, environment/bootstrap
  checks, compiler and child traces, examples and tooling.
- The pointer safety runners execute the optional/map cases in default, `--check-basic` and `--unchecked` modes.
  Interface clients exclude source fallback and include missing-provider controls. Generated-program ARC checks require
  balanced ownership independently of compiler traces.
- Use the sanitizer options recorded below for accepted programs. Keep invalid raw reads as baseline failure evidence;
  ordinary L1 calls lacking an unsafe context must be rejected before native execution.
- At the repository root, run `.venv/bin/python -m pytest -q -n 0 scripts/tests`, `python3 scripts/check_c_docs.py`,
  `python3 scripts/check_adr_impact.py --all-active`, staged whitespace and the root pre-commit hooks. Closure
  additionally requires `python3 scripts/check_adr_impact.py --staged`.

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

### Native CI and closure

Unified CI passed on 2026-12-31 for the completed implementation. Every native platform ran the L0 `test-extended` and
L1 `test-ci` delegates successfully, including repository checks. Strict L0 and L1 documentation validation and the ADR
impact policy check passed.

| Platform              | Selected native compiler             | Result            |
| --------------------- | ------------------------------------ | ----------------- |
| Linux x86_64          | `/usr/bin/gcc`, GCC 15.2.0           | L0 and L1 passed. |
| macOS Intel           | `/usr/bin/clang`, Apple Clang 17.0.0 | L0 and L1 passed. |
| macOS ARM64           | `/usr/bin/clang`, Apple Clang 21.0.0 | L0 and L1 passed. |
| Windows UCRT64 x86_64 | UCRT64 `gcc.exe`, MSYS2 GCC 16.2.0   | L0 and L1 passed. |

All four follow-up defects, all six coverage gaps and native platform gates are complete. ADR-0037 and its index row
record map storage; amended and covered ADRs link this closed plan. No implementation or validation gate remains for
this plan. The checked byte slice feature remains a separate draft, and L2 catch-up remains deferred.

## Scope boundaries

L2 implementation and validation remain deferred under repository policy. Known raw call migration sites are recorded in
[l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md][l2-catch-up]. Preserve the current runtime checking
modes and ordinary dereference rules. This plan adds no checked slice API, alignment-aware map API, manual ARC policy or
new cast syntax. It does not claim that unchecked raw calls become dynamically bounded. Remote writes, release work and
publication are outside this plan.

[checked-slices]: ../../../../l1/work/plans/features/2026-12-31-checked-byte-slice-apis-noref.md
[l2-catch-up]: ../../../../l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md
[recovery]: ../../features/closed/2026-12-19-shared-explicit-raw-pointer-recovery-noref.md
[safety]: ../../features/2026-12-17-shared-language-safety-model-noref.md
