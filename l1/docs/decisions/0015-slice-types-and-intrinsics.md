# ADR-0015: Slice Types and `len`/`slice` Intrinsics

- Decision date: 2026-06-16
- Last edited: 2026-12-30
- Status: Accepted

## Context

L1 had owning fixed-size value arrays `T[N]` (see [ADR-0011][adr-arrays]) but no variable-length contiguous view. APIs
needing variable-length spans had to fall back to library containers or raw pointers. L1 initially had no borrow checker
or lifetime inference, so a general escape-capable reference type was out of reach. The question was how to introduce a
first slice surface that is useful for parameters and local spans without committing to ownership or lifetime analysis.

## Decision

Slices are first-class non-owning views spelled `T[]`, layered on top of fixed arrays:

- A slice uses the explicitly selected single-letter LBI component `W<elem>` and lowers to a descriptor
  `typedef struct __deaW<elem> { dea_int len; T *data; }`, copied by value with no retain, release, cleanup, or
  ownership transfer; the underlying fixed array remains the sole owner of the storage.
- In the descriptor, `T` denotes the actual storage of one element. For an array element it is a typedef of the raw row,
  with the row's dimensions, alignment and stride. Indexing and subviews preserve the original location. Loading a row
  by value uses the array wrapper. Borrowing a row never requires a pointer to that wrapper.
- The initial surface supports `T[]`, `T*[]`, and `T?[]`. `T[]?` and `T[]*` are rejected so the non-owning escape
  restrictions are not weakened. The inferred-length form `T[_]` is reserved and rejected by the parser, never `T[]`.
- Slices are accepted only as local variables, parameters, and call arguments. They are rejected as function return
  types, returned expressions, struct fields, top-level `let` bindings, and enum (heap) payload fields.
- A fixed array `T[N]` converts to `T[]` only in known slice target contexts: function arguments, annotated local
  initialization, and assignment to an existing slice variable. There is no unconstrained C-style array decay.
- Two compiler-owned `dea` prelude intrinsics are added (see [ADR-0002][adr-prelude]): `len(x)` returns the `int` length
  of a fixed array or slice, and `slice(x)`, `slice(x, start)`, `slice(x, start, count)` build a `T[]` over a fixed
  array or slice. The third argument specifies the element count.
- Check integer indexes, starts and counts at their original widths before converting to `int` or performing pointer
  arithmetic. An index must identify an element. An assignment uses the checked index even if the right-hand side
  changes its source. A start may equal the length and the count must fit the remaining length. A zero-length result
  uses `len = 0` and `data = NULL`.

Explicit `slice` and implicit conversion borrow the original array location. Preserve its origin through parentheses,
identity casts and projections, even when selecting a field or row calls a function. Evaluate each selector once. Only a
genuine array rvalue needs temporary backing. A constant array cannot supply a mutable view (`TYP-0360`). An explicit
mutable array copy supplies independent storage. Exposing a by-value parameter's array through a view requires
independent ownership of its ARC elements.

Capture both data and length before indexing a slice. Rebinding the descriptor cannot redirect the operation. Keep any
known enclosing owner through an inline range or row projection. A fresh selection through a stored descriptor uses the
active mode's lookup coverage. Initially untracked backing remains possible, but a pending access cannot forget a known
owner or adopt a new registration at the same address. Follow
[l1/docs/decisions/0072-indexed-access-failure-order.md][index-order] for competing failures.

## Rationale

- In `slice(boxes[next()].items)[0] = v`, a temporary array copy would absorb the write. Calling `next` changes how the
  row is selected without changing who owns it. A descriptor contains no read-only qualifier or lifetime token, so
  forming the view must respect mutability and any pending access must preserve its own evidence.
- A non-owning, escape-restricted descriptor is the smallest slice surface that is useful for parameters and spans
  without a general borrow checker or lifetime-parameter system.
- Conservatively rejecting returns and long-lived storage keeps the "underlying array owns the storage" invariant
  explicit, so slice descriptor copies stay plain value copies. If the compiler materializes a fixed-array rvalue to
  back a slice, that temporary still follows normal array cleanup rules.
- Restricting `T[N] -> T[]` to known target contexts keeps ownership explicit and avoids C-style array decay.
- The `W` slice component follows the LBI single-letter rule and denotes a non-owning window over contiguous storage. It
  remains distinct from the `S` nominal struct leaf.
- Reusing the `dea` prelude for `len`/`slice` keeps intrinsics in the normal symbol/module system with the same
  shadowing behavior as `sizeof`, `ord`, and `is`.

## Consequences

L1 now checks lexical backing lifetimes after successful expression typing. Backing storage must outlive its destination
binding or storage, including indexed descriptor stores. Aliases preserve actual origins; control-flow joins and loop
fixed points account for cleanup and iteration scopes. An assignment is rejected even if later restoration would prevent
an eventual read. Unprovable caller-owned transfers fail with `TYP-0818`. Wrapper containment follows arrays,
nullable/pointer types, and resolved source/interface aliases while preserving callable slice parameters. Materialized
backing keeps its real scope; the checker does not introduce copies or extend lifetimes. Unowned nullable ARC carriers
require an explicit owning array binding before borrowing their payload.

- Slice descriptor copies do not retain or release elements. When a slice is backed by a compiler-materialized
  fixed-array rvalue, that backing array remains scope-owned and is cleaned up when it transitively contains ARC-managed
  data.
- The escape restrictions are enforced at signature-resolution time (return types, struct fields, top-level lets, enum
  payloads), so a function can never declare a slice return type.
- Dynamic buffers, shared buffers, address-of (`&`), broader pointer arithmetic, and slice-of-slice ergonomics remain
  future work. L1-defined variadic functions now use a slice-typed callee parameter and caller-owned packs as recorded
  by [ADR-0017][adr-variadics]; C variadic FFI remains separate.

## Related Plans

- [work/plans/bug-fixes/closed/2026-12-30-shared-array-trials-row-slices-loop-exits-and-query-order-noref.md][array-trials]

- [work/plans/bug-fixes/closed/2026-12-27-shared-assignment-targets-and-borrowed-arc-noref.md][assignment-targets]

- [work/plans/bug-fixes/closed/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md][assignment-order]

- [l1/work/plans/bug-fixes/closed/2026-10-29-borrowed-slice-escape-noref.md][lifetime-fix]

- [l1/work/plans/features/closed/2026-05-19-stage1-slices-len-slice-intrinsics-noref.md][slices]

- [l1/work/plans/features/closed/2026-05-10-fixed-size-array-primitive-noref.md][arrays-plan]

- [l1/work/plans/features/closed/2026-12-27-checked-integer-conversions-and-intrinsics-noref.md][conversions]

## Current Docs

- [l1/docs/reference/design-decisions.md][design-decisions]: §7.2 (slice policy) and §10 (`dea` prelude)
- [l1/docs/reference/grammar.md][grammar]: slice suffix and `len`/`slice` notes
- [l1/docs/reference/ownership.md][ownership]: non-owning slice semantics
- [l1/docs/reference/c-backend-design.md][backend]: slice descriptor lowering and checked access
- [l1/docs/specs/compiler/abi.md][abi]: `W` slice type-component encoding and ABI decision rule

[abi]: ../specs/compiler/abi.md
[adr-arrays]: 0011-fixed-size-array-policy.md
[adr-prelude]: 0002-dea-virtual-prelude-module.md
[adr-variadics]: 0017-l1-variadic-functions.md
[array-trials]: ../../../work/plans/bug-fixes/closed/2026-12-30-shared-array-trials-row-slices-loop-exits-and-query-order-noref.md
[arrays-plan]: ../../work/plans/features/closed/2026-05-10-fixed-size-array-primitive-noref.md
[assignment-order]: ../../../work/plans/bug-fixes/closed/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md
[assignment-targets]: ../../../work/plans/bug-fixes/closed/2026-12-27-shared-assignment-targets-and-borrowed-arc-noref.md
[backend]: ../reference/c-backend-design.md
[conversions]: ../../work/plans/features/closed/2026-12-27-checked-integer-conversions-and-intrinsics-noref.md
[design-decisions]: ../reference/design-decisions.md
[grammar]: ../reference/grammar.md
[index-order]: 0072-indexed-access-failure-order.md
[lifetime-fix]: ../../work/plans/bug-fixes/closed/2026-10-29-borrowed-slice-escape-noref.md
[ownership]: ../reference/ownership.md
[slices]: ../../work/plans/features/closed/2026-05-19-stage1-slices-len-slice-intrinsics-noref.md
