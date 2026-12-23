# Tool Plan

## Validate accepted Dea programs through native compilation

- Date: 2026-12-23
- Status: Completed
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
  - L0 Stage 1: Implemented
  - L0 Stage 2: Implemented
  - L1 canonical compiler: Implemented
- Modules:
  - `l0/Makefile`, `l0/compiler/stage2_l0/scripts/run_native_fixtures.py`
  - `l1/Makefile`, `l1/compiler/scripts/run_native_fixtures.py`
  - `scripts/dea_tooling/native_fixtures.py`, `CONTRIBUTING.md`, `MONOREPO.md`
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

## Implementation and evidence

The level adapters select the checkout compilers, runtime inputs and host toolchain. Each level maintains
`tests/fixtures/native.toml` under its compiler test tree. The common runner checks module declarations, ordered imports
and provider closure before filtering. Accepted modules require the recorded warning multiset at both check and
generation. A rejected module requires status 1 and its recorded error. The existing diagnostic inventory and recovery
tests retain their additional assertions.

L1 source checking needs a source provider for `mixed.facade`. Its added counterpart has the same public fingerprint as
the original interface fixture. The mixed-resolution analysis test still requires an interface-backed facade and a
source-backed enum. Twelve modules, including transitive providers, also use strict separate compilation with verified
interfaces and retained-C comparison.

| Target     | Discovered | Positive | With warnings | Negative | Sample objects | Full program runs |
| ---------- | ---------: | -------: | ------------: | -------: | -------------: | ----------------: |
| L0 Stage 1 |         80 |       31 |             9 |       49 |              4 |                61 |
| L0 Stage 2 |         80 |       31 |             9 |       49 |              4 |                61 |
| L1         |        204 |       77 |            17 |      127 |              5 |                97 |

Warning cases are a subset of positives. Execution counts include normal programs, isolated failure processes and one
checked trace control per target. The L0 sample runs `ok_main`. L1 also runs `slice_lifetime_ok`. See
[CONTRIBUTING.md][contributing] for the selectors.

### Guarantee coverage

- All targets run nonconstant integer limits, zero divisors, narrowing and missing optional values and pointers. Valid
  controls run in checked, basic and unchecked modes. Stage 1 arithmetic code generation now requires C output.
- Existing constructor, wide literal and ordering suites cover defaults, exact values and branch behavior. Both native
  compilers now trace the original evaluation-order programs through failed propagation and partial cleanup.
- A rehash forces a raw move of owned keys. The borrowed value remains caller-owned after map destruction. A separate
  parent/child check reads the child after dropping the parent and verifies both releases in the trace.
- Base-access, string write, release-family and foreign registration probes run only with tracking. Full checks also
  exercise interior bounds, alignment and access after unregistration. Each panic needs the named reason and abort
  termination. L0 vector bounds and aliasing now run through both compilers. Sanitizer probes stay separate.
- L1 covers negative and past-end array and slice indices, range bounds, the empty end slice, effectful base/index
  order, reverse array destruction and floating infinity and NaN. Existing lifetime tests cover rejected escapes.
- The tests make no inference about arbitrary external pointer lifetime or address reuse. Native Linux and Windows
  evidence remains for the existing CI matrix. No CI dispatch, compiler semantics or L2 changes are part of this work.

### Verification on 2026-12-23

On macOS x86_64 the complete fixture sweep passed with both `/usr/bin/clang` (Apple Clang 17.0.0) and
`/usr/local/bin/tcc` (TinyCC 0.9.28rc). Set `L0_CC` and `L1_CC` to select the host and use the checkout's matching
runtime inputs. Apple Clang built the development toolchains. TinyCC used the specialized L1 runtime objects.

- `.venv/bin/python -m pytest -q -rs -n 0 scripts/tests` passed 693 tests, including 27 harness checks. The existing L0
  cleanup test skipped its inapplicable `clean-runtime` case.
- L0 `make test-extended` passed 1,782 Stage 1 cases, 60 Stage 2 cases, the full fixture sweep, examples, workflow
  checks and all 34 trace cases.
- L1 `make test-ci` passed 113 normal cases including CI-only tests, the full fixture sweep, examples, tooling,
  productization (289 passed, 14 skipped), environment integration, 53 default trace cases and 15 child fixtures. The
  existing slow parent trace exclusion remains in effect.
- Negative harness controls verified duplicate, missing, stale and unclassified entries, rejection by both targets,
  missed warnings, malformed or absent C, missing objects, retained C mismatches, wrong exits and unrelated panics.
  Positive controls include warning-only modules, nested providers and translation units without an entry point.
- The focused commands and the Make gate selections were checked independently. The new tests exposed no compiler
  defects requiring a separate plan.

The previous gates had no inventory phase. With the existing builds, the new phase added the following wall time in a
sample run followed by a full run per level. These are incremental measurements while other suites were active. They
exclude bootstrap, changes within existing tests and unrelated gate work.

| Target     | Before | Sample |     Full |
| ---------- | -----: | -----: | -------: |
| L0 Stage 1 |    0 s | 6.29 s |  83.25 s |
| L0 Stage 2 |    0 s | 3.58 s |  45.39 s |
| L1         |    0 s | 5.96 s | 163.97 s |

Use the per-target elapsed times from `make test-native-fixtures` and `make test-native-fixtures FULL=1` to repeat the
measurement. The full phase replaces the sample in the exhaustive gate.

[cli]: ../../../../docs/specs/compiler/cli-contract.md
[compilation]: ../../../../l1/docs/reference/separate-compilation.md
[contributing]: ../../../../CONTRIBUTING.md#native-fixture-validation-for-l0-and-l1
[ownership]: ../../../../docs/decisions/0027-validation-ownership-and-dependency-routing.md
[safety]: ../../features/2026-12-17-shared-language-safety-model-noref.md
