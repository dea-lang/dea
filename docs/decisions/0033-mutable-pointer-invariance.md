# ADR-0033: Mutable Pointer Invariance

- Decision date: 2026-12-18
- Last edited: 2026-12-31
- Status: Accepted

## Context

L0 and L1 allow numeric widening and optional injection when copying values. Applying those conversions to the pointee
of a writable alias allowed a program to store null in a non-null pointer slot. Runtime address checks accepted the
access because the slot was live, aligned and large enough.

## Decision

L0 and L1 require equality of resolved pointees for assignments and explicit casts between typed pointers. Erasure from
`T*` to `void*` is implicit. Recovery requires `as T*` even when an initializer, argument, field, assignment or return
specifies the destination type. Neither rule recurses into a pointer's stored value. A `void**` cannot replace a `T**`.

The same direction applies to nullable pointers. Erasure to `void*?` and explicit recovery to `T*?` preserve absence.
Recovery to `T*` from `void*?` first checks presence under
[ADR-0034](0034-optional-unwrap-before-payload-conversion.md). In L0, audit the cast manually. L1 additionally requires
an unsafe context under
[l1/docs/decisions/0010-unsafe-marker-and-raw-pointer-indexing.md](../../l1/docs/decisions/0010-unsafe-marker-and-raw-pointer-indexing.md).

## Rationale

Copying an address leaves the object unchanged. Every typed alias must agree on which values can be read and written. A
raw address carries no such type evidence, so the caller is responsible for recovering a valid type. Requiring the cast
makes that assertion visible even when the address came through a relay function.

## Consequences

The checkers reject incompatible aliases before C emission, even without a subsequent store. Programs that need a
converted value must copy it or change the declared storage type. Raw round trips retain their existing lifetime,
alignment, size and type obligations. Pointer representation and runtime checks are unchanged.

## Related Plans

- [work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md][pointer-fixes]
- [work/plans/features/closed/2026-12-19-shared-explicit-raw-pointer-recovery-noref.md][recovery]
- [work/plans/bug-fixes/closed/2026-12-17-shared-mutable-pointer-invariance-noref.md][plan]

## Current Docs

- [l0/docs/reference/grammar.md](../../l0/docs/reference/grammar.md#mutable-pointer-conversions)
- [l1/docs/reference/grammar.md](../../l1/docs/reference/grammar.md#mutable-pointer-conversions)

[plan]: ../../work/plans/bug-fixes/closed/2026-12-17-shared-mutable-pointer-invariance-noref.md
[pointer-fixes]: ../../work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md
[recovery]: ../../work/plans/features/closed/2026-12-19-shared-explicit-raw-pointer-recovery-noref.md
