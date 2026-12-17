# Feature Plan

## Define the Dea safety model for L0 and L1

- Date: 2026-12-17
- Status: Draft
- Title: Specify existing safety guarantees, runtime checks and caller obligations for L0 and L1
- Kind: Feature
- Priority: High
- Scope: Shared
- Subsystem: Language semantics, runtime safety and public documentation
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: Accepted shared decisions and the current language, ownership and runtime contracts of each level.
- Porting rule: State common guarantees once. Apply the same L0 contract to both stages and identify L1 extensions
  explicitly.
- Target status:
  - L0 Stage 1: Pending
  - L0 Stage 2: Pending
  - L1 canonical compiler: Pending
- Modules:
  - `docs/specs/language/safety-model.md` and `docs/reference/safety.md` (planned)
  - `README.md`, `l0/README.md`, `l1/README.md`, `docs/README.md`
  - `l0/docs/reference/design-decisions.md`, `l0/docs/reference/ownership.md`
  - `l1/docs/reference/design-decisions.md`, `l1/docs/reference/ownership.md`
- Test modules:
  - `l0/compiler/stage1_py/tests/backend/test_runtime_pointer_validation.py`
  - `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`, `l0/tests/fixtures/`
  - `l1/compiler/tests/runtime_pointer_validation_test.py`, `l1/compiler/tests/slice_lifetimes_test.l0`
  - `l1/compiler/tests/l1c_build_run_multi_cu_test.py`, `l1/compiler/tests/fixtures/`
- Related:
  - [docs/decisions/0002-arc-ownership-model.md][arc]
  - [docs/decisions/0010-checked-runtime-pointer-access-validation.md][checks]
  - [docs/decisions/0030-valid-default-initialization.md][defaults]
  - [docs/decisions/0031-expression-evaluation-order.md][order]
  - [docs/decisions/0032-string-vector-ownership.md][vectors]
  - [l1/docs/decisions/0010-unsafe-marker-and-raw-pointer-indexing.md][unsafe]
  - [work/plans/tools/2026-12-17-shared-end-to-end-compiler-validation-noref.md][validation]

## Summary

The public design goal is that operations have a defined result, are rejected at compile time or produce a named runtime
failure. The conditions behind that goal are spread across language references, runtime modes and library contracts.
Priority is High because readers need to know which obligations they retain, and compiler tests need an independent
statement of the expected behavior.

## ADR Impact

- Decision: Establish one normative safety model for the guarantees shared by L0 and L1 and define its relationship to
  level-specific contracts.
  - Scope: Shared
  - Disposition: New ADR
  - ADR: `docs/decisions/`
  - Rationale: A single authority for the scope of the public safety claim gives future language and runtime changes a
    common baseline. Existing decisions retain their detailed rules and rationale.

## Guarantee inventory

Start with a table in this plan. For each rule record the source contract, applicable levels, preconditions, observable
result or failure, enforcement point, remaining caller obligations and a test or explicit coverage gap per target. Once
the initial inventory is available, test development under
[work/plans/tools/2026-12-17-shared-end-to-end-compiler-validation-noref.md][validation] can proceed alongside the
specification review.

| Area                          | Questions the specification must answer                                                                       |
| ----------------------------- | ------------------------------------------------------------------------------------------------------------- |
| Arithmetic                    | Which overflows, shifts, divisions and conversions fail? How does L1 floating point differ?                   |
| Initialization and optionals  | Which omitted values are valid? How do presence, injection, propagation and unwrapping behave?                |
| Evaluation and cleanup        | Which operands execute, in what order, and which resources are released on early exit or partial acquisition? |
| Ownership                     | Who releases heap objects, raw storage, strings, container elements and borrowed resources?                   |
| Pointer access                | Which checks cover provenance, extent, alignment, writeability, release and allocation family?                |
| L1 arrays and slices          | What is checked statically about backing storage and dynamically about bounds?                                |
| Unsafe and foreign operations | Which contracts apply to raw indexing, unsafe calls, foreign lifetimes, registration and external code?       |
| Failure behavior              | Which violations produce diagnostics, named runtime failures or outcomes outside the stated guarantees?       |

## Specification and guide

1. Write the versioned specification for the current development tree. Link to detailed level rules, and distinguish
   them from the common contract. Identify guarantees that depend on the standard library, a matching runtime or
   external code. Resolve contradictory descriptions against accepted decisions and regression evidence.
2. Compare generated programs in default checked, `--check-basic` and `--unchecked` modes. Separate pointer tracking
   from static checks, checked integer operations, ARC and structured cleanup. Distinguish the compiler executable's own
   build profile from the mode selected for its output.
3. Explain exact-base and interior-pointer checks, bounded quarantine, address reuse and the single-threaded tracker
   assumption. Describe the lifetime and extent obligations of foreign registration. Explain that L1 permits ordinary
   callers to invoke an `unsafe func` and that the caller must satisfy its preconditions.
4. Write a short guide using checked examples. Follow a copied string and an aliased pointer across `drop`, trace
   partial acquisition through `with` and `?`, and contrast a valid L1 slice with a rejected escape. Show how to select
   a checking mode and interpret a diagnostic. Label invalid uses without executing unprotected accesses.
5. Keep the design goal in the root and level READMEs. State its scope beside it, including mode-dependent pointer
   checks and caller obligations. Link the guide and specification from those introductions, the documentation index and
   the ownership and design references. Preserve the distinction between released and development behavior.

## Boundaries and verification

- Preserve existing semantics, APIs, runtime defaults and diagnostic codes. Track any implementation defect separately.
  Exclude L2 and new safety mechanisms.
- Review every inventory row against both L0 stages and the L1 compiler where applicable. Identify the responsible test
  and expected observation, or record the precise gap and its disposition. The companion tooling plan owns new compiler
  coverage. Keep the normative text independent of test filenames.
- Compile and run valid guide examples with the applicable compilers. Check rejection examples for the documented
  reason. Verify links, version dates, Markdown formatting and consistent wording of the safety claim.
- At closure, add the shared ADR, index entry and links to the closed plan and current specification. Update the
  companion plan's links when either plan moves.

[arc]: ../../../docs/decisions/0002-arc-ownership-model.md
[checks]: ../../../docs/decisions/0010-checked-runtime-pointer-access-validation.md
[defaults]: ../../../docs/decisions/0030-valid-default-initialization.md
[order]: ../../../docs/decisions/0031-expression-evaluation-order.md
[unsafe]: ../../../l1/docs/decisions/0010-unsafe-marker-and-raw-pointer-indexing.md
[validation]: ../tools/2026-12-17-shared-end-to-end-compiler-validation-noref.md
[vectors]: ../../../docs/decisions/0032-string-vector-ownership.md
