# Refactor Plan

## Portable overflow checks and inline L1 arithmetic

- Date: 2026-12-28
- Status: Draft
- Title: Use portable overflow builtins in L0 and L1 and expose checked arithmetic to generated L1 C
- Kind: Refactor
- Priority: Medium
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: [work/plans/refactors/closed/2026-12-28-shared-checked-arithmetic-investigation-noref.md][investigation]
- Porting rule: Establish the signed 32-bit behavior in the shared L0 runtime. Apply the same selection and failure
  rules in L1 with its own types, linkage and delivery. Keep both levels independently buildable.
- Target status:
  - L0 Stage 1: Pending
  - L0 Stage 2: Pending
  - L1 canonical compiler: Pending
- Subsystem: Checked integer arithmetic, generated C, runtime archives and L1 toolchain delivery
- Modules:
  - `l0/compiler/shared/runtime/l0_runtime.h`
  - `l1/compiler/src/c_emitter/declarations.l0`, `l1/compiler/shared/runtime/include/dea_rt.h`
  - `l1/compiler/shared/runtime/include/dea_rt_arithmetic.h` (new), `l1/compiler/shared/runtime/src/dea_rt_math.c`
  - `l1/Makefile`, `l1/scripts/build_l1c.py`, `l1/scripts/productization_payload.py`,
    `l1/scripts/distribution_archive.py`
  - `l1/compiler/support/preparation/`, `l1/scripts/check_preparation_reuse.py`
- Test modules:
  - `l0/compiler/stage1_py/tests/backend/test_codegen_overflow_and_control_flow.py`
  - `l0/compiler/stage2_l0/tests/backend_test.l0`, `l0/compiler/stage2_l0/tests/negation_runtime_test.py`
  - `l1/compiler/tests/c_emitter_test.l0`, `l1/compiler/tests/backend_test.l0`
  - `l1/compiler/tests/integer_boundary_runtime_test.py`, `l1/compiler/tests/runtime_symbol_manifest_test.py`
  - `l1/compiler/tests/l1c_bootstrap_interfaces_test.py`, `l1/compiler/tests/preparation_identity_test.py`
  - `l1/compiler/tests/preparation_profile_test.py`, `l1/compiler/tests/l1c_installed_preparation_test.py`
  - `l1/tests/test_productization_payload.py`, `l1/tests/test_distribution.py`
- Related:
  - [work/plans/refactors/attachments/2026-12-28-shared-checked-arithmetic-measurements.md][measurements]
  - [l1/docs/decisions/0071-integer-conversion-intrinsics.md][conversions]

## Summary

Make checked addition, subtraction and multiplication cheaper in every checking mode. Select overflow builtins when the
C compiler supports them and retain the existing C99 guards everywhere else. Give the L1 optimizer access to the twelve
small arithmetic bodies while preserving the archive ABI.

The investigation found that L0 already exposes these bodies. Adding `inline` to the builtin versions produced identical
parser and arithmetic loop assembly. On one Intel Mac the builtins cut L0 parsing time by 15% to 47%. The combined L1
changes cut parsing time by 23% to 39% and slice summation time by over 92%. Compiling generated L1 `std.text` took
roughly 5% to 18% longer in a small sample. Neither native compiler showed a reliable speedup. Use these measurements to
select workloads and evaluate tradeoffs, without setting machine-independent thresholds.

## ADR Impact

- Decision: Keep L0 arithmetic private to the single generated translation unit.
  - Scope: L0
  - Disposition: Covered by ADR
  - ADR: `l0/docs/decisions/0027-public-c-runtime-header.md`
  - Rationale: Both stages share the implementation header. Foreign C continues to consume declarations only.
- Decision: Allow generated L1 C to see the checked arithmetic bodies while keeping the exported runtime wrappers.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0027-runtime-archive-and-trace-selection-boundary.md`
  - Rationale: Document the narrow exception to the compiled runtime boundary and retain link-time variant selection.
- Decision: Deliver the arithmetic companion with the header set selected by an explicit L1 profile.
  - Scope: L1
  - Disposition: Covered by ADR
  - ADR: `l1/docs/decisions/0044-explicit-profile-artifact-authority.md`
  - Rationale: The profile owns its complete include tree. A compatible older profile can keep calling its archive.

## Scope and invariants

Each row covers `add`, `sub` and `mul`. The two L0 stages share three definitions. L1 owns twelve.

| Runtime | Promoted type | Helper names                          |
| ------- | ------------- | ------------------------------------- |
| L0      | `l0_int`      | `_rt_iadd`, `_rt_isub`, `_rt_imul`    |
| L1      | `dea_int`     | `_rt_iadd`, `_rt_isub`, `_rt_imul`    |
| L1      | `dea_uint`    | `_rt_uadd`, `_rt_usub`, `_rt_umul`    |
| L1      | `dea_long`    | `_rt_ladd`, `_rt_lsub`, `_rt_lmul`    |
| L1      | `dea_ulong`   | `_rt_uladd`, `_rt_ulsub`, `_rt_ulmul` |

- Preserve the promoted width and signedness, operand evaluation order and count, first failure and exact panic reason.
  In particular, unsigned subtraction below zero remains an underflow. Preserve compiler sequencing temporaries.
- Preserve signed negation via subtraction from zero and L1's subsequent `tiny` and `short` narrowing. Keep existing
  unsigned negation rules. A later conversion cannot change the type or absorb the failure of its operand.
- Leave constant evaluation, diagnostics, integer conversions, division, remainder, shifts, bounds checks, pointer
  modes, tracing and standard library contracts unchanged. No new CLI flag, `--unchecked-all`, forced inlining, LTO
  requirement, L2 implementation or L2 validation is in scope.

## Proposed amendment to L1 ADR-0027

At closure, amend [l1/docs/decisions/0027-runtime-archive-and-trace-selection-boundary.md][archive] in place. Keep its
original decision date and `Accepted` status. Update `Last edited`, link the closed plan under `Related Plans` and
refresh `Current Docs`. The following text is proposed for the affected sections.

### Decision

`dea_rt.h` continues to expose only declarations of checked arithmetic functions to ordinary C callers. The compiled
runtime boundary allows a narrow exception for generated L1 modules, including bundled library modules. They may opt in
to private `static inline` definitions of checked addition, subtraction and multiplication for `int`, `uint`, `long` and
`ulong`. The compiler requests these definitions before including `dea_rt.h`. A supporting header then includes
`dea_rt_arithmetic.h`. The companion ships with the toolchain and its names are private to the implementation.

Each operation has one stateless body. For example, a function-like macro redirects a generated `_rt_iadd(a, b)` call to
`_dea_inline_iadd(a, b)`. The exported `_rt_iadd` function in `dea_rt_math.c` forwards to that same body with
redirection disabled. Both paths preserve the same result and call the existing runtime panic routine on overflow. The C
compiler decides whether to inline each call.

The exception covers only these twelve operations. Conversions, panic reporting, allocation tracking, ARC and trace
instrumentation remain outside it. Extending the exception requires a separate architectural decision.

### Rationale

Seeing the checked operation lets the optimizer use facts from the caller. In the slice sum it can prove that
incrementing the index is safe while retaining the overflow check on the running total. Sharing each definition with its
archive wrapper keeps the two paths consistent without duplicating runtime state.

### Consequences

- Ordinary C calls, function addresses such as `&_rt_iadd` and previously compiled objects keep using the exported
  symbols with their existing signatures. Mixed objects retain the same calling convention.
- The driver still selects the matching archive or TinyCC objects at link time. Inline arithmetic leaves pointer modes,
  trace selection, caller locations and the runtime link requirement unchanged.
- New profiles carry the companion and track its contents. A compatible older `dea_rt.h` ignores the opt-in and leaves
  calls bound to the archive. A new profile missing its required companion fails validation.
- Replacing an archive alone cannot update arithmetic already compiled into a module. Rebuild affected generated
  objects, including bundled modules, when the companion changes.

## Implementation phases

### 1. Establish the behavior and implement the L0 path

1. Add level-owned boundary tests against independent integer arithmetic before changing the helpers. Feed runtime
   values through separately compiled inputs to prevent constant folding. Keep the two L0 stages on the same fixtures.
2. Keep the three existing `static` functions in `l0_runtime.h` and the current generated calls. Leave L0's public
   `dea_rt.h` untouched. Use the typed functions as the compiler-independent interface at both levels.
3. Use nested preprocessor guards. First check whether `__has_builtin` exists, then test `__builtin_add_overflow`,
   `__builtin_sub_overflow` and `__builtin_mul_overflow` independently. Unsupported or unknown operations use the
   original C99 body. Avoid compiler-brand assumptions and expressions that require an absent function-like macro to
   parse. Provide a private force-C99 define for tests, outside the CLI and public API.
4. Pass the already evaluated arguments and a pointer to a local of the exact result type. On overflow follow the
   existing panic path. Only return the local on success. Keep the generic checks ahead of any invalid signed operation,
   including division of a signed minimum by -1 in multiplication guards.

### 2. Share checked L1 bodies between generated code and the archive

1. Put each typed `static inline` definition under a distinct private name in `dea_rt_arithmetic.h`. Apply phase 1's
   per-operation selection independently in L1. Keep a single body per helper for both callers and wrappers.
2. Include the companion from `dea_rt_math.c` after the runtime declarations. Keep all twelve exported functions with
   their original signatures as forwarding wrappers. Keep casts, conversion intrinsics, panic reporting and other math
   functions out of the companion. Preserve the normal and traced symbol manifests.
3. Have `cem_emit_header` define a private opt-in immediately before including `dea_rt.h` for generated modules,
   including bundled library modules. A supporting `dea_rt.h` includes the sibling companion after the required types
   and panic prototypes and enables function-like aliases only for those generated calls. Emit the same `_rt_iadd(a, b)`
   expressions as today. Each alias forwards each parenthesized argument once.
4. Scope the opt-in to generated C. Protect runtime definitions from macro expansion and keep ordinary foreign C,
   function addresses and existing objects on the exported ABI. Check for collisions with generated identifiers. Use no
   global application or runtime compiler flag to enable the inline path. Preserve trace caller information, TinyCC
   object selection and the existing archive requirement.

### 3. Deliver and validate the L1 header set

- Add the companion to Make dependencies and header copying, bootstrap without a native runtime, install and
  distribution inventories, and the public include and runtime rebuild trees. Verify both copies match. Update
  preparation fixtures and documentation inventories that enumerate only `dea_rt.h` and `l1_real.h`.
- Track the companion as a dependency of generated objects, bundled modules and runtime wrappers. A change to this
  header alone must prevent stale managed reuse. Verify clean and warm builds, command-private preparation, and separate
  application and runtime options. Keep compatible cached inputs reusable.
- Copy and verify the companion in new explicit profiles. A relocated profile must work without the original checkout or
  cache. Detect missing or altered required files without borrowing a header from another installation or repairing a
  selected profile. Exercise `--gen`, compile-only, separate link, build and run.
- A compatible older header without opt-in support ignores the request and uses its archive. Test this with a header
  that already supports checked conversions. Test old generated C against the new runtime and link mixed objects.
  Distinguish a complete old header set from a damaged new one. Preserve the profile contract version only if
  compatibility is demonstrated under ADR-0044. Keep serialization versioning independent.

### 4. Document and verify adoption

Update both levels' C backend references, L1 runtime and profile documentation, and the installed header inventory. Give
every C definition, including inline bodies and wrappers, its own full Doxygen contract with matching prototype briefs.
At closure amend L1 ADR-0027 and link the closed plan from all three affected ADRs.

## Verification criteria

- Cover zero, extrema, high unsigned bits, adjacent valid and overflowing results, subtraction below zero and minimum
  times -1 in both orders. Add seeded differential cases, side effects, skipped expressions and competing failures.
  Compare values, panic reasons and failure order in default, basic and unchecked modes.
- Check L1 `uint + uint` versus `uint + int`, narrow negation and ADR-0071 conversion semantics. For runtime `int`
  operands in `dea::try_cast(a + b, byte)`, 255 plus 1 returns `null` and the maximum `int` plus 1 panics. Check `as`,
  `fits` and `saturate` with the same distinction and single evaluation.
- Exercise automatic and forced C99 paths on GCC and Clang, automatic fallback on TinyCC, and partial builtin
  availability. Verify the selected branches in generated C and runtime units. Run UBSan where supported. Compare inline
  calls with exported functions in normal, basic, unchecked and traced builds, including TinyCC raw objects.
- From `l0/` run `make test-extended`. From `l1/` use a freshly built L0 Stage 2 compiler and run `make test-ci` and
  `make test-productization-acceptance` with the required documentation artifact and fresh evidence directory. Include
  non-Darwin validation and record the actual compilers, versions and platforms. From the root run
  `python3 scripts/check_c_docs.py` and the ADR impact checks.
- Repeat the linked measurement procedure against a matching unmodified baseline. Inspect optimized helper calls,
  overflow branches and slice bounds. Measure all 15 operations, both L0 parsers, the four L1 parsers, the L1 slice sum
  and both native compilers. Check outputs, code size and compile cost. Investigate regressions before adoption and
  record uncertainty. Keep performance thresholds out of correctness tests.

[archive]: ../../../l1/docs/decisions/0027-runtime-archive-and-trace-selection-boundary.md
[conversions]: ../../../l1/docs/decisions/0071-integer-conversion-intrinsics.md
[investigation]: closed/2026-12-28-shared-checked-arithmetic-investigation-noref.md
[measurements]: attachments/2026-12-28-shared-checked-arithmetic-measurements.md
