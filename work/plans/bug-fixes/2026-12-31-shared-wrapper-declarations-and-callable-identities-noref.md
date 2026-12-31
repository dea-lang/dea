# Bug Fix Plan

## Fix optional wrapper declarations and callable type identities

- Date: 2026-12-31
- Last edited: 2026-12-31
- Status: Draft
- Title: Fix optional wrapper declarations and callable type identities
- Kind: Bug Fix
- Severity: Medium
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: The review reproductions establish declaration-order failures in L0 and callable-name collisions in L1.
- Porting rule: Establish L0 declaration behavior in Stage 1 and port it to Stage 2. Repair callable naming in L1 only.
  Keep regressions level-owned.
- Target status:
  - L0 Stage 1: Pending
  - L0 Stage 2: Pending
  - L1 canonical compiler: Pending
- Modules:
  - `l0/compiler/stage1_py/l0_c_types.py`
  - `l0/compiler/stage2_l0/src/c_emitter/wrappers.l0`
  - `l1/compiler/src/c_emitter/type_names.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/backend/test_codegen_type_ordering.py`,
    `l0/compiler/stage1_py/tests/backend/test_trace_arc.py`
  - `l0/compiler/stage2_l0/tests/c_emitter_test.l0`, `l0/compiler/stage2_l0/tests/backend_test.l0`,
    `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`,
    `l0/compiler/stage2_l0/tests/l0c_stage2_arc_trace_regression_test.py`
  - `l1/compiler/tests/c_emitter_test.l0`, `l1/compiler/tests/pointer_safety_runtime_test.py`,
    `l1/compiler/tests/l1c_arc_trace_regression_test.py`
- Related:
  - [work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md](closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md)
- Repro: In L0, declare `type Maybe = Node?; struct Node { next: Maybe*?; }`. In L1, use `func(int, int) -> int`
  alongside `func(func(int) -> int) -> int`. Semantic checking accepts both cases and native C compilation fails.

## Summary

Repair two surviving failures where semantic checking accepts a program and generated C fails compilation.

L0 must declare optional wrapper names before pointer fields reference them, including finite recursive layouts. L1 must
distinguish nested callable signatures while preserving established sharing between safe/unsafe callbacks and
variadic/fixed-slice C representations.

Severity is Medium because the failures affect specific type compositions and have source-level workarounds. L2
implementation and validation remain deferred. This work introduces no language syntax, runtime API or diagnostic codes.

## Implementation

### L0 optional wrapper declarations

- After collecting wrappers, forward declare every non-early wrapper before nominal definitions using
  `typedef struct <name> <name>;`. Retain the existing anonymous representation for early builtin-only wrappers.
- Give every non-early wrapper a stable struct tag matching its existing typedef name. Complete a forwarded wrapper with
  `struct <name> { ... };`, avoiding a second typedef. A standalone definition without an earlier forward declaration
  must use the same tag.
- Track forwarded names separately from completed definitions. Initialize, reset and free the additional state in both
  emitters.
- Preserve current nominal dependency ordering. Complete wrappers before by-value storage uses, while pointers may
  reference incomplete wrappers. Preserve typedef names, case-sensitive guards, runtime builtin guards, field layouts
  and pointer niches.
- Port the same behavior to Stage 2. Update affected generated-C expectations and goldens without weakening
  declaration-order assertions.

### L1 callable and enclosing wrapper identities

- Replace the flattened function key with an arity-aware, length-delimited encoding. Use the exact internal shape
  `fn_<arity>_<length>_<result-key>_<length>_<parameter-key>...`, with parameters in declaration order. Apply it
  recursively to nested callable components.
- Preserve existing C typedef sharing for safe and unsafe functions with equivalent C signatures. Preserve sharing
  between variadic functions and equivalent fixed-slice signatures because their resolved final parameters already use
  slice descriptors.
- For optional-wrapper key generation, encode arrays and slices through their exact generated C wrapper identifiers.
  This prevents callable effect differences inside distinct array or slice C types from being collapsed into one
  optional wrapper.
- Preserve non-callable scalar, nominal, pointer and optional key rules except where they enclose a changed callable,
  array or slice key. Keep function link-symbol mangling, semantic type equality, interface serialization and
  fingerprints unchanged.
- Rebuild the compiler, bundled interfaces and affected prepared consumers through existing invalidation mechanisms.
  Document changed generated C typedef names and the rebuild requirement. Add no compatibility aliases for ambiguous old
  names.

## Permanent regressions

Add failing regressions before implementation and require them to pass after rebuilding each affected compiler.

| Area                      | Required coverage                                                                                                                                                                                                                                                                               |
| ------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| L0 pointer referents      | Extend the existing nested-layout fixture with the aliased `Maybe*?` reproduction, pointers to nested optional pointers, recursive enum payloads, mutual recursion through pointers, aliases and repeated wrapper uses. Include ARC-bearing payloads and actual allocation, access and cleanup. |
| L0 declaration guarantees | Assert that wrapper typedefs precede pointer uses, complete definitions precede by-value uses, and each name and layout appears once. Compile as strict C99. Retain `SIG-0040` rejection of infinite by-value layouts and builtin/pointer-niche controls.                                       |
| L1 callable collisions    | Add a dedicated callable fixture covering `func(int, int) -> int` alongside `func(func(int) -> int) -> int`, nested callable results, zero-argument signatures and deeper nesting. Invoke callbacks and verify results.                                                                         |
| L1 enclosing types        | Exercise direct callables, one and multiple optional layers, aggregate fields, arrays and permitted slice uses. Include case-distinct nominal types and arrays/slices containing safe and unsafe callbacks.                                                                                     |
| L1 identity controls      | Assert distinct keys for incompatible C types, deterministic keys for aliases and repeated requests, and retained safe/unsafe and variadic/fixed-slice sharing where their C signatures match. Preserve semantic mismatch and unsafe-call diagnostics.                                          |
| Separate compilation      | Compile an exporting callable provider, remove its source, then compile and link a client using only its object and interface. Disable source fallback and include a missing-provider control. Verify callback results across the boundary.                                                     |

Use the registered L0 build/run and L1 pointer safety runners to execute the accepted fixtures in default, basic and
unchecked modes. Add the fixtures to generated-program ARC regression coverage so ownership checks run independently of
compiler-process traces.

## Validation and closure

- Rebuild L0 Stage 2, then rebuild L1 with that explicit bootstrap. Select and record the actual supported C compiler.
- Run focused emitter, type-ordering, native execution, interface and generated-program ARC tests. Require zero trace
  errors and zero object/string leaks. Run accepted fixtures under AddressSanitizer and UndefinedBehaviorSanitizer where
  supported.
- Run L0 `make test-extended` and L1 `make test-ci check-examples`. Require native Linux, macOS Intel, macOS ARM and
  Windows UCRT64 evidence before closure.
- Update both backend references with the declaration and naming rules. Register the shared plan in the L1 roadmap and
  shared safety plan. Preserve unrelated working-tree edits.
- Reserve no diagnostics. Retain existing cycle, cast, unsafe-type and unsafe-call codes. Run ADR-impact,
  repository-link, Markdown, whitespace and required pre-commit checks.
- Close only after all three targets and permanent regressions pass. Amend the ADRs below, add backlinks, move the plan
  to `closed/`, and repair incoming links. Remote writes and publication remain outside this plan.

## ADR Impact

- Decision: Give non-early L0 optional wrappers stable tags and separate name declaration from layout completion.

  - Scope: L0
  - Disposition: Amend ADR
  - ADR: `l0/docs/decisions/0007-nullability-and-casts.md`
  - Rationale: The existing nullable representation decision owns wrapper layout and pointer niches.

- Decision: Encode callable and enclosing wrapper identities without losing structural boundaries.

  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0073-c-declaration-requirements.md`
  - Rationale: Declaration reuse requires unique identities for incompatible generated C types.

- Decision: Preserve established callable C representation sharing while retaining distinct semantic signatures.

  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0007-function-pointer-types.md`
  - Rationale: Clarify typedef sharing for equivalent C signatures alongside existing semantic compatibility
    requirements.
