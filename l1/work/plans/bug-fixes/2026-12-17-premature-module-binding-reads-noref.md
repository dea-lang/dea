# Bug Fix Plan

## Prevent premature reads of module bindings

- Date: 2026-12-17
- Status: Draft
- Title: Prevent premature L1 module binding reads with zero steady-state overhead
- Kind: Bug Fix
- Severity: Critical
- Subsystem: Module binding analysis, transitive reads during startup and separate compilation
- Modules:
  - `l1/compiler/src/analysis.l0`, `l1/compiler/src/expr_types.l0`
  - `l1/compiler/src/expr_types/stmt.l0`, `l1/compiler/src/expr_types/expr.l0`
  - `l1/compiler/src/backend/expr.l0`, `l1/compiler/src/backend/output.l0`
  - `l1/compiler/src/interface_projection.l0`, `l1/compiler/src/signatures/interface.l0`
- Test modules:
  - `l1/compiler/tests/l1c_toplet_test.py`, `l1/compiler/tests/expr_types_test.l0`
  - `l1/compiler/tests/backend_test.l0`, `l1/compiler/tests/l1c_build_run_multi_cu_test.py`
  - `l1/compiler/tests/module_lifecycle_test.l0`, `l1/compiler/tests/l1c_generated_c_identity_test.py`
  - `l1/compiler/tests/diagnostic_code_parity_test.py`, `l1/compiler/tests/fixtures/diagnostics/codes.json`
- Related:
  - [docs/decisions/0016-top-level-let-inference-and-runtime-initialization-boundaries.md][initialization]
  - [docs/decisions/0030-valid-default-initialization.md][defaults]
  - [l1/docs/decisions/0020-per-module-backend-and-lifecycle-abi.md][lifecycle]
  - [l1/docs/specs/compiler/module-interface-format.md][interfaces]
  - [l1/docs/reference/c-backend-design.md][backend]
  - [work/plans/features/2026-12-17-shared-language-safety-model-noref.md][safety]
- Repro: Run the `early` and `before` modules below, then reverse the two bindings in each module.

## Summary

Severity is Critical because an ordinary initializer can observe a null value through a non-null object or function
pointer binding. Converting that value to an optional silently produces absence. An indirect call could consume the
invalid function pointer before `main`.

**Require zero steady-state overhead.** Explore a purely static solution first. The preferred outcome is a compiler
diagnostic for unsafe initializers and unchanged generated code for accepted programs.

## ADR Impact

- Decision: Define when a deferred L1 binding may be read during startup without adding work after initialization.
  - Scope: L1
  - Disposition: New ADR
  - ADR: `l1/docs/decisions/`
  - Rationale: The shared initialization decision orders modules and initializers. L1 also needs an access rule for
    calls that reach a binding while its initialization is pending or in progress.
- Decision: What evidence can establish that a call through an interface or foreign declaration cannot reenter an
  unfinished initializer?
  - Scope: L1
  - Disposition: Pending
  - ADR: None
  - Rationale: Evaluate what the existing module graph and call contracts prove before deciding whether separate
    compilation needs any additional guarantees.

## Reproduction and current behavior

Save as `early.l1` and `before.l1` in a temporary source root. From `l1/`, run
`./build/dea/bin/l1c -Rp <root> --run <module>` for each module. Use `--gen` to inspect the module's `I4init`.

```text
module early;
struct Box { x: int; }
let seen: Box*? = observe();
let later: Box* = make_box();
func make_box() -> Box* { return new Box(7); }
func observe() -> Box*? { return later; }
func main() -> int {
    let owner = later;
    if (seen == null) { drop owner; return 42; }
    drop owner; return 0;
}
```

```text
module before;
let seen: (func() -> int)? = observe();
let later: func() -> int = choose();
func value() -> int { return 7; }
func choose() -> func() -> int { return value; }
func observe() -> (func() -> int)? { return later; }
func main() -> int {
    if (seen == null) { return 42; }
    return 0;
}
```

Both default checked runs returned 42 on Intel macOS with Apple Clang 17.0.0. Moving the declaration of `later` above
`seen` made each return 0. The probes only observe absence. Neither dereferences nor calls the invalid value.

## Root cause and constraints

The backend emits zeroed storage for a deferred binding and assigns its value in source order inside `I4init`. The call
to `observe` reads `later` before that assignment. Both declarations have explicit initializers, so a rule about omitted
defaults cannot prevent this read.

A deferred binding becomes readable only after its initializer completes and stores the value. An ordinary write cannot
establish completion. Preserve dependency order, source order, single evaluation, ARC replacement and finalization, and
the existing module lifecycle ABI.

After the last `I4init` returns, the fix must add no runtime work. This applies to functions used during both startup
and normal execution, exported functions, callbacks and indirect calls. No extra loads, branches, calls, parameters or
dispatch through wrappers may remain on these paths, even in unoptimized builds. A per-module progress counter tested on
ordinary reads fails this requirement. Do not rely on inlining, branch prediction or link-time optimization to remove
the cost.

## Evaluate a purely static solution first

1. **Classify bindings.** Establish a shared definition of direct and deferred initialization for analysis and lowering.
   Start each module with statically initialized storage and completed dependencies available. Walk deferred
   initializers in declaration order, adding each binding to the available set only after checking its initializer. The
   set exists only in the compiler.
2. **Collect possible reads.** Use resolved binding identities. Include field and index bases, reads implicit in updates
   and calls made while evaluating arguments. Distinguish reads from pure stores, taking a function value from calling
   it, and evaluated expressions from unevaluated operands. Skip branches proven unreachable under L1 evaluation rules.
   Otherwise include all feasible branches.
3. **Follow calls.** Summarize the bindings each function may read and the callbacks it may invoke or retain. Propagate
   summaries through direct calls until recursive groups reach a fixed point. For an indirect call, combine the
   summaries of every possible target. If the set cannot be bounded soundly, mark the call unresolved. A missing body or
   unknown target cannot imply an empty set of reads.
4. **Check each initializer.** Require every possible read to be available at that point. Reject an unsafe path with a
   diagnostic showing the initializer, call chain and binding, for example `seen -> observe -> later`. The same function
   remains legal when called after the binding becomes available. Reject unresolved risks conservatively during this
   evaluation and record which otherwise valid programs the rule would exclude.

### Separate compilation and compatibility

An initialized dependency can read its own initialized state. It could also invoke a callback into the module still
starting up. Account for callbacks passed now, retained earlier or reached through shared state. A `.l1m` declaration
contains no body. Require the same safety decision with an interface-only provider as with its source.

Compare conservative rejection with what can be proved from the acyclic dependency graph, known callback targets and
documented foreign contracts. If additional summaries are necessary, assess how to validate them across interface
fingerprints and prebuilt providers. Do not assume arbitrary `extern` calls are safe based on their names or arity.

Use the following existing cases to assess compatibility before choosing a rule.

- `l1/compiler/tests/fixtures/driver/toplet_init_main.l1` calls a completed dependency and must still return 23.
- `l1/compiler/shared/l1/stdlib/std/real.l1` initializes NaN and infinity through four foreign getters.
- `l1/compiler/tests/fixtures/separate_compilation/lifecycle/` uses external calls to observe initialization order and
  exercises ARC-managed globals.

### Decision after static analysis

Record the proof, rejected valid cases, compatibility impact and compile-time cost. Adopt the static solution if it
prevents premature reads and preserves required programs. Before considering a fallback, identify a concrete case the
static approach cannot handle and explain why. Restrict any fallback to startup, for example by generating separate
function bodies for use during initialization. Show that indirect calls and reentry cannot bypass protection and that
ordinary callers incur zero overhead. Reject any design that fails either requirement. Record the selected rule in the
L1 language and backend references.

## Diagnostics

Provisionally reserve `TYP-0055` for a premature or potentially premature L1 module binding read. It is unused in the
established initializer range of [docs/specs/compiler/diagnostic-code-catalog.md][catalog]. `TYP-0054` is L0-only and
`TYP-0156` concerns cleanup bindings. Recheck the live catalog and active reservations at implementation time and choose
another nearby free code if needed. Distinguish a definite read from an unresolved call in the message. Identify the
source use or call that prevents proof. Update the catalog and L1 diagnostic fixtures together.

## Verification criteria

- Reject both reproductions, direct self-reads, premature forward reads and transitive cycles before C emission. Require
  the agreed diagnostic under `--check`, `--gen` and `--compile`. Check the call chain for both reproductions.
- Exercise recursive helpers, indirect calls with safe and mixed targets, foreign callbacks and reentry through
  separately compiled providers. Demonstrate that no accepted path observes unfinished storage. Verify a proven skipped
  branch and an unevaluated operand remain legal.
- Require both reordered controls to return 0. Include initialized null optionals and zero scalars, valid earlier
  bindings, imported bindings and a call that reads the same binding successfully after startup.
- Compare generated C for accepted programs against the pre-fix baseline using identical inputs and settings. Include
  repeated global reads in a loop and a helper shared by startup and normal calls. For the static solution expect
  identical executable code. Inspect ordinary function bodies and call sites before optimization in default,
  `--check-basic` and `--unchecked` modes. Verify representative unoptimized and optimized native output for added work.
  Timing alone cannot establish zero overhead.
- Run the L1 typing, diagnostic, backend and startup suites. Compare ordinary build/run with separately compiled and
  linked providers. Verify initializer side effects occur once and successful startup retains balanced ARC cleanup.

## Non-goals

Preserve the current initialization order, module graph and entry points. Do not introduce lazy globals, reorder
effects, extend L0 initializers or change other language levels.

[backend]: ../../../docs/reference/c-backend-design.md
[catalog]: ../../../../docs/specs/compiler/diagnostic-code-catalog.md
[defaults]: ../../../../docs/decisions/0030-valid-default-initialization.md
[initialization]: ../../../../docs/decisions/0016-top-level-let-inference-and-runtime-initialization-boundaries.md
[interfaces]: ../../../docs/specs/compiler/module-interface-format.md
[lifecycle]: ../../../docs/decisions/0020-per-module-backend-and-lifecycle-abi.md
[safety]: ../../../../work/plans/features/2026-12-17-shared-language-safety-model-noref.md
