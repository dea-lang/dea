# Feature Plan

## Make raw-pointer recovery explicit and define L1 unsafe contexts

- Date: 2026-12-19
- Last edited: 2026-12-27
- Status: Draft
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
  - L0 Stage 1: Pending
  - L0 Stage 2: Pending
  - L1 canonical compiler: Pending
- Modules:
  - `l0/compiler/stage1_py/l0_check_compat.py`, `l0/compiler/stage1_py/l0_check_expr.py`
  - `l0/compiler/stage2_l0/src/expr_types/compat.l0`, `l0/compiler/stage2_l0/src/expr_types/expr.l0`
  - `l1/compiler/src/ast.l0`, `l1/compiler/src/parser/stmt.l0`, `l1/compiler/src/expr_types/`
  - `l1/compiler/src/locals.l0`, `l1/compiler/src/slice_lifetimes.l0`, `l1/compiler/src/backend/`
  - `l0/compiler/shared/l0/stdlib/`, `l1/compiler/shared/l1/stdlib/`
- Test modules:
  - `l0/compiler/stage1_py/tests/integration/test_implicit_conversions.py`
  - `l0/compiler/stage2_l0/tests/expr_types_test.l0`, `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`
  - `l0/tests/fixtures/pointer_invariance/`
  - `l1/compiler/tests/parser_test.l0`, `l1/compiler/tests/expr_types_test.l0`
  - `l1/compiler/tests/l1c_build_run_multi_cu_test.py`, `l1/compiler/tests/fixtures/`
- Related:
  - [docs/decisions/0033-mutable-pointer-invariance.md][pointer-adr]
  - [l1/docs/decisions/0010-unsafe-marker-and-raw-pointer-indexing.md][unsafe-adr]
  - [work/plans/features/2026-12-17-shared-language-safety-model-noref.md][safety-plan]
  - [l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md][l2-catch-up]
  - [l2/work/plans/features/2026-12-27-explicit-raw-pointer-recovery-noref.md][l2-recovery]
- Repro: The accepted pointer-invariance fixtures assign `void*` to a typed pointer without `as`.

## Summary

L0 and L1 currently allow both `T*` to `void*` and `void*` to `T*` in ordinary assignments. Recovering `T*` asserts the
storage's type, but that assertion can be hidden in an initializer, argument, or return. L1 also permits ordinary code
to call an `unsafe func`.

Keep implicit conversion into `void*`. Require `as T*` when recovering a typed pointer in both levels. In L1, require an
unsafe context for recovery and unsafe calls. Priority is High because these rules expose unchecked obligations at their
source locations and prevent ordinary L1 code from invoking marked unsafe operations without acknowledging their
preconditions.

The standalone L0 and L1 work is `ready`. L2 compatibility and language adoption are both deferred.

## ADR Impact

- Decision: Distinguish implicit pointer erasure from explicit typed-pointer recovery.

  - Scope: Shared
  - Disposition: Amend ADR
  - ADR: `docs/decisions/0033-mutable-pointer-invariance.md`
  - Rationale: The shared pointer decision preserves conversion in both directions and must state the directional rule.

- Decision: Define unsafe blocks and require unsafe contexts for raw-pointer recovery and unsafe calls in L1.

  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0010-unsafe-marker-and-raw-pointer-indexing.md`
  - Rationale: The L1 decision defines the existing `unsafe func` marker and permits calls from ordinary code today.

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

## Implementation approach

1. Audit the L0 Stage 2 and L1 compiler sources written in L0, both levels' libraries, examples and tests. Make valid
   recovery explicit before tightening each checker. Preserve implicit recovery in negative fixtures.
2. Separate pointer erasure from recovery in L0 Stage 1, then Stage 2 and the canonical L1 checker. Keep explicit
   recovery legal in cast checking while rejecting it in implicit conversion paths. Check optional layers without
   allowing a hidden recovery or changing checked unwrap behavior. Rebuild Stage 2 and use it to build L1.
3. Parse L1 unsafe blocks as distinct statements. Carry them through scope analysis, type checking, flow and lifetime
   analysis, AST display, and backend lowering with the same execution and cleanup behavior as ordinary blocks. Track
   unsafe context while checking nested statements and restore it on exit.
4. Migrate L1 libraries, tests and examples. Use narrow unsafe blocks where ordinary functions establish the required
   invariants. Retain `unsafe func` where the caller must supply a precondition. Check recovery at the cast expression.
   Check calls using the resolved function type. Extend the raw-pointer-indexing check to recognize unsafe blocks.
5. Update the L0 and L1 language and ownership references, relevant standard-library contracts, and both affected ADRs.
   Link the amended ADRs to this plan when it closes. Keep the shared safety-model plan aligned with the resulting
   guarantees. Document the L0 audit obligation without introducing a compiler warning.

## Diagnostics

Reuse contextual type-mismatch codes for an implicit `void*` recovery, with a message that points to an explicit `as T*`
cast. Provisionally assign `PAR-0603` to malformed L1 unsafe-block syntax, `TYP-0781` to recovery outside an unsafe
context, and `TYP-0782` to an unsafe call outside one. Update the meaning of `TYP-0214` so raw-pointer indexing accepts
either unsafe context.

These are additions near established parser and unsafe-type diagnostics. Recheck all proposed numbers against
[docs/specs/compiler/diagnostic-code-catalog.md][diagnostics] before implementation and select unused nearby numbers if
any have been assigned.

## Verification criteria

- Both L0 stages and L1 accept implicit erasure and explicit recovery, including valid nullable-pointer conversions.
  They reject implicit recovery in initializers, assignments, calls, returns, and aggregate construction. A `void*`
  relay function must not hide recovery at its caller.
- L1 accepts recovery, raw-pointer indexing, and unsafe calls inside an unsafe block or an `unsafe func` body. It
  rejects each outside an unsafe context. Test direct, imported, indirect, and nullable function-pointer calls.
- Test nested unsafe blocks, scope exit, return and loop flow, cleanup, and an ordinary wrapper that uses an unsafe
  block. Check that leaving a block restores the ordinary context.
- Run `make test-stage1`, `make test-stage2` and `make check-examples` from `l0/`. From `l1/`, rebuild L1 with the
  updated L0 Stage 2 compiler, build and run migrated library clients, then run `make test-ci` and
  `make check-examples`.
- Run `python3 scripts/check_adr_impact.py --all-active` while the plan is active and the required staged checks before
  each commit.

## Non-goals

This plan adds no L0 unsafe construct or raw-pointer warning. Pointer representation and runtime checks stay unchanged.
Closure requires only L0 and L1 evidence. L2 compiler construction and implementation test migration belong to
[l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md][l2-catch-up]. Adoption in `.l2` programs follows
catch-up under [l2/work/plans/features/2026-12-27-explicit-raw-pointer-recovery-noref.md][l2-recovery].

[diagnostics]: ../../../docs/specs/compiler/diagnostic-code-catalog.md
[l2-catch-up]: ../../../l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md
[l2-recovery]: ../../../l2/work/plans/features/2026-12-27-explicit-raw-pointer-recovery-noref.md
[pointer-adr]: ../../../docs/decisions/0033-mutable-pointer-invariance.md
[safety-plan]: 2026-12-17-shared-language-safety-model-noref.md
[unsafe-adr]: ../../../l1/docs/decisions/0010-unsafe-marker-and-raw-pointer-indexing.md
