# Feature Plan

## Improve the precision of L1 startup analysis

- Date: 2026-12-22
- Status: Draft
- Title: Prove more L1 module initializers safe with zero runtime overhead
- Kind: Feature
- Priority: Medium
- Subsystem: Expression typing, module binding availability and indirect calls
- Modules:
  - `l1/compiler/src/expr_types/startup.l0`, `l1/compiler/src/expr_types/stmt.l0`
  - `l1/compiler/src/expr_types/lookup.l0`, `l1/compiler/src/signatures/tables.l0`
- Test modules:
  - `l1/compiler/tests/expr_types_test.l0`, `l1/compiler/tests/l1c_toplet_test.py`
  - `l1/compiler/tests/l1c_build_run_multi_cu_test.py`, `l1/compiler/tests/l1c_compile_only_test.py`
  - `l1/compiler/tests/l1c_generated_c_identity_test.py`, `l1/compiler/tests/module_lifecycle_test.l0`
- Related:
  - [l1/docs/reference/architecture.md][examples]
  - [l1/work/plans/bug-fixes/closed/2026-12-17-premature-module-binding-reads-noref.md][binding-reads]
- Repro: From `l1/`, save the examples in section 2.6.2 as `<module>.l1` in one directory and run
  `./build/dea/bin/l1c -Rp <directory> --check <module>` for `branch`, `parked`, `client` and `boxed`.

## Summary

Accept safe initializers when the compiler can prove which values contain callbacks, which branches a local call can
take and which functions an indirect call can reach. All proof work happens during expression checking. The priority is
Medium because the current conservative rules reject useful programs, but direct calls, reordering independent
declarations or postponing work until `main` often suffice. This standalone improvement adds no stabilization gate.

## ADR Impact

- Decision: Preserve availability at the binding's own initializer store and enforce it entirely at compile time.
  - Scope: L1
  - Disposition: Covered by ADR
  - ADR: `l1/docs/decisions/0069-module-binding-availability.md`
  - Rationale: More precise reachability preserves the existing source order, storage classification and runtime cost.
- Decision: Narrow a proven local indirect call while retaining the conservative bound at every external boundary.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0070-startup-reentry.md`
  - Rationale: The current decision applies the full callback set to every indirect call. Document when local target and
    value provenance suffice to narrow it and when the full bound still applies.

## Current state and acceptance cases

The checker visits a local body at most once per initializer, pools function values across initializers and remembers a
possible external callback source for the module. All four programs in [l1/docs/reference/architecture.md][examples]
currently fail with `TYP-0055`. Accept A, B and D. Keep C as a test of the separate-compilation boundary.

| Case                   | Accept and return 7                                | Reject with `TYP-0055`                                                    |
| ---------------------- | -------------------------------------------------- | ------------------------------------------------------------------------- |
| A. Known argument      | `pick(true)`                                       | `pick(false)` or a condition that may be false                            |
| B. Independent targets | `apply(seed)` with `saved = read`                  | `apply(read)` or a possible reassignment of `f` to `read` before `f()`    |
| C. Provider retention  | Register `read` after `later` initializes          | Both `keep(read)` and a subsequent `invoke()` before `later` initializes  |
| D. Unrelated result    | `f()` after `make()` returns an integer-only `Box` | Call an unknown provider result despite a local function of matching type |

## Implementation phases

### 1. Identify types that can carry callbacks

Replace the blanket nominal-type check in `startup_may_carry_callback` with a structural query over resolved types.
Follow transparent aliases, arrays, optionals, visible struct fields and every enum variant payload. A type is free of
callbacks only if every contained value is proven free of them. Treat functions, pointers, slices, hidden or missing
layouts and unresolved cycles conservatively. Memoize by resolved type and visibility context, with cycle detection. Use
only layouts visible through the same public surface for source and interface providers.

Apply the query to imported binding reads and call results. A callback-free result says nothing about callbacks invoked
during the call. Preserve the reentry check itself. Test nested callback-free and callback-bearing aggregates, including
a function hidden in one variant and an opaque pointer.

### 2. Propagate constants into local calls

Extend the per-initializer worklist with facts about actual arguments. Start with known boolean values, including named
constants and forwarded parameters. Use existing constant and short-circuit semantics. Evaluate all executed arguments
and effects before using facts in a callee. Follow only proven reachable branches, including fallthrough after a
conditional return. Keep both paths for unknown conditions. Respect shadowing and invalidate facts on writes. Keep
call-specific reachability separate from the shared typed AST and ordinary dead-statement records.

Cache visits by function and incoming facts within one initializer. Revisit a body if facts widen. Bound distinct
contexts per function and merge excess contexts, replacing conflicting constants with unknown. Iterate recursive groups
and loops to a fixed point. Test both argument orders in a single initializer so a safe call cannot mask a later unsafe
one. Exercise recursion, early exits, cleanup and an evaluated argument that reads pending storage.

### 3. Track function targets through assignments and calls

Track a set of possible targets and an unknown-source flag for each resolved function-valued binding, argument and
return value. Propagate facts through copies and local calls. Replace facts on a definite assignment to unaliased
storage, union targets at control-flow joins and preserve any unknown source. Include incoming target facts in the
worklist from phase 2. Invalidate affected facts for possible writes through aliases, shared storage or opaque calls. If
an effect cannot be bounded, fall back to the existing conservative analysis.

Narrow an indirect call only with a nonempty, complete set of compatible local targets. Reject unresolved calls even
when an unrelated local function has the right type. Preserve the cause and source location. Keep the module-wide
candidate set across initializers for imported and foreign calls, including ones reached transitively through local
targets. Recheck all possible callbacks against the current pending bindings, including candidates discovered while
following those callbacks.

Move the existing `mixed` case in `test_startup_reads` to positive coverage when `choose(true)()` becomes provable. Pair
it with `choose(false)()` and an unknown choice. Cover reassignment, joins, shadowing, loop-carried targets, function
returns, indirect calls into providers and callbacks retained from earlier initializers.

## Compatibility and non-goals

- Retain `TYP-0055` for possible premature reads and unproven indirect calls under
  [docs/specs/compiler/diagnostic-code-catalog.md][catalog]. No new codes or reservations are needed.
- Preserve the pending set, declaration order and `LetDecl.is_deferred`. Add no runtime flags, guards, wrappers, helper
  copies, hidden parameters, extra initialization work or ABI changes.
- Keep provider callback escape and retention analysis and cross-module effect summaries out of scope. Preserve `.l1m`
  bytes, fingerprints and the foreign contract in [l1/docs/reference/separate-compilation.md][reentry]. Never depend on
  seeing a provider body or trust a function name.

## Verification criteria

1. Run the acceptance pairs through `--check` and `--gen` with source providers and through `--gen` and `--compile` with
   interface-only providers where applicable. Require the same decisions, useful `TYP-0055` paths and no partial output
   on failure. Run accepted programs and verify their results, initialization order and single evaluation.
2. Compare generated C byte for byte before and after the change on previously accepted controls in default,
   `--check-basic` and `--unchecked` modes. Include a helper shared by startup and ordinary execution. Compare its
   assembly at `-O0` and `-O2` with identical host inputs. Inspect newly accepted programs for ordinary loads and calls
   with no added startup or steady-state work. Verify unchanged provider interfaces and fingerprints.
3. Stress recursive calls, many distinct argument combinations and repeated initializers. Force context merging and
   verify that unsafe paths survive. Record compiler time and peak memory against the baseline separately from the
   generated-code checks. Verify compiler trace cleanup.
4. Update [l1/docs/reference/architecture.md][examples] and [l1/docs/reference/design-decisions.md][language] to
   describe the implemented precision and remaining limitations. Amend ADR-0070 and link the closed plan from both ADRs.

Run the focused checks from `l1/` with the selected host toolchain.

```sh
make test-compiler TESTS="expr_types_test module_lifecycle_test l1c_toplet_test l1c_build_run_multi_cu_test l1c_compile_only_test l1c_generated_c_identity_test"
make test-compiler-trace TESTS="expr_types_test analysis_test"
make check-examples
```

[binding-reads]: ../bug-fixes/closed/2026-12-17-premature-module-binding-reads-noref.md
[catalog]: ../../../../docs/specs/compiler/diagnostic-code-catalog.md
[examples]: ../../../docs/reference/architecture.md#262-why-safe-initializers-can-be-rejected
[language]: ../../../docs/reference/design-decisions.md#availability-during-module-initialization
[reentry]: ../../../docs/reference/separate-compilation.md#startup-reentry
