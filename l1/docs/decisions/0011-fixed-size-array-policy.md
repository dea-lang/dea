# ADR-0011: Fixed-Size Array Policy

- Decision date: 2026-05-10
- Last edited: 2026-12-31
- Status: Accepted

## Context

L0 deferred array types entirely. L1 needed a concrete array model for systems-level programs. The question was what
kind of arrays to support first: heap-allocated dynamic slices, stack-allocated fixed-size arrays, or something else?

## Decision

Fixed-size arrays are first-class value types spelled `T[N]`, where `N` is a positive compile-time `int` constant
expression:

- Suffix order is source-significant across pointer, nullable, and array suffixes: `T*[N]` is an array of pointers;
  `T[N]*` is a pointer to an array.
- Adjacent dimensions preserve C-like source order: `int[2][3]` is two rows of three `int` values.
- Array literals `[a, b]` require a known fixed-size array target. Reject overlong lists. Zero-pad an omitted tail only
  when the element type has a valid default under [docs/decisions/0030-valid-default-initialization.md][defaults-adr].
  Apply the same rule to nested rows after choosing between an outer literal and a row fill.
- Array fill constructor: `T[N](value)` fills all elements with `value`.
- Array indexing evaluates the base and index once and checks `index < 0 || index >= N` before narrowing the index. The
  check uses the operand's full integer range for both reads and writes. A panic reports the offending value. An
  assignment keeps the checked index even if the right-hand side changes the variable that supplied it.
- Raw pointer indexing (`ptr[i]` where `ptr: T*`) remains a source-unsafe operation and requires an unsafe context (see
  [ADR-0010][adr-unsafe]); checked runtime builds may still validate the access dynamically.

## Rationale

- Fixed-size arrays as value types are the simplest starting point: no allocator, no length field, no fat pointer, just
  a block of values with a statically-known layout.
- Bounds-checked indexing by default is consistent with the UB-free language contract; raw pointer indexing is gated on
  `unsafe` because it requires the caller to prove safety manually.
- Source-significant suffix order (`T*[N]` vs `T[N]*`) matches the intuition that suffixes compose left-to-right from
  the base type outward.

## Consequences

- `T[N]` arrays participate in ARC: slot-replacement semantics apply when `T` transitively contains ARC-managed data;
  `ptr[index] = value` follows the same ownership discipline as ordinary assignment.
- Arrays of non-null pointers require complete literals or explicit fills. An array of optional pointers can use a short
  literal because omitted elements default to absence.
- Array literals and fill constructors are contextual-only: they require a known destination type and do not have a
  standalone type.

## Related Plans

- [work/plans/features/closed/2026-12-19-shared-explicit-raw-pointer-recovery-noref.md][recovery]
- [l1/work/plans/bug-fixes/closed/2026-12-30-row-access-sequencing-and-contextual-c-dependencies-noref.md][dependencies]
- [work/plans/bug-fixes/closed/2026-12-30-shared-array-trials-row-slices-loop-exits-and-query-order-noref.md][array-trials]
- [work/plans/bug-fixes/closed/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md][assignment-order]
- [l1/work/plans/features/closed/2026-05-10-fixed-size-array-primitive-noref.md][arrays]
- [l1/work/plans/features/closed/2026-06-17-stage1-const-value-grammar-contexts-noref.md][const-contexts]
- [l1/work/initiatives/closed/0004-array-primitives-and-unsafe-marker.md][initiative]
- [work/plans/bug-fixes/closed/2026-12-15-shared-non-null-default-initialization-noref.md][defaults]
- [l1/work/plans/features/closed/2026-12-27-checked-integer-conversions-and-intrinsics-noref.md][conversions]

## Current Docs

- [l1/docs/reference/design-decisions.md][design-decisions]: §7.1 (fixed-size array policy)
- [l1/docs/reference/grammar.md][grammar]: fixed-size array suffix grammar

[adr-unsafe]: 0010-unsafe-marker-and-raw-pointer-indexing.md
[array-trials]: ../../../work/plans/bug-fixes/closed/2026-12-30-shared-array-trials-row-slices-loop-exits-and-query-order-noref.md
[arrays]: ../../work/plans/features/closed/2026-05-10-fixed-size-array-primitive-noref.md
[assignment-order]: ../../../work/plans/bug-fixes/closed/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md
[const-contexts]: ../../work/plans/features/closed/2026-06-17-stage1-const-value-grammar-contexts-noref.md
[conversions]: ../../work/plans/features/closed/2026-12-27-checked-integer-conversions-and-intrinsics-noref.md
[defaults]: ../../../work/plans/bug-fixes/closed/2026-12-15-shared-non-null-default-initialization-noref.md
[defaults-adr]: ../../../docs/decisions/0030-valid-default-initialization.md
[dependencies]: ../../work/plans/bug-fixes/closed/2026-12-30-row-access-sequencing-and-contextual-c-dependencies-noref.md
[design-decisions]: ../reference/design-decisions.md
[grammar]: ../reference/grammar.md
[initiative]: ../../work/initiatives/closed/0004-array-primitives-and-unsafe-marker.md
[recovery]: ../../../work/plans/features/closed/2026-12-19-shared-explicit-raw-pointer-recovery-noref.md
