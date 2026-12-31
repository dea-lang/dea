# Feature Plan

## Make raw-pointer recovery explicit and define L1 unsafe contexts

- Date: 2026-12-31
- Last edited: 2026-12-31
- Status: Completed
- Title: Require explicit raw-pointer recovery and enforce L1 unsafe contexts
- Kind: Feature
- Priority: High
- Scope: Shared
- Subsystem: Pointer conversion, unsafe operations, and compiler type checking
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: Establish the shared conversion rule in L0 Stage 1, then apply it to L0 Stage 2 and L1.
- Porting rule: Match pointer-conversion behavior across L0 and L1. Add unsafe-context enforcement only to L1.
- Target status:
  - L0 Stage 1: Completed
  - L0 Stage 2: Completed
  - L1 canonical compiler: Completed
- Modules:
  - `l0/compiler/stage1_py/l0_check_compat.py`, `l0/compiler/stage1_py/l0_check_expr.py`
  - `l0/compiler/stage2_l0/src/expr_types/compat.l0`, `l0/compiler/stage2_l0/src/expr_types/expr.l0`
  - `l0/compiler/stage2_l0/src/expr_types/flow.l0`, `l0/compiler/stage2_l0/src/backend/lowering.l0`
  - `l1/compiler/src/ast.l0`, `l1/compiler/src/parser/stmt.l0`, `l1/compiler/src/expr_types/`
  - `l1/compiler/src/locals.l0`, `l1/compiler/src/slice_lifetimes.l0`, `l1/compiler/src/backend/`
  - `l0/compiler/shared/l0/stdlib/`, `l1/compiler/shared/l1/stdlib/`
  - `editors/tree-sitter-dea/`
- Test modules:
  - `l0/compiler/stage1_py/tests/integration/test_implicit_conversions.py`
  - `l0/compiler/stage1_py/tests/integration/test_casts.py`, `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`
  - `l0/tests/fixtures/pointer_invariance/`, `l0/tests/fixtures/optional_unwrap_cast/`
  - `l1/compiler/tests/parser_test.l0`, `l1/compiler/tests/expr_types_test.l0`
  - `l1/compiler/tests/l1c_build_run_multi_cu_test.py`, `l1/compiler/tests/fixtures/`
- Related:
  - [docs/decisions/0033-mutable-pointer-invariance.md][pointer-adr]
  - [l1/docs/decisions/0010-unsafe-marker-and-raw-pointer-indexing.md][unsafe-adr]
  - [work/plans/features/2026-12-17-shared-language-safety-model-noref.md][safety-plan]
  - [l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md][l2-catch-up]
  - [l2/work/plans/features/2026-12-27-explicit-raw-pointer-recovery-noref.md][l2-recovery]
- Repro: Check the accepted and rejected `pointer_invariance` fixtures with each compiler.

## Summary

L0 and L1 erase typed pointers implicitly and require an explicit cast to recover a typed pointer. L1 requires an unsafe
context at each recovery, raw-pointer index and unsafe call. These rules expose the storage and call preconditions at
their source locations. L2 compatibility and language adoption are deferred.

## ADR Impact

- Decision: Distinguish implicit pointer erasure from explicit typed-pointer recovery.

  - Scope: Shared
  - Disposition: Amend ADR
  - ADR: `docs/decisions/0033-mutable-pointer-invariance.md`
  - Rationale: The shared pointer decision defines which direction requires an explicit cast.

- Decision: Define unsafe blocks and require unsafe contexts for raw-pointer recovery and unsafe calls in L1.

  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0010-unsafe-marker-and-raw-pointer-indexing.md`
  - Rationale: The L1 decision defines the operations that require an unsafe context and the scope of each context.

- Decision: Apply the unsafe call rule to the resolved function type, including indirect calls.

  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0007-function-pointer-types.md`
  - Rationale: Function pointer types preserve the marker across aliases, imports and nullable unwraps.

- Decision: Permit raw-pointer indexing inside unsafe blocks while preserving checked array indexing.

  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0011-fixed-size-array-policy.md`
  - Rationale: The array decision records the boundary between array indexing and pointer indexing.

- Decision: Require an unsafe context for invoking raw byte-range actions.

  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0063-synchronous-byte-buffer-range-actions.md`
  - Rationale: Both the raw range API and its callback carry the unsafe marker.

## Language rules

- `T*` to `void*` remains implicit. An explicit `as void*` also remains valid.
- `void*` to `T*` requires `as T*` in both levels, including recovery through aliases and nullable-pointer forms.
  Existing optional-presence and unwrap rules continue to apply.
- No typed context performs recovery implicitly. Check initializers, assignments, arguments, returns, aggregate
  construction, and other uses of assignment compatibility. Preserve mutable pointer invariance and reject conversion
  through nested pointer layers.
- L1 accepts `unsafe { ... }` as a statement block inside a function. It has ordinary lexical scope, control flow, and
  cleanup. The block does not change the enclosing function's type.
- An L1 `unsafe func` body remains an unsafe context. An unsafe block in an ordinary function can contain unsafe
  operations while the function exposes an ordinary signature.
- In L1, `void*` to `T*` casts, raw-pointer indexing, and calls whose resolved callee type is `unsafe func` require an
  unsafe context. Apply the call rule to direct, imported, and function-pointer calls.
- `as T*` does not verify the storage's type, lifetime, alignment, size, or permitted access. Code performing the cast
  must uphold those conditions for subsequent uses.

## Implementation

- Both L0 stages and L1 distinguish erasure from recovery at the outer pointer. Nullable erasure preserves absence, and
  recovery to a non-nullable type uses the existing checked unwrap. The native backends construct additional optional
  layers around the pointer so an absent pointer can remain inside a present outer value. The L0 compiler and library
  sources and the L1 compiler's L0 sources already used explicit casts where required.
- The L1 parser and Tree-sitter grammar recognize an unsafe statement. The compiler wraps a regular block, so local
  bindings, lifetimes, flow and backend cleanup follow the ordinary block rules. Type checking saves and restores the
  enclosing context on each entry and exit. AST display preserves the unsafe statement.
- L1 library wrappers use local blocks when they establish the preconditions. Raw linear-map operations and
  `std.vector::vec_push_bytes` require caller guarantees and carry `unsafe func`. Tests exercise migrated clients,
  including calls through compiled interfaces.
- The language and ownership references, library contracts, architectural decisions and shared safety plan record the
  resulting guarantees and the remaining audit obligations.

## Diagnostics

Implicit recovery retains each contextual type-mismatch code and suggests an explicit `as T*` cast. The codes checked
and registered in [docs/specs/compiler/diagnostic-code-catalog.md][diagnostics] cover missing L1 unsafe-block braces
(`PAR-0603`), recovery outside an unsafe context (`TYP-0781`) and unsafe calls outside one (`TYP-0782`). `TYP-0214` now
recognizes both unsafe contexts for raw-pointer indexing.

## Verification

The regression suites cover the following cases on macOS x86_64 with Apple Clang 17.

- Both L0 stages and L1 execute implicit erasure, explicit recovery, nullable round trips and nested optional injection.
  Dynamic absence fails before dereference in default, `--check-basic` and `--unchecked` modes. Checking and generation
  reject implicit recovery in initializers, assignments, calls, returns and constructors, including a call through a
  `void*` relay.
- L1 checks recovery, indexing and direct, imported, indirect and nullable function calls in both unsafe contexts.
  Source and interface clients agree. Nested blocks preserve expression typing, return and loop flow, cleanup, local
  scope and slice lifetime checks. The surrounding context is restored on exit.
- A separate L1 client check rejected `vec_push_bytes`, all five raw linear-map operations and `rt_free` with `TYP-0782`
  outside an unsafe context and accepted the same calls inside a block.

### Validation commands and results

- In `l0/`, `make use-dev-stage2` and `make -k test-extended` passed. The extended suite covered 1,869 Stage 1 tests, 60
  Stage 2 tests including triple bootstrap, 94 native fixtures per stage, eight examples, build workflows and 34 Stage 2
  trace tests.
- In `l1/`, `make -k test-ci check-examples` rebuilt the compiler with the updated L0 Stage 2 compiler and verified 37
  bundled interfaces. The suite passed with 114 compiler tests, 235 native fixtures, four examples, environment and
  bootstrap integration, 53 compiler traces and 15 child traces. The packaging suite reported 289 passes and 14 skips.
  The default trace selection excludes the slow math compilation trace.
- In `editors/`, `make test` passed, including 13 Tree-sitter cases.
- At the root, `.venv/bin/python -m pytest -q -n 0 scripts/tests` passed with 721 tests and one skip.
  `python3 scripts/check_c_docs.py` and `python3 scripts/check_adr_impact.py --all-active` passed.

## Non-goals

This plan adds no L0 unsafe construct or raw-pointer warning. Pointer representation and runtime checks stay unchanged.
L2 compiler construction and implementation test migration belong to
[l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md][l2-catch-up]. Adoption in `.l2` programs follows
catch-up under [l2/work/plans/features/2026-12-27-explicit-raw-pointer-recovery-noref.md][l2-recovery].

[diagnostics]: ../../../../docs/specs/compiler/diagnostic-code-catalog.md
[l2-catch-up]: ../../../../l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md
[l2-recovery]: ../../../../l2/work/plans/features/2026-12-27-explicit-raw-pointer-recovery-noref.md
[pointer-adr]: ../../../../docs/decisions/0033-mutable-pointer-invariance.md
[safety-plan]: ../2026-12-17-shared-language-safety-model-noref.md
[unsafe-adr]: ../../../../l1/docs/decisions/0010-unsafe-marker-and-raw-pointer-indexing.md
