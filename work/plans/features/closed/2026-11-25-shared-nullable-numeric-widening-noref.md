# Feature Plan

## Implement lifted nullable numeric widening

- Date: 2026-12-22
- Status: Completed
- Last edited: 2026-12-22
- Title: Implement lifted nullable numeric widening in L0 and L1
- Kind: Feature
- Priority: High
- Scope: Shared
- Subsystem: Assignment compatibility, explicit casts and expected-type lowering
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
  - L2 canonical compiler
- Origin: Dea-wide language decision in ADR-0029
- Porting rule: Use the shared value semantics and each level's existing numeric widening pairs and nullable syntax.
- Target status:
  - L0 Stage 1: Implemented
  - L0 Stage 2: Implemented
  - L1 canonical compiler: Implemented
  - L2 canonical compiler: Deferred: transferred to
    `l2/work/plans/features/2026-12-22-nullable-numeric-widening-noref.md`.
- Modules:
  - `l0/compiler/stage1_py/l0_check_compat.py`, `l0/compiler/stage1_py/l0_backend_convert.py`
  - `l0/compiler/stage2_l0/src/expr_types/compat.l0`, `l0/compiler/stage2_l0/src/backend/convert.l0`
  - `l1/compiler/src/expr_types/convert.l0`, `l1/compiler/src/backend/coerce.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/integration/test_implicit_conversions.py`
  - `l0/compiler/stage2_l0/tests/expr_types_test.l0`, `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`
  - `l1/compiler/tests/expr_types_test.l0`, `l1/compiler/tests/nullable_numeric_widening_test.py`
- Related:
  - [docs/specs/language/nullable-numeric-widening.md][spec]
  - [docs/decisions/0029-lifted-nullable-numeric-widening.md][adr]
  - [l2/work/plans/features/2026-12-22-nullable-numeric-widening-noref.md][l2-plan]

## Summary

Both L0 stages and L1 implement ADR-0029 and passed focused local checks. L2 implementation is deferred to
[l2/work/plans/features/2026-12-22-nullable-numeric-widening-noref.md][l2-plan] after stable L1 catch-up and an L2
bootstrap repair. Both L0 stages also completed the contextual-null and ARC repairs, alongside the Stage 1 structural
type-equality fix.
[l0/work/plans/bug-fixes/closed/2026-11-21-stage1-nullable-conversions-and-ownership-noref.md][l0-fixes] records their
verification. L1 completed [l1/work/plans/bug-fixes/closed/2026-11-21-contextual-null-lowering-noref.md][l1-null] for
grouped null literals and [l1/work/plans/bug-fixes/closed/2026-11-21-drop-optional-payload-cleanup-noref.md][l1-drop]
for owned payload cleanup when dropping an allocated optional.

## ADR Impact

- Decision: Lift a level's implicit numeric widenings through existing nullable layers before injecting additional
  layers.
  - Scope: Dea-wide
  - Disposition: Covered by ADR
  - ADR: `docs/decisions/0029-lifted-nullable-numeric-widening.md`
  - Rationale: The accepted rule covers every level. This plan records L0 and L1 conformance and explicitly defers L2.

## Implementation

The three completed compilers reuse their ordinary type-based numeric widening predicates for nullable conversion
classification. They preserve matching source layers, widen only a present numeric payload, then inject any additional
destination layers. Lowering evaluates the source once and uses each destination's native representation. Invalid
narrowing, layer removal and nonnumeric conversions retain the existing diagnostics in
[docs/specs/compiler/diagnostic-code-catalog.md][diagnostics].

## Verification results

- L0 Stage 1 compiled and executed the shared L0 fixture for absence, 0, 255, nested aliases, injection, and counted
  sources. Its implicit-conversion and cast tests cover rejected narrowing, layer removal, and incompatible payloads.

- L0 Stage 2 executed the same fixture through its native launcher. Its expression checker rejects nullable narrowing,
  loss of depth, and widening through a pointer. Both stages also compile an unread destination whose local annotation
  is the sole use of its four-layer wrapper.

- L1 passed `expr_types_test` and `nullable_numeric_widening_test.py`. The native matrix covers all 18 integer pairs and
  the floating pair with typed boundaries, nested presence states, and checked rejection of mixed optional equality,
  arithmetic, pointer, array and slice conversions.

- Hosted Unified CI passed the L0 and L1 delegates on Linux x86_64, Windows UCRT64, macOS Intel x86_64, and macOS ARM64.
  L2 was not selected.

## L2 handoff

L2 conformance was not tested. Compiler construction stopped at `TYP-0311` because three L2 helpers inferred `int` for
the seconds field of a workspace or transaction identity, while the development L1 toolchain supplied `long`.
[l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md][catch-up] owns that prerequisite.
[l2/work/plans/features/2026-12-22-nullable-numeric-widening-noref.md][l2-plan] owns the L2 port and conformance tests
after catch-up.

[adr]: ../../../../docs/decisions/0029-lifted-nullable-numeric-widening.md
[catch-up]: ../../../../l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md
[diagnostics]: ../../../../docs/specs/compiler/diagnostic-code-catalog.md
[l0-fixes]: ../../../../l0/work/plans/bug-fixes/closed/2026-11-21-stage1-nullable-conversions-and-ownership-noref.md
[l1-drop]: ../../../../l1/work/plans/bug-fixes/closed/2026-11-21-drop-optional-payload-cleanup-noref.md
[l1-null]: ../../../../l1/work/plans/bug-fixes/closed/2026-11-21-contextual-null-lowering-noref.md
[l2-plan]: ../../../../l2/work/plans/features/2026-12-22-nullable-numeric-widening-noref.md
[spec]: ../../../../docs/specs/language/nullable-numeric-widening.md
