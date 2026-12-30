# Bug Fix Plan

## Preserve loop backedges, type-only cleanup queries and bounded emission

- Date: 2026-12-30
- Status: Completed
- Title: Repair reachable loop updates, unevaluated operand liveness and repeated cleanup emission
- Kind: Bug Fix
- Severity: Critical
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: Independent review of the cleanup branches, header bindings and loop updates repair.
- Porting rule: Repair the L1-only unbraced loop regression first. For each shared contract, establish behavior in L0
  Stage 1, then match it in L0 Stage 2 and L1. Retain L0's block-only loop grammar.
- Target status:
  - L0 Stage 1: Implemented
  - L0 Stage 2: Implemented
  - L1 canonical compiler: Implemented
- Subsystem: Loop flow, cleanup reachability, intrinsic operand liveness, C emission and ARC
- Modules:
  - `l0/compiler/stage1_py/l0_check_expr.py`, `l0/compiler/stage1_py/l0_check_liveness.py`
  - `l0/compiler/stage1_py/l0_check_flow.py`, `l0/compiler/stage1_py/l0_check_state.py`
  - `l0/compiler/stage1_py/l0_analysis.py`, `l0/compiler/stage1_py/l0_backend_lowering.py`
  - `l0/compiler/stage2_l0/src/expr_types/`, `l0/compiler/stage2_l0/src/sem_context.l0`
  - `l0/compiler/stage2_l0/src/backend/lowering.l0`
  - `l1/compiler/src/expr_types/`, `l1/compiler/src/backend/lower.l0`
  - `l1/compiler/src/sem_context.l0`, `l1/compiler/src/locals.l0`, `l1/compiler/src/slice_lifetimes.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/type_checker/test_control_flow.py`
  - `l0/compiler/stage1_py/tests/backend/test_codegen_overflow_and_control_flow.py`
  - `l0/compiler/stage1_py/tests/backend/test_trace_arc.py`
  - `l0/compiler/stage2_l0/tests/expr_types_test.l0`, `l0/compiler/stage2_l0/tests/backend_test.l0`
  - `l0/compiler/stage2_l0/tests/l0c_stage2_arc_trace_regression_test.py`
  - `l0/compiler/stage2_l0/tests/fixtures/typing/`, `l0/compiler/stage2_l0/tests/fixtures/native.toml`
  - `l1/compiler/tests/expr_types_test.l0`, `l1/compiler/tests/backend_test.l0`
  - `l1/compiler/tests/slice_lifetimes_test.l0`, `l1/compiler/tests/l1c_arc_trace_regression_test.py`
  - `l1/compiler/tests/fixtures/typing/`, `l1/compiler/tests/fixtures/native.toml`
  - `l0/compiler/stage2_l0/scripts/run_native_fixtures.py`, `l1/compiler/scripts/run_native_fixtures.py`
  - `scripts/dea_tooling/native_fixtures.py`, `scripts/dea_tooling/cleanup_cases.py`
  - `scripts/tests/test_native_fixtures.py`
  - `l0/compiler/stage2_l0/tests/fixtures/backend_golden/null_forms_and_with/null_forms_and_with.golden.c`
- Related:
  - [work/plans/bug-fixes/closed/2026-12-29-shared-cleanup-branches-bindings-and-loop-updates-noref.md][cleanup-branches]
  - [work/plans/bug-fixes/closed/2026-12-29-shared-cleanup-operand-and-header-reachability-noref.md][cleanup-operands]
  - [docs/decisions/0012-shared-for-header-control-flow-liveness-and-cleanup-semantics.md][cleanup-adr]
  - [docs/decisions/0035-writable-storage.md][storage-adr]
  - [docs/specs/compiler/diagnostic-code-catalog.md][diagnostics]
- Repro: An inner L1 `for` with an unbraced `with` body loses a reachable outer update. Earlier inline cleanup rejects
  `sizeof` of an already dropped header pointer. Nested replacing returns duplicate cleanup emission exponentially.

## Summary

An unbraced L1 body lost a reachable update and leaked its allocation. All three compilers treated some type queries as
reads of dropped bindings and repeatedly emitted outer cleanup after a replacing return. The shared repair makes
successors, operand use and cleanup fallthrough explicit. Each pass still owns its state. See the
[verification gates](#implementation-sequence-and-gates) for reproducible checks.

## In scope

- **Reachability.** Only fallthrough advances a statement sequence. A loop update also accepts surviving continues to
  that loop. A warning about the next statement cannot cancel an edge to another destination.
- **Operand use.** Resolve the declaration and type independently of storage and liveness. A type query needs neither
  storage nor a live value. Replacing a whole local needs writable storage. Reading it, including to select a pointee,
  needs a live value. Only a completed whole-local store revives the binding, as specified by ADR-0035.
- **Cleanup.** Keep the pending exit separate from the outcomes of cleanup. Only fallthrough resumes it. A new transfer
  takes over the remaining unwinding on its path even if both transfers are returns.
- **Permanent regression coverage.** Keep focused cases in normal suites and generate a bounded, deterministic set of
  combinations in full validation. Derive expected results from the language rules independently of compiler output.

## ADR Impact

- Decision: Share semantic facts and composition rules across passes while keeping each pass's state independent.
  - Scope: Shared
  - Disposition: New ADR
  - ADR: `docs/decisions/0036-shared-flow-facts-and-cleanup-composition.md`
  - Rationale: This sets a durable boundary between analysis and its consumers across three compilers. ADR-0012 defines
    the language behavior but leaves the ownership of these decisions open.
- Decision: Preserve every reachable body backedge and evaluate header updates in their enclosing loop context.
  - Scope: Shared
  - Disposition: Covered by ADR
  - ADR: `docs/decisions/0012-shared-for-header-control-flow-liveness-and-cleanup-semantics.md`
  - Rationale: The existing decision defines header loop targets and requires all surviving continues to reach the
    update. L1's unbraced body syntax must obey the same flow contract.
- Decision: Type-only intrinsic operands require a valid type even when the binding has been dropped.
  - Scope: Shared
  - Disposition: Amend ADR
  - ADR: `docs/decisions/0012-shared-for-header-control-flow-liveness-and-cleanup-semantics.md`
  - Rationale: Clarify that unevaluated operands require neither initialized storage nor a live value, while preserving
    ordinary type errors and checks on evaluated operands.
- Decision: End the original cleanup traversal when a cleanup unconditionally replaces its pending exit.
  - Scope: Shared
  - Disposition: Covered by ADR
  - ADR: `docs/decisions/0012-shared-for-header-control-flow-liveness-and-cleanup-semantics.md`
  - Rationale: The existing fallthrough and replacement rules already require this boundary. Apply it to emission while
    preserving conditional continuations and ownership of saved return values.

## Pre-repair behavior and reproducers

The review used independently rebuilt current and preceding compiler trees on macOS x86-64 with Apple Clang 17. The
reproducers below define the expected behavior without depending on temporary review files.

### 1. L1 removes a reachable update

Save this source as `cleanup_update.l1` and run it from `l1/` with
`./build/dea/bin/l1c --run --trace-memory --trace-arc -Rp <source-directory> cleanup_update`.

```dea
module cleanup_update;

func main() -> int {
    let p: int*? = null;
    let i = 0;
    for (; i < 1; drop p) {
        i = i + 1;
        p = new int(3);
        if (i == 1) for (; true; continue) with (let guard = 0 => continue) {}
        break;
    }
    return 0;
}
```

The inner cleanup continues its own loop. The inner header update then continues the outer loop, whose update must drop
`p`. Before the repair, the unbraced body leaked four bytes and a counter variant observed zero updates. Bracing the
inner body restored the update. A warning flag escaped the direct body into the update and prevented capture of the
header's reachable `continue`. The backend then omitted the outer update.

### 2. Type-only cleanup still requires a live value

Check this module with both L0 compilers using an `.l0` file and with L1 using an `.l1` file.

```dea
module cleanup_query;

let seen = 0;

func query(v: int*?) -> int? {
    with (let guard = 0 => seen = sizeof(later), let later = v? => drop later) {}
    return seen;
}
```

All three compilers reported `TYP-0150` at `sizeof(later)` on the completed-header cleanup path. LIFO cleanup has
already dropped `later`, but its type remains available and `sizeof` reads no value. The partial-header path also needs
only that type. L1 reproduced the same liveness error with `v: int[3]*?` and `len(*later)`.

The handlers suppressed skipped-header guards while inference and replay still treated the operand as a read.

### 3. Replacing returns duplicate cleanup emission

Generate a function with nested `with` statements, one unconditional inline `return` per header and an innermost
`return 0`. At depth two the source has this shape.

```dea
module cleanup_returns;

func main() -> int {
    with (let first = 0 => return 1) {
        with (let second = 0 => return 2) { return 0; }
    }
}
```

Repeat at depths 3, 6, 9 and 12 and inspect `--gen --no-line-directives` output. Depth 12 has 13 source returns but
emitted 4,096 function return statements and approximately 1.87 MB of C with each compiler. Both native backends also
reproduced this growth with cleanup blocks. L0 Stage 1's cleanup-block output already grows linearly and serves as a
control.

The return-cleanup walker resumed its outer-scope traversal after an inner cleanup has emitted a replacing return and
recursively emitted those outer cleanups. Ordinary block truncation did not stop that original traversal.

## Shared design

**Resolve each local decision once in its source context.** Keep structured traversal. Each compiler provides common
operations for sequencing, joining alternatives, routing loop transfers and applying cleanup. These operations determine
which paths exist. Each pass supplies its own state and merge operation. The checker tracks live bindings, the slice
checker tracks backing storage and lowering owns C labels, temporaries and ARC values.

| Producer                   | Shared decision                                                                    | Consumers                                                                                 |
| -------------------------- | ---------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| Name resolution and typing | Which binding is selected, its type and whether an operand needs a value           | Storage checks, initial liveness, replay, propagation, startup, slice checks and lowering |
| Expression flow            | Which operands execute, including the evaluated part of a short-circuit expression | Propagation, startup, slice checks and lowering                                           |
| Statement flow             | Feasible successors, lexical jump target and whether control can fall through      | Statement sequences, loops, cleanup replay, startup, slice checks and lowering            |
| Header and cleanup flow    | Registered prefix on each exit and whether the incoming exit survives              | Liveness, startup, slice checks and lowering                                              |

Each compiler uses its existing analysis context. L1 keys settled statement outcomes by module, node and active cleanup
prefix. A reachable visit supersedes a dead visit. A fallthrough path survives a join with a transfer. Convergence and
typing-only checks do not publish reachability. Binding liveness still meets only at the destination of the
corresponding paths.

### Loop transfers

The first reproducer shows why the end of a statement sequence and the destination of a jump are separate facts.

| Operation                                | What reaches the next destination                                            |
| ---------------------------------------- | ---------------------------------------------------------------------------- |
| Inner `with` cleanup executes `continue` | No body fallthrough. One continue reaches the inner update.                  |
| Inner update executes `continue`         | The inner loop is no longer a target. One continue reaches the outer update. |
| Outer update executes `drop p`           | Release the allocation once, then test the outer condition again.            |

The three checkers derive unreachable warnings from the local sequence. A header can enter its body with no incoming
edge, so even multiple dead returns produce just one warning. A dead statement retains ordinary type checks. Loop
updates join body fallthrough with surviving continues after the body loop has ceased to be a target. L1 startup, slice
checks and lowering read the recorded reachability. The fixtures pair braced and direct bodies, a dynamic `while`, and a
`for` without an update with controls for reachable and dead updates.

### Operand evaluation

L0 uses the same bare `sizeof` rule for early propagation discovery, typing, liveness replay and emission. L1 resolves
the callee per prefix. Inference collects deferred local reads during a query. Fixed-array `len` and `sizeof` discard
them. A runtime length forwards them to an enclosing query or checks them once. Type and layout diagnostics remain
active. Liveness replay, propagation, startup, slice analysis and lowering respect the same unevaluated operands.

Each logical expression records its gate independently of the search for propagation. L1 shares that search with slice
analysis. Statement conditions retain the existing conservative proofs. The left operand of
`(touch() && false) && maybe()?` runs once and the final call never runs.

### Registration and replacement

In L1's `typing_with_prefix_ok` fixture, `scalar_return` starts with an outer `value` of 3. The first inline cleanup
assigns 7 to `value`. A later header item is `return maybe(gate)? => let value: int? = null`.

| Outcome                 | Registered cleanup in execution order                                | Observed outer value |
| ----------------------- | -------------------------------------------------------------------- | -------------------- |
| `?` propagates absence  | Only the earlier assignment runs.                                    | 7                    |
| Return operand succeeds | The new declaration shadows the outer binding before the assignment. | 3                    |

Each completed header item registers its cleanup. L1 records prefix reachability separately from the types used to lower
that prefix. Block cleanup also runs on a failed first initializer. Only block cleanup has initialized nullable slots
for skipped declarations. Its non-nullable storage guard remains conservative even on short-circuited branches.

Both forms report whether cleanup can fall through. A replacement unwinds from its own lexical site, releasing any
abandoned result. The original walker closes its C scope and restores the enclosing context. It emits remaining
releases, outer cleanups and a terminal transfer only on surviving paths. This includes normal exit, void and value
returns, both loop jumps and the failure arm of `?`. The success arm remains independent.

## Diagnostics and documentation

The [diagnostic catalog][diagnostics] retains `TYP-0062`, `TYP-0150`, `TYP-0156`, `TYP-0055`, `TYP-0311` and `TYP-0818`,
plus `TYP-0030` and `TYP-0031` warnings. No new code is required. The grammar, ownership and C-backend references
describe the affected rules in both levels. The native sweep is documented in
[CONTRIBUTING.md](../../../../CONTRIBUTING.md#native-fixture-validation-for-l0-and-l1).

## Regression coverage

### Focused cases

The six update controls share a dropped `p: int*`, an integer `seen` and a body that continues through cleanup. They
allow one iteration and vary only the cleanup transfer and the update.

| Update              | Cleanup continues the loop     | Cleanup breaks out of the loop   |
| ------------------- | ------------------------------ | -------------------------------- |
| `seen = sizeof(*p)` | Store the size of `int` once.  | Leave `seen` unchanged.          |
| `seen = *p`         | Report `TYP-0150` on the read. | Accept. The read never executes. |
| `seen = true`       | Report `TYP-0311`.             | Report `TYP-0311`.               |

Check diagnostic codes, counts and locations in the checker suites. Use the level-owned `typing_with_paths_ok` fixtures
for ordered effects and final values. Native samples and all three ARC harnesses already exercise them. Keep structural
C checks in the normal backend suites. A zero exit status and balanced trace alone cannot detect a skipped update or
duplicated unreachable code.

Test the shared operations directly as well. Swapping the order of visiting alternatives must preserve the joined state.
Replaying a settled loop must preserve its successors. A type query must leave the following operand's use unchanged. A
cleanup that falls through preserves its pending exit with the updated state. A replacement must discard the original
exit even if both have the same kind.

### Generated combinations

The matrix crosses legal choices within each family. In the combined control a dropped binding is queried in an outer
update reached through nested cleanup. Changing the inner header's `continue` to `break` bypasses the update.
Conditional inline cleanup uses propagation, since the inline grammar accepts simple statements. Cleanup blocks also
cover dynamic and statically true conditions.

| Family              | Vary together                                                                         | Check                                                                                                        |
| ------------------- | ------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| Loop routing        | L1 direct or braced body, inline or block cleanup, inner update `break` or `continue` | Destination, update count, ordered effects and allocation balance                                            |
| Binding use         | Skipped, dropped or revived binding, type query, whole-slot store or read             | Binding identity, exact diagnostic or value and absence of effects in queries                                |
| Header registration | Present or absent return operand, tagged or niche nullable, cleanup-local shadow      | Completed prefix, selected binding and effect order                                                          |
| Exit replacement    | Pending return or loop jump, conditional or unconditional cleanup, both cleanup forms | Surviving destination, result and release of abandoned owners                                                |
| Emission growth     | Depths 3, 6, 9 and 12, inline and block unconditional returns                         | One final transfer in the tested C function, one evaluation per marked return operand and linear site growth |

Use braced controls in L0. Compare equivalent spellings only when scope, registration and evaluation are unchanged. Keep
separate expected differences for skipped nullable block slots, L1 fixed-array `len`, runtime lengths and shadowing
callables. Exercise whole-slot assignment with success and propagation before revival.

Run generated cases with unfiltered `make test-native-fixtures FULL=1` in each level. This reaches both L0 compilers
through `test-extended` and L1 through `test-ci`. Keep sample and focused fixture selections bounded. Each level
supplies its own inputs and expected results. Generate into private temporary directories outside the checked-in
inventory. Batch compatible positive cases, isolate errors and run ownership cases with the level's trace checker.
Report a stable case name, compiler, source, expected and actual outcome, and a focused rerun command on failure.

## Implementation sequence and gates

The checks cover the original failures and their controls, startup and slice diagnostics, prefix-specific binding
identity, typed operands during replay, and the final emitted C. The Stage 2 `null_forms_and_with` golden changed by one
line. The unreachable return of the saved result after `return 2` disappeared. At depth 12 all three compilers now emit
about 9 KB for either reproducer. The marked programs check 13 evaluations in order and one function return. ADR-0012
clarifies the type-only operand rule.
[docs/decisions/0036-shared-flow-facts-and-cleanup-composition.md](../../../../docs/decisions/0036-shared-flow-facts-and-cleanup-composition.md)
records the shared analysis boundary.

The full fixture runs include the generated programs. Use `make test-native-fixtures FIXTURE=cleanup_matrix` to repeat
only these controls or append a case name such as `/depth_block_12`. An unfiltered sample or unrelated fixture selection
excludes the generated group.

### Focused checks

Record the selected C compiler paths and versions. Set `L0_CC`, `L1_CC` and `L1_RUNTIME_CC` explicitly. From `l0/`, use
`make install-dev-stage2` to build Stage 2 from Stage 1. From `l1/`, set `L1_BOOTSTRAP_L0C` to the absolute path of that
Stage 2 launcher and run `make build`. Rebuild affected downstream targets when their inputs change.

- In `l0/`, run `../.venv/bin/python -m pytest -q` with the three Stage 1 test paths listed above relative to `l0/`. Run
  `make test-stage2 TESTS="expr_types_test backend_test l0c_stage2_arc_trace_regression_test"`.
- In `l1/`, run
  `make test-compiler TESTS="expr_types_test slice_lifetimes_test backend_test l1c_arc_trace_regression_test"`. Explicit
  selection includes the ARC regression that normal discovery omits.
- In each affected level, run `make test-native-fixtures FIXTURE=typing_with_paths_ok` and the relevant generated cases.
  Validate program traces with that level's `check_trace_log.py`. Use the native virtual environment's
  `Scripts/python.exe` on Windows and GNU Make 4.3 or newer for L1 integration (`gmake` on macOS).

### Validation evidence

Validation ran on macOS x86-64 with GNU Make 4.4.1. The initial builds and generated C checks used `/usr/bin/clang`
(Apple Clang 17.0.0). Subsequent bootstrap and implementation harness runs also used `/usr/local/bin/tcc` (0.9.28rc) as
`L0_CC`. The external L1 bootstrap was the repository's `l0/build/dea/bin/l0c-stage2`. The final focused L1 checks used
a separate `L1_BUILD_DIR=build/cleanup` with `L1_CC` and `L1_RUNTIME_CC` set to Clang. The refreshed default build also
passed the warning and query controls. Commands below use the existing build when its inputs are unchanged.

Each level ran `make test-native-fixtures FULL=1`. The two-worker rerun includes the skipped-body warning controls at
both levels. Times cover the generated group only and include contention from concurrent suites.

| Target     | Checked-in inventory | Generated cases | Accepted | Rejected | Elapsed |
| ---------- | -------------------: | --------------: | -------: | -------: | ------: |
| L0 Stage 1 |                   94 |              58 |       50 |        8 | 24.29 s |
| L0 Stage 2 |                   94 |              58 |       50 |        8 | 26.40 s |
| L1         |                  234 |              68 |       56 |       12 | 29.87 s |

- `l0/` ran `make test-stage1` (1,849 passed), `make test-stage2` (60 passed, including triple bootstrap),
  `make test-stage2-trace` (34 passed) and `make check-examples` (8 passed). The workflow tests passed, including
  distribution and installation checks. Both L0 compilers accept the dropped-pointer query.
- `l1/` ran `make test-compiler` (105 passed), `make check-examples` (4 passed),
  `make test-compiler-trace TESTS="expr_types_test slice_lifetimes_test backend_test slice_trace_test"` (4 passed) and
  `make test-compiler TESTS=l1c_arc_trace_regression_test` (passed). The checker and its trace passed again with the
  final warning and join tests. The original direct and braced loops each executed one update and released one
  allocation. The checker reported `TYP-0055` and `TYP-0818` only for reachable unsafe updates.
- L1 `test-docgen`, `test-tooling`, `test-docker-wine-runner` and `test-productization` passed. The productization suite
  skipped 14 cases.
- The root command `.venv/bin/python -m pytest -n 0 -q scripts/tests` passed 718 checks with one skip.
  `python3 scripts/check_c_docs.py` found no errors. Linux and Windows native execution remain unverified locally. No L2
  validation or workflow dispatch was performed.

## Scope boundaries

Preserve source syntax, nullable representation, ABI, cleanup ordering and compiler CLI behavior. Keep the emission
repair focused on cleanup traversal and branch reachability. L2 catch-up, runtime API changes, unrelated optimizations,
remote operations and publication remain outside this plan.

[cleanup-adr]: ../../../../docs/decisions/0012-shared-for-header-control-flow-liveness-and-cleanup-semantics.md
[cleanup-branches]: 2026-12-29-shared-cleanup-branches-bindings-and-loop-updates-noref.md
[cleanup-operands]: 2026-12-29-shared-cleanup-operand-and-header-reachability-noref.md
[diagnostics]: ../../../../docs/specs/compiler/diagnostic-code-catalog.md
[storage-adr]: ../../../../docs/decisions/0035-writable-storage.md
