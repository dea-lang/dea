# Bug Fix Plan

## Preserve loop backedges, type-only cleanup queries and bounded emission

- Date: 2026-12-30
- Status: Draft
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
  - L0 Stage 1: Pending
  - L0 Stage 2: Pending
  - L1 canonical compiler: Pending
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
  - `scripts/dea_tooling/native_fixtures.py`, `scripts/tests/test_native_fixtures.py`
- Related:
  - [work/plans/bug-fixes/closed/2026-12-29-shared-cleanup-branches-bindings-and-loop-updates-noref.md][cleanup-branches]
  - [work/plans/bug-fixes/closed/2026-12-29-shared-cleanup-operand-and-header-reachability-noref.md][cleanup-operands]
  - [docs/decisions/0012-shared-for-header-control-flow-liveness-and-cleanup-semantics.md][cleanup-adr]
  - [docs/decisions/0035-writable-storage.md][storage-adr]
  - [docs/specs/compiler/diagnostic-code-catalog.md][diagnostics]
- Repro: An inner L1 `for` with an unbraced `with` body loses a reachable outer update. Earlier inline cleanup rejects
  `sizeof` of an already dropped header pointer. Nested replacing returns duplicate cleanup emission exponentially.

## Summary

Fix three independently reproduced cleanup defects. The L1 update regression silently changes results and can omit a
required `drop`, which determines Critical severity. The remaining defects reject valid type-only queries in all three
compilers and generate exponentially repeated unreachable cleanup code. Those two defects also reproduce before the
cleanup branches and loop updates repair.

**Establish composable contracts across all affected passes.** Audit each producer and consumer in each compiler,
including paths that currently work. Consolidate duplicate decisions. Test each rule alone and in combination with the
others. The [implementation sequence](#implementation-sequence-and-gates) keeps every earlier check active.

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
  - ADR: `docs/decisions/`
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

## Current state and reproducers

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
`p`. The preceding compiler produces one allocation and one drop. The current compiler exits successfully with a
four-byte object leak. A counter variant produces one update with the preceding compiler and zero with the current
compiler. Bracing the inner `with` body restores the expected behavior.

`etc_check_loop_iteration` carries `next_stmt_unreachable` out of a direct body into the update. Exit capture can then
discard the header's reachable `continue`. The enclosing update receives no recorded backedge and is permanently marked
in `dead_statements`, which the backend consumes to omit it.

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

All three compilers report `TYP-0150` at `sizeof(later)` on the completed-header cleanup path. LIFO cleanup has already
dropped `later`, but its type remains available and `sizeof` reads no value. The partial-header path also needs only
that type. L1 reproduces the same liveness error with `v: int[3]*?` and `len(*later)`.

The intrinsic handlers suppress skipped-header access guards while ordinary inference and liveness-only replay still
visit the operand as a value use.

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

Repeat at depths 3, 6, 9 and 12 and inspect `--gen --no-line-directives` output. Depth 12 contains 13 source returns but
emits 4,096 function return statements and approximately 1.87 MB of C with each compiler. Both native backends also
reproduce this growth with cleanup blocks. L0 Stage 1's cleanup-block output already grows linearly and serves as a
control.

The return-cleanup walker resumes its outer-scope traversal after an inner cleanup has emitted a replacing return and
recursively emitted those outer cleanups. Ordinary block truncation does not stop that original traversal.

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

Use the existing analysis contexts in each compiler. Key facts by module and node, with the owning `with` and registered
prefix where applicable. A provisional loop iteration can refine its own state. Only settled analysis publishes
reachability to later passes. A statement is globally dead only if no relevant context reaches it. Keep the state
carried by each exit separate until the corresponding paths join.

### Loop transfers

The first reproducer shows why the end of a statement sequence and the destination of a jump are separate facts.

| Operation                                | What reaches the next destination                                            |
| ---------------------------------------- | ---------------------------------------------------------------------------- |
| Inner `with` cleanup executes `continue` | No body fallthrough. One continue reaches the inner update.                  |
| Inner update executes `continue`         | The inner loop is no longer a target. One continue reaches the outer update. |
| Outer update executes `drop p`           | Release the allocation once, then test the outer condition again.            |

- Use the sequencing and joining rules illustrated by L1's `sl_append` and `sl_loop`. Start alternatives from the same
  input. Join only feasible paths to the same destination. A binding is live there only if live on every incoming path.
- Derive update entry from body fallthrough and surviving continues. Restore the enclosing loop context before checking
  header jumps. Confine unreachable warnings to their statement sequence. Keep type checking active on dead paths
  without exporting liveness changes or transfers.
- Keep startup checks, slice checks and C emission consistent with the settled flow. Add controls where a reachable
  update reads an unfinished module binding or stores a local slice into caller storage, plus truly dead counterparts.
- Pair braced and unbraced L1 bodies, including header `break` and `continue`. Check a dynamic `while` and a `for`
  without an update followed by an outer transfer for state escaping the body. These are inspection risks. Use braced
  controls in both L0 stages.

### Operand evaluation

- Classify operand use during typing. Preserve resolution, type errors and layout checks. L0 recognizes bare `sizeof`.
  L1 resolves the callee and records the decision for the exact cleanup prefix. Propagation, startup and slice analysis
  already consult `analysis_is_unevaluated_call`. Liveness replay currently descends into every call. Use the same
  decision in replay and lowering, including outside cleanup. L0's early propagation scan must use the same
  bare-intrinsic rule as typing before the declaration, assignment or registration takes effect.
- In L1, infer a `len` operand once. Defer storage and liveness checks until its type is known. Discard these uses for
  fixed arrays. For runtime lengths, forward them to any enclosing query or check them once. In `sizeof(p) + *p` after
  `drop p`, only the second use reads the dropped pointer.
- Keep short-circuit decisions separate from type-only operands. Record each relevant Boolean result, including unknown,
  in its own context even when a propagation search stops at an earlier `?`. Reuse it in startup and slice checks. In
  `(touch() && false) && maybe()?`, evaluate `touch()` once and skip `maybe()?`.
- Keep string and slice lengths, evaluated call arguments and calls through shadowing locals subject to ordinary
  liveness and skipped-header checks. Restore all checking state after nested queries.

### Registration and replacement

In L1's `typing_with_prefix_ok` fixture, `scalar_return` starts with an outer `value` of 3. The first inline cleanup
assigns 7 to `value`. A later header item is `return maybe(gate)? => let value: int? = null`.

| Outcome                 | Registered cleanup in execution order                                | Observed outer value |
| ----------------------- | -------------------------------------------------------------------- | -------------------- |
| `?` propagates absence  | Only the earlier assignment runs.                                    | 7                    |
| Return operand succeeds | The new declaration shadows the outer binding before the assignment. | 3                    |

- Record registration at completion of each header item. Expose both return edges to replay, startup and slice checks
  even though they have the same transfer kind. Use explicit reachability instead of inferring it from a type or
  name-resolution entry. A cleanup block also runs on failure of the first initializer.
- Keep the check for available header storage separate from execution. Preserve the existing conservative guard for
  non-nullable block slots even when short-circuiting prevents a propagation exit. Only block cleanup may use a skipped
  nullable slot initialized to `null`. Both forms can query the type.
- Apply the rule illustrated by L1's `sl_cleanup`. Keep the pending exit outside the sequence. Run registered cleanups
  in reverse order while reachable. Route any replacement from its own lexical site.
- Return whether the original path survives from both cleanup forms to every caller. If it ends, stop the original
  traversal before emitting further releases, outer cleanups or the original return or jump. Apply this to normal scope
  exit, value and void returns, propagation failure and both loop jumps. Always restore compiler state and close emitted
  C scopes.
- Preserve the success continuation of `?` and fallthrough from conditional cleanup. A transfer emitted in one branch
  must not suppress another reachable branch. In L1, distinguish `if (true) return 1;` from a dynamic condition. Only
  the latter has a feasible implicit fallthrough path.
- Release abandoned ARC return values and exited-scope owners exactly once. Preserve lexical loop boundaries, LIFO
  registration order, partial-header metadata and owners outside the selected loop target.

## Diagnostics and documentation

Reuse the live catalog assignments for `TYP-0062`, `TYP-0150`, `TYP-0156`, `TYP-0055`, `TYP-0311` and `TYP-0818`.
Preserve `TYP-0030` and `TYP-0031` source warnings where applicable. These repairs require no new codes or reserved
ranges. Recheck the catalog during implementation and keep real type errors visible in unreachable updates and
unevaluated operands.

Update both levels' grammar, ownership and C-backend references alongside the affected rules. Document the full sweep
and focused reproduction in [CONTRIBUTING.md](../../../CONTRIBUTING.md#native-fixture-validation-for-l0-and-l1). At
closure, amend ADR-0012 for type-only uses of dropped bindings and link this closed plan. Record the shared analysis
boundary in the next available shared ADR, index it and link it to the closed plan and current references.

## Regression coverage

### Focused cases

Keep the three reproducers. Combine their rules in a loop with a dropped `p: int*`, an integer `seen` and a body that
continues through cleanup. Allow one iteration. Change only the cleanup transfer and the update.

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

The previous reviews ran 36 and 80 combinations per compiler but missed the interaction between an unbraced L1 body and
a jump from its update. Generate small families with explicit expectations. Cross the choices within each row where
legal. Include a case combining all three rules, with a dropped binding queried in an outer update reached through
nested cleanup. Change the inner header's `continue` to `break` and verify that the outer update no longer executes.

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

**Advance one rule at a time.** Add each failing test and its passing control before changing the compiler. For a shared
rule, take the producer and its consumers through L0 Stage 1, L0 Stage 2 and L1 before starting the next rule. Remove
the superseded decision at each consumer. Keep each compiler's representation local.

**Each gate is cumulative.** Run the new cases, earlier passing cases and relevant assignment controls on rebuilt
targets. Compare diagnostics, ordered effects, results and ownership against explicit expectations. Investigate any new
difference before continuing. Reduce a failing generated case to a permanent focused test. Keep outstanding baseline
failures visible until their step fixes them.

1. **Establish the baseline.** Rebuild all targets. Trace each fact in the shared design from its producer to every
   consumer. Reproduce the three failures and record the passing counterparts, including braced loops, evaluated reads,
   whole-slot revival, propagation before a store and borrowed ARC values. Confirm that each new assertion detects its
   intended failure. Check depth growth on generated C before compiling large cases. Set up deterministic case selection
   and reporting here, then add each family alongside the rule it exercises.
2. **Restore the missing L1 update.** Isolate statement-sequence warnings from transfer capture. Route loop edges
   through the settled successor decisions and migrate startup, slice checks and lowering together. The original loop
   and braced control must each update once and release one allocation. A replacement break must bypass the update.
   Reachable unsafe startup reads and slice stores must report `TYP-0055` and `TYP-0818` at the expected sites. Dead
   counterparts contribute neither diagnostic nor transfer. Verify shared loop behavior against both L0 stages.
3. **Separate operand use from value liveness.** Use the resolved operand classification in typing, replay and each
   consumer of expression effects. Both cleanup forms must accept dropped and skipped operands of `sizeof` and L1
   fixed-array `len` without executing calls or `?`. The evaluated sibling, shadowing callable and runtime-length
   controls must retain their errors. Check the six update cases above, including `TYP-0311` on a dead update.
4. **Share registration and cleanup outcomes.** Derive reachable prefixes from completed items and evaluated exits.
   Migrate replay, startup, slice checks and lowering to the same registration facts. Verify 7 and 3 in the shadowing
   case, the correct binding on each path, `TYP-0156` for unavailable storage and `TYP-0150` or `TYP-0062` for dropped
   reads. Check return replacing return, both outcomes of a dynamic cleanup and propagation during a pending assignment.
5. **Bound cleanup emission.** Change the walkers and all callers that emit the final transfer together. In a marked
   variant of the depth-`d` reproducer, count exactly `d + 1` marker calls and one final return inside the generated
   function. Compile as C99 and observe markers `0, d, d - 1, ..., 1` and result 1 for both cleanup forms. Check
   conditional and mixed exits separately. Require balanced traces for abandoned heap strings, loop exits and both
   nullable representations.
6. **Verify the combinations.** Exercise the complete set through the full fixture runners. Check the mixed nested-loop
   case on all applicable targets. Compare the final consumers with the baseline inventory. Confirm that no pass still
   derives the same decision independently. Run the final suites and record per-target evidence before closure.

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

### Final validation

- From `l0/`, run `make test-stage1`, `make test-stage2`, `make test-stage2-trace`, `make check-examples` and
  `make test-native-fixtures FULL=1`. Stage 2 validation includes triple bootstrap.
- From `l1/`, run `make test-compiler`, `make test-native-fixtures FULL=1`, `make check-examples` and
  `make test-compiler-trace TESTS="expr_types_test slice_lifetimes_test backend_test slice_trace_test"`. Include
  `make test-compiler TESTS="l1c_arc_trace_regression_test"` on the final build.
- From the root, run `.venv/bin/python -m pytest -n 0 -q scripts/tests` for shared runner changes. Cover full, sample
  and focused selection, reproducible failure reports and per-target isolation. Record generated case counts and elapsed
  time per compiler.
- Exercise native Linux, macOS and Windows validation through the existing level workflows and record any unavailable
  platform coverage explicitly. From the root, run `python3 scripts/check_adr_impact.py --all-active` while maintaining
  the plan and the required staged document checks before a separately requested commit.

## Scope boundaries

Preserve source syntax, nullable representation, ABI, cleanup ordering and compiler CLI behavior. Keep the emission
repair focused on cleanup traversal and branch reachability. L2 catch-up, runtime API changes, unrelated optimizations,
remote operations and publication remain outside this plan. This draft records future implementation and validation.

[cleanup-adr]: ../../../docs/decisions/0012-shared-for-header-control-flow-liveness-and-cleanup-semantics.md
[cleanup-branches]: closed/2026-12-29-shared-cleanup-branches-bindings-and-loop-updates-noref.md
[cleanup-operands]: closed/2026-12-29-shared-cleanup-operand-and-header-reachability-noref.md
[diagnostics]: ../../../docs/specs/compiler/diagnostic-code-catalog.md
[storage-adr]: ../../../docs/decisions/0035-writable-storage.md
