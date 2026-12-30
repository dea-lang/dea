# Bug Fix Plan

## Compose cleanup exits, Boolean proofs and speculative typing

- Date: 2026-12-30
- Status: Completed
- Title: Bound cleanup emission, preserve definite returns in C and isolate expression checking
- Kind: Bug Fix
- Severity: High
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: Review of the shared cleanup, loop backedge and type query repair.
- Porting rule: Establish the Boolean rules in L0 Stage 1, then match them in Stage 2 and L1. L1 owns the out-of-range
  `case` policy, strict return reproducer, contextual arrays, startup checks and slice lifetimes.
- Target status:
  - L0 Stage 1: Implemented
  - L0 Stage 2: Implemented
  - L1 canonical compiler: Implemented
- Subsystem: Expression checking, assignment, flow, cleanup, ownership and C lowering
- Modules:
  - `l0/compiler/stage1_py/l0_analysis.py`, `l0/compiler/stage1_py/l0_check_liveness.py`
  - `l0/compiler/stage2_l0/src/expr_types/`, `l0/compiler/stage2_l0/src/sem_context.l0`,
    `l0/compiler/stage2_l0/src/analysis.l0`
  - `l1/compiler/src/expr_types/`, `l1/compiler/src/sem_context.l0`, `l1/compiler/src/analysis.l0`,
    `l1/compiler/src/slice_lifetimes.l0`
  - `l1/compiler/src/backend/lower.l0`, `l1/compiler/src/backend/expr.l0`, `l1/compiler/src/backend/state.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/type_checker/test_control_flow.py`
  - `l0/compiler/stage2_l0/tests/c_emitter_test.l0`
  - `l0/compiler/stage2_l0/tests/backend_test.l0`, `l0/compiler/stage2_l0/tests/l0c_stage2_cleanup_policy_ice_test.py`
  - `l1/compiler/tests/expr_types_test.l0`, `l1/compiler/tests/backend_test.l0`, `l1/compiler/tests/c_emitter_test.l0`,
    `l1/compiler/tests/l1c_cleanup_policy_ice_test.py`
  - `l1/compiler/tests/fixtures/native.toml`, `l1/compiler/tests/fixtures/typing/`
  - `l1/compiler/tests/l1c_toplet_test.py`, `l1/compiler/tests/l1c_build_run_multi_cu_test.py`
  - `scripts/dea_tooling/cleanup_cases.py`, `scripts/dea_tooling/native_fixtures.py`,
    `scripts/tests/test_native_fixtures.py`
- Related:
  - [work/plans/bug-fixes/closed/2026-12-30-shared-cleanup-backedges-type-queries-and-emission-noref.md][previous]
  - [docs/decisions/0036-shared-flow-facts-and-cleanup-composition.md][flow]
  - [docs/decisions/0035-writable-storage.md][storage]
  - [l1/docs/decisions/0023-case-value-comparability-and-unreachable-arm-policy.md][case]
  - [l1/docs/decisions/0011-fixed-size-array-policy.md][arrays]
- Repro: Generate C for nested replacing `case` cleanups, compile `replace_known` with strict return checks, count
  Boolean proof work and check `binding_array_trial`.

## Summary

The checker owns feasible successors. Lowering represents those successors in C and manages each path's resources.
Expression checking publishes facts and value uses for the selected interpretation. The four repairs preserve assignment
order, existing warning policy, syntax and ABI.

## ADR Impact

- Decision: Use settled branch reachability to determine whether cleanup resumes a pending exit.
  - Scope: Shared
  - Disposition: Covered by ADR
  - ADR: `docs/decisions/0036-shared-flow-facts-and-cleanup-composition.md`
  - Rationale: The shared flow rule already requires lowering to stop on a replacement and preserve real fallthrough.
- Decision: Exclude impossible L1 case arms from dispatch and successor joins while retaining type checks.
  - Scope: L1
  - Disposition: Covered by ADR
  - ADR: `l1/docs/decisions/0023-case-value-comparability-and-unreachable-arm-policy.md`
  - Rationale: The existing policy defines range classification, warnings and definite return.
- Decision: Represent a proved terminal branch explicitly in generated C.
  - Scope: Shared
  - Disposition: Amend ADR
  - ADR: `docs/decisions/0036-shared-flow-facts-and-cleanup-composition.md`
  - Rationale: Document the obligation to make a source proof visible to the host compiler without replaying an exit.
- Decision: Compute each Boolean proof once in its resolution context and keep unknown distinct from missing.
  - Scope: Shared
  - Disposition: Amend ADR
  - ADR: `docs/decisions/0036-shared-flow-facts-and-cleanup-composition.md`
  - Rationale: Define reuse across traversal and replay while preserving the proof rules for each consumer.
- Decision: Isolate tentative expression checks from committed semantic effects.
  - Scope: Shared
  - Disposition: Amend ADR
  - ADR: `docs/decisions/0036-shared-flow-facts-and-cleanup-composition.md`
  - Rationale: Extend the existing restriction on speculative flow publication to deferred reads and expression facts.

## Findings and completed repairs

### A. Branch reach and cleanup emission

A skipped `case` arm contributed a spurious continuation to the backend's count. At depths 3, 6, 9 and 12 the unmarked
witness emitted 8, 64, 512 and 4,096 returns. The marked depth-3 test emitted eight calls instead of four.

L1 now finishes `if`, `case` and `match` with the owning statement's settled reach in the active registration context.
Only `REACH_TRANSFER` rules out an ordinary successor. A missing fallback can still permit fallthrough. The checker
retains source warnings and type errors for impossible arms. Startup analysis, slice analysis and lowering ignore
`REACH_DEAD` entries. Both C dispatch forms filter those arms before emitting labels or comparisons. The selector runs
once and a surviving arm owns its own scope.

The depth cases now emit one return each. The marked cases require exactly one evaluation of the old operand and each
replacement in order `0, depth, ..., 1`, result 1 and one `TYP-0111` per impossible arm. Controls cover narrow and wide
integers, named and imported constants, a missing default, real fallthrough, an exhaustive enum with a redundant
wildcard and owned strings.

### B. Definite returns visible to the host

The strict driver reported `L1C-0010` for the superseding `if (true) return 0;` after `return 7;`. The C condition
temporary left a syntactic path past the end of the function. For a proved condition, both C edges now finish evaluation
at the same label. The selected scoped branch runs unconditionally. Dynamic conditions keep both possible successors.
Terminal switches retain their existing unreachable marker. No return operand or cleanup needs to be replayed.

The native gate probes complete and incomplete non-void functions once per selected host. Strict selection is
independent of the depth check. The driver reproducer now returns zero. Clang and GCC compiled the known and dynamic
branches and exhaustive match with `-std=c99 -O0 -Werror=return-type -c`. TinyCC accepted the incomplete control with a
warning, so the runner reports that limitation and retains the other checks.

### D. Array shape and query evaluation

The original loop update reported two `TYP-0150` errors for the same `p` in `len(slice(*new int[1]([*p])))`. Nested
trials could report four. A scalar element type has no row-fill alternative and now needs no trial. Multidimensional
constructors try the outer literal first. A rejected trial selects a broadcast row.

A trial borrows declarations, reads enclosing metadata and owns private expression tables, diagnostics and deferred
uses. It cannot change binding identity, exposure, field order or slice and Boolean facts in the parent. Structured
cleanup restores the parent and frees all temporary storage. The chosen interpretation uses the same compatibility rules
and checks omitted defaults. Runtime queries forward its reads once. Type-only queries discard them. Liveness replay
still checks each evaluated use against the new incoming state.

The checker fixture covers single and distinct reads, exact spans, nested queries and trials, an evaluated sibling, both
array shapes, a skipped slot and a continue overridden by a break. Existing default tests check `TYP-0819` and recovery.
Runtime checks distinguish a broadcast row from an outer literal with zero padding.

### C. Boolean work per resolution context

The dynamic 64-term chain took 3,969 Stage 1 proof computations. All three compilers now compute each requested operand
proof once per analysis and context, including unknown results. Prefixes retain access to enclosing declarations while
Boolean lookup stays within the exact prefix. L1 keeps conservative statement proofs separate from the facts that
control logical right operands. In `a && false && true`, the inner conjunction excludes the last operand while the
statement rule remains conservative.

For both operators the normal tests require 29, 61 and 125 actual computations at 16, 32 and 64 terms. The final binary
node and rightmost leaf are never requested as gates. Repeated requests add no work. The native tests also count stored
unknowns. The timing check uses 240 operands in an inline cleanup and remains informational. Additional runtime checks
alternated partial and complete registrations in both orders. Swapping the outer and shadowing Boolean values changed
which prefix executed the calls for both operators. The outer values used module variables in L0 and constants in L1.

## Combination coverage

`cleanup_matrix` now has 107 cases per L0 stage and 278 in L1. Each L0 compiler executes 99 and rejects eight. L1
executes 163, accepts 87 check-only modules and rejects 28. Each target checks the expected results independently.

- The 192 assignment routes across the three compilers cover four pending outcomes, two cleanup forms, two jumps and
  three updates, with braced bodies at both levels and direct bodies in L1. Each tests both presence and absence. The
  caller drops the supplied object once. A projected string store separately checks selection, RHS and cleanup effects
  on success and each propagation path.
- The 96 L1 startup modules cross both jumps and header targets, both forms, three enclosing contexts and four uses.
  Exactly 12 must reject the unfinished binding. Swapping the feasible `case` jump separately controls `TYP-0055`,
  `TYP-0818` and `TYP-0150`. A partial registration also combines a Boolean shadow, nested type queries and an evaluated
  sibling.

The existing [docs/specs/compiler/diagnostic-code-catalog.md][diagnostics] applies unchanged.

## Verification commands

Use GNU Make (`gmake` on macOS), the shared virtual environment and explicit `L0_CC`, `L1_CC` and `L1_RUNTIME_CC`. From
`l0/` run `make install-dev-stage2`. From `l1/` set `L1_BOOTSTRAP_L0C` to the absolute path of
`l0/build/dea/bin/l0c-stage2` and run `make build`. Rebuild after relevant changes. Use a fresh output directory when
changing host compilers.

From the root run `.venv/bin/python -m pytest -q scripts/tests/test_native_fixtures.py` for generator and host probe
changes. Use the following commands from `l0/` for the shared expression and ownership checks.

```sh
../.venv/bin/python -m pytest -q \
    compiler/stage1_py/tests/type_checker/test_control_flow.py \
    compiler/stage1_py/tests/backend/test_codegen_overflow_and_control_flow.py \
    compiler/stage1_py/tests/backend/test_trace_arc.py
make test-stage2 TESTS="expr_types_test backend_test c_emitter_test l0c_stage2_cleanup_policy_ice_test l0c_stage2_arc_trace_regression_test"
make test-native-fixtures FIXTURE=cleanup_matrix
```

From `l1/` run the affected checker, backend and trace suites. The ARC regression needs explicit selection.

```sh
make test-compiler TESTS="expr_types_test backend_test slice_lifetimes_test l1c_arc_trace_regression_test"
make test-compiler-trace TESTS="expr_types_test backend_test slice_lifetimes_test slice_trace_test"
make test-native-fixtures FIXTURE=cleanup_matrix/replace_known
make test-native-fixtures FIXTURE=cleanup_matrix
```

For a focused rerun use `make test-native-fixtures FIXTURE=cleanup_matrix/depth_case_12` for A,
`FIXTURE=cleanup_matrix/return_branches` for B and `FIXTURE=cleanup_matrix/binding_array_trial` for D. The normal
backend tests and the Stage 1 control-flow tests count Boolean work for C. See
[CONTRIBUTING.md](../../../../CONTRIBUTING.md#native-fixture-validation-for-l0-and-l1) for the selection rules.

### Validation evidence

Validation ran on macOS x86-64 with GNU Make 4.4.1. `L0_CC=/usr/local/bin/tcc` (0.9.28rc) built the L0 bootstrap and L1
implementation tests. L1 used the rebuilt Stage 2 launcher above with `L1_CC` and `L1_RUNTIME_CC` set to
`/usr/bin/clang` (Apple Clang 17.0.0). The additional strict check used `/opt/local/bin/gcc-mp-15` (GCC 15.3.0). Both
strict hosts rejected the incomplete control and accepted the three generated programs in separate directories. For the
driver check, run the following from `l1/` with the reproducer in `$src/witness.l1`.

```dea
module witness;
func main() -> int {
    with (let x = 1) { return 7; } cleanup { if (true) return 0; }
}
```

```sh
./build/dea/bin/l1c --run --no-managed-stdlib --runtime-lib "$PWD/build/dea/lib" \
    --runtime-include "$PWD/build/dea/include" --c-options -Werror=return-type -Rp "$src" witness
```

- The root native runner tests passed 55 checks. The full `.venv/bin/python -m pytest -q scripts/tests` passed 721 with
  one skip.
- The focused L0 checks passed 156 Stage 1 tests and five Stage 2 suites, including the emitter and cleanup policy
  checks. `make test-extended` passed 1,853 Stage 1 tests with two skips, 60 Stage 2 tests including triple bootstrap
  and 34 Stage 2 traces. Both stages ran the full native inventory of 94 fixtures and the generated cases, with 183
  executions each. Examples, docgen, compiler flags and distribution checks passed. After a sandbox denial on the shared
  uv cache, the distribution and trace targets ran with cache access, retaining the completed gates on the same inputs.
- The L1 focused compiler checks passed, including the explicitly selected ARC regression. All four focused traces
  reported zero leaked objects and strings. `make test-native-fixtures FULL=1` covered 235 inventory fixtures (90
  compiled, 145 rejected) plus the generated cases, with 378 total executions.
- L1 `make test-extended` passed 114 docgen tests and 104 of 105 normal compiler cases on the first run. The sandbox
  denied a loopback socket bind. `make test-compiler TESTS=process_runtime_test` passed with loopback access on the same
  inputs. The remaining targets passed separately, including the native sample, four examples, six Docker/Wine runner
  tests, 53 tooling tests and 289 productization tests with 14 skips.

The median of three 240-term `--check` runs for `&&` and `||` respectively was 0.245 and 0.248 seconds for Stage 1,
0.093 and 0.082 for Stage 2 and 0.138 and 0.152 for L1. Only the computation counts gate the tests. Linux and Windows
execution remain unverified locally.

## Scope boundaries

Preserve syntax, diagnostic meanings, statement flow policy, evaluation order, ABI and runtime behavior. The linear
emission bound applies to the single surviving replacement path in A. Distinct reachable paths may require distinct
code. Keep L1-specific language features in L1. L2 catch-up, a new intermediate representation, global optimizations,
release work and remote operations are outside this plan.

[arrays]: ../../../../l1/docs/decisions/0011-fixed-size-array-policy.md
[case]: ../../../../l1/docs/decisions/0023-case-value-comparability-and-unreachable-arm-policy.md
[diagnostics]: ../../../../docs/specs/compiler/diagnostic-code-catalog.md
[flow]: ../../../../docs/decisions/0036-shared-flow-facts-and-cleanup-composition.md
[previous]: 2026-12-30-shared-cleanup-backedges-type-queries-and-emission-noref.md
[storage]: ../../../../docs/decisions/0035-writable-storage.md
