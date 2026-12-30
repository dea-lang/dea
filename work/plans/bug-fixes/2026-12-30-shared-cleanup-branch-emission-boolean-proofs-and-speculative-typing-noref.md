# Bug Fix Plan

## Compose cleanup exits, Boolean proofs and speculative typing

- Date: 2026-12-30
- Status: Draft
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
  - L0 Stage 1: Pending
  - L0 Stage 2: Pending
  - L1 canonical compiler: Pending
- Subsystem: Expression checking, assignment, flow, cleanup, ownership and C lowering
- Modules:
  - `l0/compiler/stage1_py/l0_analysis.py`, `l0/compiler/stage1_py/l0_check_expr.py`,
    `l0/compiler/stage1_py/l0_check_liveness.py`
  - `l0/compiler/stage1_py/l0_check_flow.py`, `l0/compiler/stage1_py/l0_backend_lowering.py`
  - `l0/compiler/stage2_l0/src/expr_types/`, `l0/compiler/stage2_l0/src/sem_context.l0`,
    `l0/compiler/stage2_l0/src/backend/lowering.l0`
  - `l1/compiler/src/expr_types/`, `l1/compiler/src/sem_context.l0`, `l1/compiler/src/locals.l0`,
    `l1/compiler/src/slice_lifetimes.l0`
  - `l1/compiler/src/backend/lower.l0`, `l1/compiler/src/backend/expr.l0`, `l1/compiler/src/c_emitter/declarations.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/type_checker/test_control_flow.py`,
    `l0/compiler/stage1_py/tests/backend/test_codegen_overflow_and_control_flow.py`
  - `l0/compiler/stage2_l0/tests/expr_types_test.l0`, `l0/compiler/stage2_l0/tests/backend_test.l0`
  - `l1/compiler/tests/expr_types_test.l0`, `l1/compiler/tests/backend_test.l0`,
    `l1/compiler/tests/slice_lifetimes_test.l0`
  - `l0/compiler/stage2_l0/tests/fixtures/typing/`, `l1/compiler/tests/fixtures/typing/`
  - `scripts/dea_tooling/cleanup_cases.py`, `scripts/dea_tooling/native_fixtures.py`,
    `scripts/tests/test_native_fixtures.py`
- Related:
  - [work/plans/bug-fixes/closed/2026-12-30-shared-cleanup-backedges-type-queries-and-emission-noref.md][previous]
  - [docs/decisions/0036-shared-flow-facts-and-cleanup-composition.md][flow]
  - [docs/decisions/0035-writable-storage.md][storage]
  - [l1/docs/decisions/0023-case-value-comparability-and-unreachable-arm-policy.md][case]
  - [l1/docs/decisions/0011-fixed-size-array-policy.md][arrays]
- Repro: Generate C for nested replacing `case` cleanups, compile `replace_known` with strict return checks, count
  Boolean proof work and check the dropped pointer in the loop update below.

## Summary

A valid L1 program with 12 nested cleanups can emit 4,096 returns and 11.5 MB of C. Severity is High because adding a
few more cleanups can make compilation impractical. The review also found three regressions. A valid return fails strict
C builds, logical chains take quadratic work, and one dropped read can produce two errors.

Keep three decisions independent. The checker determines possible successors. Lowering represents those successors in C
and owns the resources along each path. Expression checking publishes facts and value uses only for the chosen
interpretation. Keep the structured passes and the existing evaluation order for assignment.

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

## Reproducers and acceptance criteria

These are review baselines. Use a separate module per case. For each L1 example, start `witness.l1` with
`module witness;`. From `l1/`, set `src` to the directory containing the file. For A wrap the nested statements in
`func main() -> int`.

```sh
./build/dea/bin/l1c --gen --no-line-directives -Rp "$src" witness
./build/dea/bin/l1c --run --c-options -Werror=return-type -Rp "$src" witness
./build/dea/bin/l1c --check -Rp "$src" witness
```

Use the first command for A, the second for B and the third for C and D.

### A. Impossible arm in a replacing cleanup

Start with `return 0;`. Wrap it at depths 3, 6, 9 and 12 using fresh header names at each level.

```dea
with (let x: byte = 0) {
    return 0;
} cleanup {
    case (x) { 256 => { return 42; } _ => { return 1; } }
}
```

With `--gen --no-line-directives`, the affected function contains 8, 64, 512 and 4,096 returns respectively.
`be_emit_case_stmt` counts a skipped arm as a possible continuation. Each nesting level emits the outer cleanups twice.

Require one terminal return in that function at every depth. In a marked variant use `mark(0)` for the pending operand
and `mark(i)` for the replacement at depth `i` (outermost 1). Require exactly `depth + 1` emitted calls, execution in
order `0, depth, ..., 1`, result 1, and one `TYP-0111` warning per impossible arm. Count sites inside the named
function. Whitespace, indentation and the module entry bridge must not affect the count.

### B. Definite return in C

```dea
func main() -> int {
    with (let x = 1) { return 7; } cleanup { if (true) return 0; }
}
```

L1 proves the transfer and removes the old return. Clang still sees a path past the condition temporary.
`--run --c-options -Werror=return-type` fails with `L1C-0010`. Require successful compilation at `-O0`, result 0, one
evaluation of each operand and no return of the superseded value. Keep the existing `replace_known` control.

### C. Repeated Boolean proofs

In `func f(a: bool) -> bool`, initialize `ok` to true, assign `ok = a && a && ...` in an inline cleanup and return `ok`
afterwards. Repeat with `||`. At 240 terms, median `--check` time rose from 0.11 s to 2.93 s in L1 and 0.071 s to 0.82 s
in L0 Stage 2 on the review host. Each binary node walks its already checked left subtree again. Require linear proof
work in the number of nodes and edges per context. Use timings only as supporting evidence.

### D. Deferred reads during array selection

```dea
func main() -> int {
    let p = new int(0);
    drop p;
    let n = 0;
    for (let i = 0; i < 1; n = len(slice(*new int[1]([*p])))) {
        i = 1;
        with (let g = 0 => continue) {}
    }
    return n;
}
```

L1 checks the literal against a candidate shape and then checks the chosen shape. Both visits append the same reference
to `pending_value_uses`. Runtime `len` flushes both. Require exactly one `TYP-0150` at the `p` in `[*p]`. With two
distinct dropped reads require two locations. Use check-only fixtures for these invalid programs.

## Implementation sequence and verification gates

Start each change with its failing test and a passing control. Keep each repair and its tests together. Run the matching
focused commands below at each gate. After each step rerun the previous gates on affected targets. Stop on any new
diagnostic, changed effect order, lost transfer, unbalanced trace or breached work bound. Rebuild consumers whenever
their inputs change.

### 0. Establish independent evidence

Reproduce A through D on the current tree. Record the bootstrap, compiler paths and versions, warnings, counts and exit
status. Use depth 3 or 6 to demonstrate A before running larger cases. Preserve the existing passing controls for direct
and braced loop bodies, assignment revival, shadowed intrinsics, propagation and abandoned ARC results.

**Gate.** Each failing assertion identifies its own cause. A runtime result alone cannot detect duplicated dead C. A
diagnostic's presence alone cannot detect duplicate reports. Keep baseline failures out of unrelated green commits.

### 1. Share branch outcomes in L1

Use the checker as the authority for arm viability and whole-statement reach. Read the result through
`analysis_statement_reach`. Keep the existing distinction between definite return and other transfers. In the exact
module, statement and cleanup prefix, compose alternatives as follows.

| Input                    | Effect on the successor                                               |
| ------------------------ | --------------------------------------------------------------------- |
| Dead arm                 | Type-check and retain source diagnostics. Contribute no runtime edge. |
| Feasible transfer        | Route the state to its return or lexical loop target.                 |
| Feasible fallthrough     | Join the state at the following statement.                            |
| Possible unmatched input | Include the implicit fallthrough path.                                |

`REACH_DEAD` describes entry. `REACH_TRANSFER` describes an entered statement with no ordinary successor. `REACH_NEXT`
allows continuation. Absence of evidence cannot prove a transfer. Publish settled visits only. Keep partial
registrations separate from the complete header. Union paths reaching the same context.

- Have `if`, `case` and `match` use one rule to finish a branch group. Pass the owning statement identity to lowering.
  Replace counts of emitted arms with the group's settled outcome. Handle a missing fallback, a redundant wildcard and a
  dispatch with only a live default. Preserve the existing exhaustiveness rules.
- Keep C representation choices in `backend/expr.l0` and `backend/lower.l0`. Use the checker's viable arms for both
  comparison chains and switches. Evaluate the scrutinee once even if all explicit values are impossible. Preserve exact
  integer range checks. Never emit an out-of-range label or narrowing conversion for an impossible arm.
- Use the same feasible alternatives in liveness, startup and slice analysis. Each owns its state and joins only at a
  common destination. Keep the pending exit outside the cleanup sequence. Only fallthrough resumes it. Close lexical
  scopes on every path. Release an abandoned owned result once on its replacement path.

**Gate A.** Add normal checker and backend tests, then extend `check_growth` and the generated depth cases. Meet all
counts in A. Move the impossible arm before and after a viable arm. Test a named out-of-range constant, a real
fallthrough, no default, a default alone after filtering, exhaustive `match` and a dynamic branch. An ill-typed dead arm
still reports its type error. Verify that only feasible arms affect startup reads, slice escape and loop updates.
Include an owned scrutinee or result and triage its trace.

### 2. Carry terminal flow through C generation

Use the same branch outcome to finish the C construct. Keep source reachability separate from whether C syntax already
closes every path. When exactly one alternative is possible, evaluate the controlling expression once, including calls,
`?`, short-circuit effects and temporary cleanup, then emit the selected scoped body unconditionally. For dynamic
dispatch retain all feasible branches. Where a proved terminal join still has a syntactic C path, use the existing
`cem_emit_unreachable_marker` only at that impossible join. Require positive proof before emitting `DEA_UNREACHABLE`.
Never manufacture a default return, repeat cleanup or suppress the host warning.

**Gate B.** Exercise known true, known false with an `else`, a returning dynamic pair and a dynamic fallthrough that
must resume the original return. Check side effects, owned strings and loop jumps. Cover both ordinary functions and
cleanup. Compile the focused generated C as C99 with `-O0 -Werror=return-type -c` on Clang and GCC. Also run the driver
reproducer. Require both the strict build and the ordinary execution to succeed.

In `native_fixtures.py`, select strict checking independently of the depth field, including single-case reruns. Probe
the selected host once with the same flags. A complete non-void function must compile and an incomplete non-`main`
function must fail for the intended warning. Require that capability on the Clang/GCC gate. Report an unsupported host
explicitly and keep structural, runtime and trace checks active there. Test both probe outcomes in
`scripts/tests/test_native_fixtures.py`. Scope the extra flags to the check.

### 3. Isolate L1 array shape selection

Resolve array shape, operand evaluation and path-specific liveness separately. A tentative shape check may read
committed facts and use private intermediate results. Only its choice of shape escapes. Keep the outer-array preference
and the existing row-fill fallback.

- Give `etc_check_array_constructor_arg` a nested scope for a trial. Keep its writes local and discard them on success,
  rejection and early error. Check the selected shape once in the parent context, including contextual conversions,
  omitted-element defaults and error recovery. Use the same compatibility rules in both passes.
- Audit the writes reachable through `etc_check_array_literal_expr_mode`, conversion and writable-storage checks. Route
  trial writes to a private list of uses and temporary metadata that can read through to the parent. Restore the
  previous context on every exit and free owned values. Include diagnostics, contextual types, resolutions, intrinsic
  and Boolean facts, binding identities, exposure flags and slice metadata. Keep trial storage proportional to its
  changes. Diagnostic suppression alone cannot isolate writes. Avoid copying the entire analysis or deduplicating final
  diagnostics by name or location.
- Each query owns its deferred uses. Intrinsic `sizeof` and fixed-array `len` retain the selected type and discard value
  uses. String and slice lengths forward selected uses once to the enclosing query or check them in source order. Calls
  through a shadowing name retain ordinary evaluation. Loop replay checks live reads against the new incoming state
  without publishing another copy of the selected interpretation.

**Gate D.** Assert exact codes, counts and spans in `expr_types_test.l0`. Check one and two real reads, a live control,
an outer literal, a row fill, nested trials, a failed candidate, invalid padding and an unrelated sibling error. Verify
that entering and leaving a probe preserves the parent's pending list and facts. Cross runtime `len` with an enclosing
`sizeof`, fixed-array `len`, a skipped header slot and both surviving and overridden continues. Use the isolated marked
diagnostic runner for the single-site case and checker tests for multiple locations. Check that the selected shape alone
determines the generated initializer and that slice and startup checks still see evaluated operands.

### 4. Compute Boolean proofs once per context

Apply the shared rule to Stage 1, Stage 2 and L1 in order. Separate proof availability from the three truth outcomes. A
cached unknown is a completed answer. A missing entry permits computation. Use the expression identity within its module
and current resolution context, including the owning `with` and registered prefix. Keep tentative answers inside the
trial from step 3. Isolating those writes first prevents speculative answers from becoming reusable cache entries. End
reuse at the analysis boundary.

Compute a parent from child facts. A first request may fill missing children on demand, since L0 can inspect propagation
before ordinary inference. Later visits reuse the facts, including during liveness replay. Check Stage 1's `ChainMap`
and Stage 2's fallback lookup so a partial prefix cannot inherit an unrelated full-header answer. Preserve fallback for
declarations outside cleanup where required.

Keep L1's conservative statement-condition proof separate from the proof that gates the right operand of `&&` or `||`.
Currently `etc_statement_condition` and `etc_known_bool` both write the same map. Give the two answers distinct keys or
fields. Let `sl_condition` read statement facts and let `analysis_contains_try`, `startup_expr` and
`be_emit_condition_branch` read operand facts. Preserve each level's supported constant forms. A known result for
`touch() && false` still requires the left call. A skipped right operand creates no propagation edge. Keep storage
guards and type checks for unevaluated source where required.

**Gate C.** Count visits that actually compute a proof, including unknowns. Instrument the Stage 1 helper in pytest and
use internal per-analysis counters with the native `bt_analyze_sources` helpers. Keep instrumentation out of the CLI. On
left-associated chains of 16, 32 and 64 terms require at most one computation per node, context and proof kind, and
bounded child lookups per edge. Assert that required gates were computed, including a stored unknown. Repeating a
request adds zero computations. Cross both operators with literals, dynamic locals, nested negation and equality, a
skipped `?`, an evaluated left call and an inline shadow present in only one prefix. Reverse the order of prefix visits.
Check identical outcomes, fresh liveness on replay and no stale proof across compilations. Repeat the 240-term
measurement outside the pass gate.

### 5. Verify the combinations and close the plan

Extend the deterministic `cleanup_matrix` with bounded combinations. Generate expected results from source rules
independently of compiler agreement. Keep small witnesses in the normal suites. Name each generated case, retain its
source on failure and print a focused rerun command. Use braced bodies at both levels and direct bodies in L1.

| Combination                                                                                                | Required observation                                                                                                               |
| ---------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| Pending return, break or continue through inline and block cleanup                                         | A replacing jump reaches its lexical loop. Only surviving continues and body fallthrough run its update, exactly once.             |
| Dropped `p`, cleanup assignment `(p) = candidate?`, update reads `*p`, writes `*p` or queries `sizeof(*p)` | Presence revives only the chosen slot. Absence runs outer cleanup with the old state. A query never revives it.                    |
| Projected assignment with `?` in selection or RHS                                                          | Select once before the RHS. Failure skips replacement. Preserve prior effects, backing checks and ARC balance.                     |
| Impossible case arm, known or dynamic cleanup branch and an enclosing loop update                          | Only the surviving route contributes a startup dependency, a slice store or a dropped read. Check the opposite route too.          |
| Partial header, Boolean shadow and nested type query                                                       | Each registration prefix sees its own binding. Type-only operations add no read or propagation. A runtime sibling still evaluates. |

Recreate the review's 192 runtime cases. Cross two cleanup forms, four body outcomes (fallthrough, break, continue,
return), two cleanup jumps and three updates (read, projected write, type query). This gives 48 cases per L0 compiler
and 96 in L1 with both body styles. Exercise present and absent candidates in each case. Bound the loop in the body so a
missing update yields a failing value. Have the caller release the supplied object once.

For L1 startup, cross the two cleanup forms and jumps with both inner header jumps, three contexts (direct loop,
conditional loop, loop in cleanup of a pending return) and four uses of a later binding (read, `sizeof`, slice length,
fixed-array length). In these 96 check-only cases the outer update reads the unfinished binding only when both jumps
continue and the use evaluates its operand. Pair the unsafe paths with slice escape controls.

Check return values, ordered effects, diagnostics, C structure and balanced ownership separately. Preserve the meanings
in [docs/specs/compiler/diagnostic-code-catalog.md][diagnostics]. Reuse `TYP-0111`, `TYP-0150`, `TYP-0156`, `TYP-0311`,
`TYP-0055`, `TYP-0818` and `TYP-0819`. A host compile failure still reports `L1C-0010`. No new codes or reservations are
needed.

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
make test-stage2 TESTS="expr_types_test backend_test l0c_stage2_arc_trace_regression_test"
make test-native-fixtures FIXTURE=cleanup_matrix
```

From `l1/` run the affected checker, backend and trace suites. The ARC regression needs explicit selection.

```sh
make test-compiler TESTS="expr_types_test backend_test slice_lifetimes_test l1c_arc_trace_regression_test"
make test-compiler-trace TESTS="expr_types_test backend_test slice_lifetimes_test slice_trace_test"
make test-native-fixtures FIXTURE=cleanup_matrix/replace_known
make test-native-fixtures FIXTURE=cleanup_matrix
```

For closure run the root `.venv/bin/python -m pytest -q scripts/tests`, L0 `make test-extended` and L1
`make test-extended` plus `make test-native-fixtures FULL=1`. The L0 extended gate includes the full native sweep and
Stage 2 traces. Retain the focused L1 traces and explicit ARC regression above. Use `Scripts/python.exe` in the shared
environment on Windows. Record commands, host support, counts, skips and remaining platform gaps.

Update the affected backend and ownership references in `l0/docs/reference/` and `l1/docs/reference/` and the native
fixture instructions in [CONTRIBUTING.md](../../../CONTRIBUTING.md#native-fixture-validation-for-l0-and-l1). At closure
amend ADR-0036, link both affected ADRs to the closed plan and validate ADR impact. Close only after all three targets
satisfy their applicable gates.

## Scope boundaries

Preserve syntax, diagnostic meanings, statement flow policy, evaluation order, ABI and runtime behavior. The linear
emission bound applies to the single surviving replacement path in A. Distinct reachable paths may require distinct
code. Keep L1-specific language features in L1. L2 catch-up, a new intermediate representation, global optimizations,
release work and remote operations are outside this plan.

[arrays]: ../../../l1/docs/decisions/0011-fixed-size-array-policy.md
[case]: ../../../l1/docs/decisions/0023-case-value-comparability-and-unreachable-arm-policy.md
[diagnostics]: ../../../docs/specs/compiler/diagnostic-code-catalog.md
[flow]: ../../../docs/decisions/0036-shared-flow-facts-and-cleanup-composition.md
[previous]: closed/2026-12-30-shared-cleanup-backedges-type-queries-and-emission-noref.md
[storage]: ../../../docs/decisions/0035-writable-storage.md
