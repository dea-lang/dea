# ADR-0072: Failure Order for Indexed Access

- Decision date: 2026-12-28
- Last edited: 2026-12-30
- Status: Accepted

## Context

An index expression can retire the selected backing and return an invalid index. Bounds checks and pointer checks can
then report different failures for the same source. The first failure determines which effects are observable, including
whether the RHS of an assignment runs.

## Decision

Apply this order to indexed reads and writes of fixed arrays, slices and raw pointers.

1. Select the base once, completing any intermediate accesses. Preserve the array location, pointer value or both fields
   of the slice descriptor. In a checked mode, record the identity of any recognized backing before the index can
   invalidate it.
2. Evaluate the index once. A failure or propagation inside the expression ends evaluation there.
3. On normal completion, check that known backing is still live with the same identity before the final offset
   conversion or bounds check. Then check an array or slice index at its original width against the selected length, or
   check that a raw pointer offset fits signed `int`. Complete the required access checks before a read or the RHS of a
   write.
4. For a write, keep the selected slot through RHS evaluation. After possible invalidation, revalidate before the first
   actual access, including release of an ARC occupant. Propagation that skips this access also skips its check.

Full and basic modes follow the lookup coverage of
[docs/decisions/0010-checked-runtime-pointer-access-validation.md][checks]. All modes, including unchecked, preserve the
evaluation order, array and slice bounds, and raw offset conversion checks.

## Rationale

Suppose `view[f()] = g()` selects known backing and `f` unregisters it, registers another buffer at the same address and
returns an out-of-range index. Report the lost backing at the indexed access before evaluating `g`. A bounds diagnostic
would hide the invalidation. In `view[maybe_index()?] = g()`, absence leaves no completed index to check. Reading the
same element follows the same order.

## Consequences

Changing the index source or rebinding a slice during evaluation cannot redirect the access. A compiler may omit a
redundant check when it proves the intervening evaluation preserves the backing. Raw pointer indexing still requires its
unsafe context and does not gain an array length. A fresh lookup cannot recover lifetime history that predates
selection.

## Related Plans

- [l1/work/plans/bug-fixes/closed/2026-12-30-row-access-sequencing-and-contextual-c-dependencies-noref.md][dependencies]
- [work/plans/bug-fixes/closed/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md][assignment-order]

## Current Docs

- [l1/docs/reference/grammar.md](../reference/grammar.md)
- [l1/docs/reference/ownership.md](../reference/ownership.md)
- [l1/docs/reference/c-backend-design.md](../reference/c-backend-design.md)

[assignment-order]: ../../../work/plans/bug-fixes/closed/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md
[checks]: ../../../docs/decisions/0010-checked-runtime-pointer-access-validation.md
[dependencies]: ../../work/plans/bug-fixes/closed/2026-12-30-row-access-sequencing-and-contextual-c-dependencies-noref.md
