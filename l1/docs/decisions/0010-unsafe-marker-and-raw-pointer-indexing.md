# ADR-0010: Unsafe Marker and Raw-Pointer Indexing

- Decision date: 2026-05-08
- Last edited: 2026-12-31
- Status: Accepted

## Context

L1 needs raw-pointer indexing (`ptr[i]` for `ptr: T*`) for low-level systems code. Unlike fixed-size array indexing
(which is bounds-checked), raw-pointer indexing has no upper-bound to check against and is inherently unsafe: the caller
must prove the index is in range, and the compiler cannot verify this statically.

Typed recovery from a raw pointer and calls to functions with unchecked preconditions also require a visible
acknowledgement at the point of use.

## Decision

An `unsafe func` body and a lexical `unsafe { ... }` statement establish an unsafe context. An unsafe block has ordinary
block scope, control flow and cleanup. It restores the surrounding context on exit and leaves the function signature
unchanged.

The compiler requires an unsafe context for three operations.

- Recovering a typed pointer from `void*` with an explicit cast, including nullable forms. The directional rule in
  [docs/decisions/0033-mutable-pointer-invariance.md](../../../docs/decisions/0033-mutable-pointer-invariance.md) still
  rejects implicit recovery inside an unsafe context.
- Indexing a non-null raw pointer with a sized pointee. Check that the integer offset fits the runtime's signed `int`
  domain even when pointer validation is disabled.
- Calling a function whose resolved type is `unsafe func`, including imported and external functions, indirect calls and
  callbacks unwrapped from nullable values.

Function types with and without the marker remain distinct. Ordinary dereference and field access remain available
outside unsafe contexts. The compiler's runtime checking modes are independent of this lexical rule.

## Rationale

A function signature exposes preconditions that callers must establish. A block lets an ordinary wrapper take
responsibility for a local operation when it can establish those preconditions itself. Checking the resolved type
preserves the obligation across aliases and separate compilation.

## Consequences

- Existing callers must audit the preconditions of unsafe operations. Use a narrow block when the proof is local and
  retain an unsafe signature when the caller must supply it.
- A cast cannot verify the storage type, lifetime, extent, alignment or permissions. Unsafe blocks preserve runtime
  checks, ARC cleanup and slice escape restrictions. Unchecked execution retains the existing pointer validation
  opt-out.

Unchecked byte range APIs carry the unsafe marker, including `std.string::bytes_to_s`,
`sys.rt::rt_string_from_byte_array` and `sys.hash::rt_hash_data`. Their callers prove the readable initialized extent
and lifetime. Wrappers with a bounded input may establish that proof locally and retain an ordinary signature. The
runtime C extern ABI is unchanged, while Dea function types, mangled library symbols and interfaces require dependent
rebuilds.

## Related Plans

- [work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md][pointer-fixes]

- [work/plans/features/closed/2026-12-19-shared-explicit-raw-pointer-recovery-noref.md][recovery]

- [work/plans/bug-fixes/closed/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md][assignment-order]

- [l1/work/plans/features/closed/2026-05-08-unsafe-function-marker-noref.md][unsafe-marker]

- [l1/work/plans/features/closed/2026-05-09-raw-pointer-indexing-semantics-noref.md][ptr-indexing]

- [l1/work/initiatives/closed/0004-array-primitives-and-unsafe-marker.md][initiative]

- [l1/work/plans/features/closed/2026-12-27-checked-integer-conversions-and-intrinsics-noref.md][conversions]

## Current Docs

- [l1/docs/reference/grammar.md](../reference/grammar.md#unsafe-contexts)
- [l1/docs/reference/standard-library.md](../reference/standard-library.md): raw range preconditions and bounded
  wrappers
- [l1/docs/reference/design-decisions.md][design-decisions]: §7 (pointer and ownership policy, pointer indexing)

[assignment-order]: ../../../work/plans/bug-fixes/closed/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md
[conversions]: ../../work/plans/features/closed/2026-12-27-checked-integer-conversions-and-intrinsics-noref.md
[design-decisions]: ../reference/design-decisions.md
[initiative]: ../../work/initiatives/closed/0004-array-primitives-and-unsafe-marker.md
[pointer-fixes]: ../../../work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md
[ptr-indexing]: ../../work/plans/features/closed/2026-05-09-raw-pointer-indexing-semantics-noref.md
[recovery]: ../../../work/plans/features/closed/2026-12-19-shared-explicit-raw-pointer-recovery-noref.md
[unsafe-marker]: ../../work/plans/features/closed/2026-05-08-unsafe-function-marker-noref.md
