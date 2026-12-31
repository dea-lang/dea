# ADR-0037: Raw Linear Map Storage and Alignment

- Decision date: 2026-12-31
- Last edited: 2026-12-31
- Status: Accepted

## Context

L0 and L1 raw `std.linear_map` entries contain a `LinearMapEntryBase` header followed by key and value byte ranges.
Using the packed payload size as the backing vector stride misaligned later headers when key or value sizes were odd.
Zero-length values also need an addressable location under the existing raw element-selection contract.

## Decision

Compute raw entry storage with checked arithmetic. Reject negative payload sizes and capacities, and reject overflow in
header/payload additions, alignment rounding and allocation products before allocating storage.

Keep the key immediately after the header and the value immediately after the key. Reserve an extra byte when the value
size is zero. Round the resulting entry size up to a multiple of `sizeof(LinearMapEntryBase)` and record it as the
backing vector's element size. Allocation, growth, removal and full-slot clearing use that recorded stride.

Hashes, comparisons and payload copies use the declared key and value byte counts. Exclude padding from those
operations. A raw payload address provides byte storage; recovering a typed pointer requires a separate alignment,
representation and lifetime proof. Raw byte copies leave ARC ownership with the caller. String/string and int/string
specializations retain their separate typed layouts and ARC handling.

## Rationale

A C struct's size preserves its alignment across adjacent elements. A stride rounded to that size keeps each header
aligned without a fixed host width or a new alignment intrinsic. Keeping payload offsets unchanged preserves the raw
byte contract. The extra byte permits an addressable empty value even at an exact alignment boundary.

## Consequences

- Rebuild consumers that inspect raw map backing strides.
- Caller-provided input ranges must remain readable for the declared byte counts, valid through growth and disjoint from
  the destination where copying requires it. L1 retains unsafe markers for these unchecked obligations.
- Tests cover odd and zero payload sizes, growth, removal, replacement and reuse. Separate regressions distinguish
  payload addition, alignment rounding, spare-byte and allocation multiplication overflow in every runtime mode.
- This decision records the L0/L1 repair. L2 migration remains owned by its stable L1 catch-up plan.

## Related Plans

- [work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md][fixes]

## Current Docs

- [l0/docs/reference/standard-library.md][l0-library]
- [l1/docs/reference/standard-library.md][l1-library]
- [l1/docs/reference/grammar.md][unsafe]

[fixes]: ../../work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md
[l0-library]: ../../l0/docs/reference/standard-library.md
[l1-library]: ../../l1/docs/reference/standard-library.md
[unsafe]: ../../l1/docs/reference/grammar.md#unsafe-contexts
