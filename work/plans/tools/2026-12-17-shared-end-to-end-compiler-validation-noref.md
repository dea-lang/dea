# Tool Plan

## Validate accepted Dea programs through native compilation

- Date: 2026-12-17
- Status: Draft
- Title: Compile every positive typing and semantics fixture to a C99 object and verify selected program behavior
- Kind: Tooling
- Priority: High
- Scope: Shared
- Subsystem: Compiler test runners, fixture inventories, native compilation and CI
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: The L0 diagnostic inventory comparison and L1 generated-C and compile-only tests provide the starting points.
- Porting rule: Share the validation procedure. Each level owns its fixtures, expectations, runtime inputs and test
  integration. Run the L0 inventory independently through both stages.
- Target status:
  - L0 Stage 1: Pending
  - L0 Stage 2: Pending
  - L1 canonical compiler: Pending
- Modules:
  - `l0/Makefile`, `l0/compiler/stage2_l0/scripts/run_tests.py`
  - `l1/Makefile`, `l1/compiler/scripts/run_tests.py`, `l1/compiler/scripts/test_runner_common.py`
  - `scripts/`, `CONTRIBUTING.md`, `MONOREPO.md`
- Test modules:
  - `l0/compiler/stage2_l0/tests/fixtures/typing/`, `l0/compiler/stage2_l0/tests/fixtures/semantics/`
  - `l0/compiler/stage2_l0/tests/diagnostic_inventory_parity_test.py`
  - `l0/compiler/stage2_l0/tests/l0c_codegen_test.py`, `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`
  - `l0/compiler/stage1_py/tests/backend/test_runtime_pointer_validation.py`
  - `l1/compiler/tests/fixtures/typing/`, `l1/compiler/tests/fixtures/semantics/`
  - `l1/compiler/tests/l1c_compile_only_test.py`, `l1/compiler/tests/l1c_generated_c_identity_test.py`
  - `l1/compiler/tests/integer_boundary_runtime_test.py`, `l1/compiler/tests/runtime_pointer_validation_test.py`
  - `l1/compiler/tests/l1c_build_run_multi_cu_test.py`, `scripts/tests/`
- Related:
  - [work/plans/features/2026-12-17-shared-language-safety-model-noref.md][safety]
  - [docs/decisions/0027-validation-ownership-and-dependency-routing.md][ownership]
  - [docs/specs/compiler/cli-contract.md][cli]
  - [l1/docs/reference/separate-compilation.md][compilation]
- Repro: Start with L0 `typing_binding_identity_ok` and L1 `typing_large_int_ok` and `slice_lifetime_ok`. Check each
  module, generate C and compile the translation unit to an object without requiring an entry point.

## Summary

A successful semantic check establishes acceptance. Native compilation also checks C syntax, type dependencies and
literal representations. Execution can catch silent changes in values, ordering and cleanup. Priority is High because
the recent fixes exposed gaps at each boundary, and a general check can catch the same failures in new fixtures.

## ADR Impact

- Decision: Keep compiler conformance tests in the owning level and validate shared harness utilities separately.
  - Scope: Repository/tooling
  - Disposition: Covered by ADR
  - ADR: `docs/decisions/0027-validation-ownership-and-dependency-routing.md`
  - Rationale: Existing validation ownership and CI routing already cover this division of responsibilities. L0 can
    exercise both of its stages without reading successor inputs.

## Fixture inventory and native compilation

1. Enumerate source files under each level's typing and semantics fixture trees, including nested dependencies. Maintain
   reviewed expectations for accepted entries, accepted entries with warnings, rejected entries and support modules.
   Record the module root, imports and any execution expectations. Associate support files with their consuming cases
   and include every independently accepted module in object coverage.
2. Check discovery against the inventory. Fail on missing, duplicate, stale or unclassified entries and unreferenced
   support files. Never infer expected success from a filename suffix or the compiler's current exit status. Preserve
   existing negative diagnostics and L0 parity assertions. Both stages rejecting a positive must fail the gate.
3. Use the current checkout's compilers and isolated temporary output directories. For each positive run `--check`, then
   `--gen` with the same inputs. Require successful status, expected Dea diagnostics and a nonempty C file. Compile with
   the selected host toolchain, the matching runtime headers, required platform flags and `-std=c99 -c`. Require a fresh
   object. Keep host warnings separate from Dea diagnostics. Modules without `main` are eligible.
4. For L1, generate each selected source module with its declared dependencies. Supply verified provider interfaces in
   dependency order for `--compile --keep-c` cases. Retain the existing interface, generated-C identity and multi-module
   link tests. Keep L0 Stage 1 and Stage 2 results separate.
5. Report level, stage where applicable, fixture, phase, command, status and diagnostics on failure. Provide a focused
   rerun by fixture name or relative path. Record host compiler path and version, discovered and compiled counts,
   execution counts and elapsed time per target.

## Behavioral coverage

Use the initial guarantee inventory from [work/plans/features/2026-12-17-shared-language-safety-model-noref.md][safety].
Reuse the existing regressions and add focused tests for uncovered guarantees. Check independently specified outcomes.

| Area                            | Expected observations                                                                      |
| ------------------------------- | ------------------------------------------------------------------------------------------ |
| Integer boundaries and literals | Exact values and selected branches, overflow diagnostics or named runtime failures         |
| Evaluation and propagation      | Written order, single evaluation, skipped effects and cleanup after partial acquisition    |
| Initialization and aggregates   | Invalid defaults rejected, valid values preserved, dependent C types compiled              |
| ARC and ownership               | Balanced traces, correct replacement and release of owned strings and containers           |
| Pointer validation              | Defined failures for invalid provenance, release or tracked access in the applicable modes |
| L1 arrays and slices            | Correct element values, rejected escapes and defined bounds failures                       |

Run representative valid programs in default checked, basic and unchecked modes. Run failure probes in isolated
subprocesses only where the contract guarantees detection. Assert the expected failure category and termination. Use
supported checked trace and sanitizer configurations separately. Do not rely on address reuse or execute an invalid
pointer access with its required protection disabled.

## Test integration

| Gate                     | Required coverage                                                                     |
| ------------------------ | ------------------------------------------------------------------------------------- |
| Each level's `make test` | Inventory consistency, a small object sample and selected behavioral checks           |
| L0 `make test-extended`  | Complete positive inventory for both stages and the existing trace sweep              |
| L1 `make test-ci`        | Complete positive inventory for the canonical compiler and existing exhaustive checks |
| Native CI                | The owning level's full gate using the existing platform and compiler matrix          |

Seed the local object sample with the reproduction cases and `semantics/ok_main` at each level. Keep full sweeps out of
the fast path. Document focused commands and compare local and full gate costs before and after integration. Keep common
helper tests in `scripts/tests/`. Preserve existing CI routing, bootstrap selection and artifact acceptance.

## Verification criteria

- Exercise inventory errors, unexpected rejection, malformed C, a missing object and a wrong runtime result. Verify each
  failure identifies the target, fixture and phase. Include warning-only, dependency and no-entry-point controls.
- Verify the fast and full selections independently. Every positive must produce an object on each applicable target.
  Record coverage against the guarantee inventory, including remaining gaps and their disposition.
- Run the repository helper tests and the level-local gates. Record available Linux, macOS and Windows evidence and
  identify outstanding native coverage explicitly. Simulated path checks do not establish native Windows results.
- Keep newly discovered compiler defects in separate bug-fix plans. Preserve the expected outcomes. No L2 work, compiler
  CLI changes, diagnostic assignments or new language semantics are in scope.
- At closure, link the closed plan from ADR-0027 and update the companion plan reference when either plan moves.

[cli]: ../../../docs/specs/compiler/cli-contract.md
[compilation]: ../../../l1/docs/reference/separate-compilation.md
[ownership]: ../../../docs/decisions/0027-validation-ownership-and-dependency-routing.md
[safety]: ../features/2026-12-17-shared-language-safety-model-noref.md
