# Bug Fix Plan

## Fix raw memory contracts, nested optional construction and pointer diagnostics

- Date: 2026-12-31
- Last edited: 2026-12-31
- Status: In Progress
- Title: Fix the pointer safety gaps found during the explicit recovery review
- Kind: Bug Fix
- Severity: High
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: Use the review reproductions to define the required behavior and check each affected implementation.
- Porting rule: Preserve shared optional and storage contracts across L0 and L1. Unsafe signature enforcement applies
  only to L1.
- Target status:
  - L0 Stage 1: Implemented; native platform verification pending
  - L0 Stage 2: Implemented; native platform verification pending
  - L1 canonical compiler: Implemented; native platform verification pending
- Subsystem: Library safety contracts, optional lowering, raw linear map storage and recovery diagnostics
- Modules:
  - `l0/compiler/stage1_py/l0_expr_types.py`
  - `l0/compiler/stage1_py/l0_backend_lowering.py`, `l0/compiler/stage1_py/l0_backend_convert.py`
  - `l0/compiler/shared/l0/stdlib/std/linear_map.l0`
  - `l0/compiler/stage2_l0/src/backend/lowering.l0`, `l0/compiler/stage2_l0/src/backend/convert.l0`
  - `l1/compiler/src/backend/lower.l0`, `l1/compiler/src/backend/coerce.l0`
  - `l1/compiler/shared/l1/stdlib/std/string.l1`, `l1/compiler/shared/l1/stdlib/sys/rt.l1`
  - `l1/compiler/shared/l1/stdlib/sys/hash.l1`, `l1/compiler/shared/l1/stdlib/std/linear_map.l1`
- Test modules:
  - `l0/compiler/stage1_py/tests/integration/test_casts.py`
  - `l0/compiler/stage1_py/tests/integration/test_implicit_conversions.py`
  - `l0/compiler/stage1_py/tests/integration/test_toplet.py`
  - `l0/compiler/stage1_py/tests/backend/test_trace_arc.py`
  - `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`, `l0/tests/fixtures/`
  - `l0/compiler/stage2_l0/tests/linear_map_base_test.l0`
  - `l0/compiler/stage2_l0/tests/l0c_stage2_arc_trace_regression_test.py`
  - `l1/compiler/tests/l1c_build_run_multi_cu_test.py`, `l1/compiler/tests/fixtures/`
  - `l1/compiler/tests/hash_runtime_test.py`, `l1/compiler/tests/l1c_arc_trace_regression_test.py`
  - `l0/compiler/stage1_py/tests/integration/test_linear_map.py`
  - `l1/compiler/tests/pointer_safety_runtime_test.py`
- Related:
  - [work/plans/features/closed/2026-12-19-shared-explicit-raw-pointer-recovery-noref.md][recovery]
  - [work/plans/features/2026-12-17-shared-language-safety-model-noref.md][safety]
  - [l1/work/plans/features/2026-12-31-checked-byte-slice-apis-noref.md][checked-slices]
- Repro: Use the byte range, nested optional, byte-key map and module initializer cases recorded below.

## Summary

Make the reviewed library and compiler behavior safe and consistent, with permanent tests for all four gaps. Severity is
High because an ordinary L1 byte conversion can read outside its allocation, valid map operations can fail, and accepted
optional casts can produce invalid C.

The original runtime reproductions predate explicit recovery. Further research found a related ARC optional defect in L0
Stage 1. This plan covers all four review findings and the corresponding paths discovered during planning.
Implementation now covers all three targets, with the available host validation complete. Native platform gates and
final ADR closure remain open.

## Settled scope

The project maintainer selected preservation of the existing raw pointer-and-count APIs with unsafe signatures. Checked
slice companions belong to the separate later
[l1/work/plans/features/2026-12-31-checked-byte-slice-apis-noref.md][checked-slices]. That feature is independent of
closing these fixes.

- Complete the L1 raw range contract audit, update affected declarations and clients, and rebuild compiled consumers.
- Repair accepted optional injection in all three backends, including strings and aggregates with ARC-managed fields.
- Align raw linear map headers in both libraries while preserving their byte payload contract and typed specializations.
- Add the missing L0 Stage 1 recovery hint without changing static initializer restrictions or diagnostic codes.
- Add permanent regressions, update the affected contracts and complete the trace-sensitive validation gates.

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

## Implementation and bounded raw range audit

- L1 now marks the three missing raw range APIs unsafe. Existing wrappers already had narrow unsafe blocks, so no
  additional call-site escape was needed. Source and bundled-interface regressions cover direct calls, callbacks and
  plain/unsafe function type mismatch. The compiler build regenerated all 37 bundled semantic interfaces.
- Optional injection uses the complete natural source type and the existing recursive conversion helpers. Ownership
  classification recognizes construction across multiple new layers. Shared fixtures cover absent inner values, borrowed
  places/fields, owned calls, assignment, arguments, returns, constructors, heap initialization and propagation.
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

Add the four original reproductions and the ARC optional case before repairing their implementations. Use level-owned
fixtures and tests. L0 validation must not read successor sources or artifacts.

Inventory public raw range consumers in L1 `sys.*` and `std.*`, including ranges transported in public records. Record
whether the function validates the extent itself, receives a length-carrying value, or relies on an unchecked caller
proof. Complete this bounded audit before the signature migration. Manual ARC operations and a general pointer lifetime
redesign are outside the audit.

The minimum signature changes are `std.string::bytes_to_s`, `sys.rt::rt_string_from_byte_array` and
`sys.hash::rt_hash_data`. Already unsafe memory, I/O, process, vector, map and buffer range operations must retain their
markers. Record any further matching omission and include its direct wrappers and callers.

**Acceptance.** Each inventory entry has an explicit reason for its plain or unsafe signature, and each original failure
has a deterministic regression in the owning level's suite.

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

**Acceptance.** Source and interface-only clients reject direct and indirect ordinary calls with `TYP-0782`. Both unsafe
contexts accept valid calls. Plain/unsafe function-pointer mismatches retain `TYP-0780`. Existing bounded wrappers and
hash behavior pass native tests. Add explicit marker assertions to the hash inventory because its current extern regex
matches both plain and unsafe declarations.

### 3. Repair optional construction and ownership in all backends

Distinguish ordinary nullable injection, lifted numeric widening and explicit unwrap. When injection adds layers, place
the entire converted source inside present outer wrappers while preserving every existing presence tag. Keep exact
identity casts and the established pointer niche representation.

Use the natural source representation for ARC copies. Retain borrowed contents once before transfer into the result,
transfer owned temporaries without duplicate retains, and release every owner on normal and early exits. Do not retain
the source as though it already had an intermediate destination wrapper type.

Apply the repair to the Python backend as well as both native backends. L0 Stage 1 is a comparison for the pointer case,
and requires repair for the ARC case. Do not broaden cast legality, recurse through pointer storage types, or relax
constant/static initializer restrictions.

**Acceptance.** The state matrix below compiles as C99 and runs under each target. Generated code contains valid wrapper
construction, evaluates each source once, and preserves short-circuiting. Generated-program traces independently confirm
ownership, including heap strings and aggregates containing strings.

| Dimension | Required cases                                                                            |
| --------- | ----------------------------------------------------------------------------------------- |
| Payload   | Pointer, numeric, string and supported ARC-bearing aggregate.                             |
| Depth     | Identity, one added layer and multiple added layers, including aliases.                   |
| Presence  | Outer absence, present outer with an absent inner value, and fully present payload.       |
| Operand   | Local place, field, call result and chained cast.                                         |
| Context   | Initializer, assignment, argument, return, constructor and supported heap initialization. |
| Flow      | Short-circuit skip, propagation, return and cleanup.                                      |
| Controls  | Existing numeric widening, checked unwrap, invalid narrowing and pointer invariance.      |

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

### 5. Restore the L0 Stage 1 hint and update contracts

Append the existing recovery hint in `_check_top_level_initializer` when `TYP-0310` represents implicit recovery.
Preserve the mismatch location, code and diagnostic collection behavior. A subsequent explicit cast must still obey the
independent `TYP-0054` static initializer restriction. Cover aliases, nullable raw pointers and an unrelated mismatch
that must not receive the hint.

Update both levels' grammar/ownership/library references, the L1 unsafe contract inventory and the shared safety plan.
Document rebuilt-consumer requirements and the raw map byte payload boundary. Update L1 runtime C declaration and
definition comments when their embedded Dea signatures change, keeping definition contracts and header briefs aligned.

**Acceptance.** All implementations reject implicit recovery with the contextual code and cast guidance. Documentation
matches the resulting behavior, and no future checked slice API is described as shipped.

## Diagnostics

The live catalog includes `TYP-0310`, `TYP-0230`, `TYP-0701`, `TYP-0780`, `TYP-0781` and `TYP-0782`. Reuse these
conditions and existing contextual mismatch codes. No new diagnostic category or reservation is proposed. Runtime map
size failures remain runtime failures. Recheck the catalog at implementation time before any additional code assignment.

## Validation and closure

Run focused tests during each repair, then rebuild L0 Stage 2 and use it to rebuild L1 and its bundled interfaces before
the combined gates. Native compiler builds must use a supported GCC or capability-verified Clang selected explicitly
through `L0_CC`, `L1_CC` and `L1_RUNTIME_CC`. Record the actual compiler executable and version.

1. In `l0/`, run focused cast, pointer, module initializer and new map integration tests. Run
   `compiler/stage1_py/tests/backend/test_trace_arc.py` for ownership-sensitive changes and the Stage 2 build/run, map
   and generated-program ARC regression suites.
2. In `l1/`, run parser/type/interface and multi-CU tests, the hash inventory/runtime suite, the new native map runner
   and `l1c_arc_trace_regression_test.py`. Register the new regressions in normal discovery and the applicable trace
   coverage so later aggregate runs exercise them.
3. Execute accepted optional and map cases in default, `--check-basic` and `--unchecked` modes. Add full-mode
   generated-program ARC/memory traces and require balanced ownership. Compiler-process traces provide separate evidence
   and do not replace these generated-program checks.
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

Close only after all three target statuses are implemented, the regression matrices and applicable gates pass, and the
ABI/interface migration is documented. Create the new numbered shared map ADR and its index row, amend the L1 unsafe
ADR, and link this plan's closed path from every covered ADR. Move this plan to `closed/` and repair its incoming links
in the same change. The later checked slice plan remains independent.

## Verification evidence

Host evidence uses macOS Intel and `/usr/bin/clang`, Apple Clang 17.0.0. All native commands select the compiler
explicitly; L1 uses the rebuilt local L0 Stage 2 bootstrap. This does not establish Linux, macOS ARM or native Windows
validation.

- Focused Stage 1 cast/initializer tests passed, including contextual recovery controls. The final raw map and ownership
  selection passed 23 tests across the runtime modes and generated-program trace cases.
- The final nested optional and raw/typed map fixtures passed independent generated-program ARC/memory trace checking
  under L0 Stage 2 and L1, with zero object/string leaks and zero trace errors.
- Both fixtures passed AddressSanitizer plus UndefinedBehaviorSanitizer under all three compilers in unchecked mode. The
  host toolchain first demonstrated an ASan buffer-overflow report and a UBSan signed-overflow report. Build with
  `--c-options='-fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer'`; L1 also requires
  `--link-arg=-fsanitize=address,undefined`. Set `ASAN_OPTIONS=detect_leaks=0:halt_on_error=1` and
  `UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1`. These instrument emitted program C with the normal runtime;
  generated-program traces provide the separate leak evidence.
- `L0_CC=/usr/bin/clang make test-extended` passed, including 1,879 Stage 1 tests, all 60 normal Stage 2 cases, triple
  bootstrap, native fixtures, eight examples, workflow checks and all 34 broad Stage 2 trace cases. The final expanded
  Stage 2 build/run regression also passed separately after the map boundary checks were added.
- The final L1 pointer safety runner passed in full normal discovery. Source and bundled-interface imports reject all
  six ordinary raw calls with `TYP-0782`, preserve `TYP-0780`, accept both unsafe contexts, preserve empty-range
  behavior, and reject map size/capacity failures in every runtime mode.
- The L1 ARC, I/O and multi-CU tests passed in a stable-input rerun. Their first aggregate executions overlapped a
  library documentation edit and encountered preparation's input-change guard. No relaxation of that guard was needed.
- L1 normal validation covered 115 cases (112 initial passes plus the three successful stable-input reruns). The full
  native fixture gate passed all 235 selected fixtures and 567 executions; all four examples passed. Tooling checks
  passed 53 tests and 72 subtests. Productization checks passed 289 tests with 14 skips.
- L1 environment/bootstrap integration passed. All 15 independently selected generated child trace fixtures passed with
  zero errors and zero object/string leaks using `L1_TEST_JOBS=2` and `compiler/scripts/run_trace_tests.py --children`.
- All 53 default L1 compiler trace cases passed with zero object/string leaks. The initial broad run exhausted temporary
  disk capacity while retaining multiple multi-gigabyte logs. Its 43 completed cases passed, and all ten unfinished
  cases passed through separate per-case invocations with `L1_TEST_JOBS=1`, at most two invocations at a time. Each
  successful invocation removed its temporary directory. Coverage matches the default CI trace selection; the separately
  classified slow trace case was not added to this gate.
- The L1 aggregate invocation was `make -k test-ci check-examples` with the explicit compiler/bootstrap environment
  above. Its exit remained nonzero because of the preparation-input and storage interruptions. Every prescribed host
  component has a passing result across the aggregate and stable-input, storage-bounded reruns.
- Shared repository tests passed: `.venv/bin/python -m pytest -q -n 0 scripts/tests` (721 passed, one skipped).
- `python3 scripts/check_c_docs.py` passed with zero errors after the embedded Dea signature updates. Root pre-commit,
  Markdown link/format checks, whitespace checks and `python3 scripts/check_adr_impact.py --all-active` passed.

All available host validation components are complete. Native Linux, macOS ARM and Windows evidence remains unavailable
in this workspace. Keep this plan active until the required platform gates and final ADR closure updates are complete.
The separately drafted L1 checked slice feature remains unimplemented.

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
