# ADR-0034: Optional Unwrap Before Payload Conversion

- Decision date: 2026-12-19
- Last edited: 2026-12-19
- Status: Accepted

## Context

L0 and L1 allow an explicit cast to remove an optional layer when its payload is assignable to the destination.
Previously, the backends checked presence only when the payload and destination types matched exactly. A cast from
`int*?` to `void*` could yield null as a non-optional pointer. A cast from `byte?` to `int` emitted an invalid C cast of
the optional wrapper.

## Decision

An explicit cast from `T?` to a non-optional destination removes exactly one optional layer. If the payload is
assignable to the destination, lowering evaluates the operand once, checks presence, extracts the payload in its own
type, and applies the permitted conversion. Dynamic absence fails with `unwrap of empty optional` in every runtime mode.
A provably absent pointer-shaped operand retains the compile-time `TYP-0701` diagnostic. An unsupported payload
conversion is rejected with `TYP-0230`.

Casts that retain an optional layer continue to preserve absence. The pointer conversion after an unwrap follows
[ADR-0033](0033-mutable-pointer-invariance.md).

## Rationale

Presence belongs to the source optional representation. Performing the check before converting the payload prevents both
a missing failure and a C type mismatch. The same order applies to pointer-shaped optionals and value wrappers.

## Consequences

Accepted casts that unwrap and convert now fail on absence and produce valid C for present values. Programs relying on
the previous null raw pointer result must handle absence explicitly. Optional representations, ownership rules, and the
set of permitted payload conversions remain unchanged.

## Related Plans

- [work/plans/bug-fixes/closed/2026-12-17-shared-optional-unwrap-conversions-noref.md][plan]

## Current Docs

- [l0/docs/reference/grammar.md](../../l0/docs/reference/grammar.md#explicit-optional-unwrap-with-conversion)
- [l1/docs/reference/grammar.md](../../l1/docs/reference/grammar.md#explicit-optional-unwrap-with-conversion)

[plan]: ../../work/plans/bug-fixes/closed/2026-12-17-shared-optional-unwrap-conversions-noref.md
