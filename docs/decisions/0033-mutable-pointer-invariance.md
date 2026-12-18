# ADR-0033: Mutable Pointer Invariance

- Decision date: 2026-12-18
- Last edited: 2026-12-18
- Status: Accepted

## Context

L0 and L1 allow numeric widening and optional injection when copying values. Applying those conversions to the pointee
of a writable alias allowed a program to store null in a non-null pointer slot. Runtime address checks accepted the
access because the slot was live, aligned and large enough.

## Decision

L0 and L1 require equality of resolved pointees for assignments and explicit casts between typed pointers. The existing
direct conversion to or from `void*` applies only at the address being converted. It never recurses into another
pointer. Outer optional injection remains a value conversion.

## Rationale

Copying an address leaves the object unchanged. Every typed alias must agree on which values can be read and written. A
raw address carries no such type evidence, so the caller is responsible for recovering a valid type.

## Consequences

The checkers reject incompatible aliases before C emission, even without a subsequent store. Programs that need a
converted value must copy it or change the declared storage type. Raw round trips retain their existing lifetime,
alignment, size and type obligations. Pointer representation and runtime checks are unchanged.

## Related Plans

- [work/plans/bug-fixes/closed/2026-12-17-shared-mutable-pointer-invariance-noref.md][plan]

## Current Docs

- [l0/docs/reference/grammar.md](../../l0/docs/reference/grammar.md#mutable-pointer-conversions)
- [l1/docs/reference/grammar.md](../../l1/docs/reference/grammar.md#mutable-pointer-conversions)

[plan]: ../../work/plans/bug-fixes/closed/2026-12-17-shared-mutable-pointer-invariance-noref.md
