# Feature Plan

## Introduce checked byte slice conversion and hashing APIs

- Date: 2026-12-31
- Last edited: 2026-12-31
- Status: Draft
- Title: Add safe L1 byte slice companions for raw string conversion and data hashing
- Kind: Feature
- Priority: Medium
- Scheduling: Later work after API and implementation design review; the shared pointer safety fixes are closed.
- Subsystem: Standard library byte slices, owned strings and data hashing
- Modules:
  - `l1/compiler/shared/l1/stdlib/std/string.l1`
  - Proposed `l1/compiler/shared/l1/stdlib/std/hash.l1`
  - `l1/compiler/shared/l1/stdlib/std/bytes.l1`
  - `l1/compiler/shared/l1/stdlib/sys/rt.l1`, `l1/compiler/shared/l1/stdlib/sys/hash.l1`
  - Conditional runtime bridge files under `l1/compiler/shared/runtime/`, subject to later design.
- Test modules:
  - Proposed `l1/compiler/tests/byte_slice_apis_test.py`
  - Proposed `l1/compiler/tests/fixtures/byte_slice_apis/`
  - `l1/compiler/tests/l1c_build_run_multi_cu_test.py`
  - `l1/compiler/tests/l1c_arc_trace_regression_test.py`
  - `l1/compiler/tests/hash_runtime_test.py`
- Related:
  - [work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md][fixes]
  - [l1/docs/decisions/0015-slice-types-and-intrinsics.md][slices]
  - [l1/docs/decisions/0052-owned-dynamic-byte-buffers.md][buffers]
  - [l1/docs/decisions/0063-synchronous-byte-buffer-range-actions.md][actions]
  - [docs/decisions/0021-runtime-hash-semantic-domains-and-stability.md][hash-domains]

## Summary

Let ordinary L1 code copy a bounded byte slice into an owned string and hash a bounded byte slice without supplying an
unchecked pointer and count. Priority is Medium because these are useful convenience APIs after the underlying raw
contracts are corrected.

This separate later feature builds on the completed
[work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md][fixes]. Public names, exact range
parameters and the allocation/performance policy remain proposals for design review. Implementation requires a separate
request to proceed.

## ADR Impact

- Decision: Expose ordinary library functions that consume bounded byte slices and return owned strings or data hashes.
  - Scope: L1
  - Disposition: New ADR
  - ADR: `l1/docs/decisions/`
  - Rationale: The safe slice boundary and its relationship to the retained unsafe APIs are lasting public library
    choices.
- Decision: Borrow slice storage synchronously without retaining or returning a view.
  - Scope: L1
  - Disposition: Covered by ADR
  - ADR: `l1/docs/decisions/0015-slice-types-and-intrinsics.md`
  - Rationale: Existing slice lifetime and bounds rules already define the required borrowing behavior.
- Decision: Choose a copying library implementation or a direct runtime descriptor bridge for the first version.
  - Scope: L1
  - Disposition: Pending
  - ADR: None
  - Rationale: The initial allocation and runtime ABI tradeoff is intentionally open for later design.
- Decision: Hash slice bytes in the existing runtime DATA domain without promising stable numeric hashes.
  - Scope: Shared
  - Disposition: Covered by ADR
  - ADR: `docs/decisions/0021-runtime-hash-semantic-domains-and-stability.md`
  - Rationale: Input representation must not change semantic domains or the existing hash stability contract.

## Scope and dependencies

- Add checked byte slice companions for string construction and raw data hashing in L1.
- Preserve the unsafe pointer-and-count APIs and source contracts established by the completed prerequisite fixes.
- Reuse existing `byte[]`, `len`, indexing, subslicing, ownership and ordinary call semantics.
- Complete source/interface tests, native runtime mode checks, ownership traces and library documentation.
- Begin implementation after API and implementation design review and a separate request to proceed with this feature.

No L0 or L2 implementation is included. This feature adds no generic collection API, text decoding, stable hash format,
new slice escape permission, mutable string view or implicit conversion from a raw pointer to a slice.

## Proposed public behavior

The smallest proposed surface accepts a whole slice. A caller selects a range with the existing `slice` intrinsic. The
following names are illustrative and are not reserved.

```dea
// Proposed ordinary signatures.
// std.string
func bytes_slice_to_s(data: byte[]) -> string;

// Proposed std.hash module
func hash_bytes(data: byte[]) -> int;
```

For example, `bytes_slice_to_s(slice(bytes, start, count))` would validate the subrange under existing rules and return
an independent string. The helper would never modify the source. Embedded NUL, high-bit bytes and invalid UTF-8 would be
copied exactly, matching current byte-oriented string construction.

`hash_bytes` would return the same value as `rt_hash_data` on the same bytes within the same process, including the
empty sequence. It must not substitute `rt_hash_string`, combine individual byte hashes, or introduce a stable
cross-process or versioned hash promise.

Both helpers borrow the input only during the call. A returned string owns its contents independently. A returned hash
is a scalar. Existing rules still govern externally supplied backing, alias lifetime and conflicting concurrent access.
Checked slices provide a length and bounds checks, without extending the backing storage's lifetime.

## Feasibility and implementation choices

L1 source has checked slice indexing and subslicing, but no public operation that extracts a slice's data pointer. The
emitted byte slice C descriptor has length and data fields. Using that representation directly in a runtime helper would
require an explicit runtime ABI and declaration decision.

| Approach                                                  | Benefit                                                                           | Cost and design impact                                                                                               |
| --------------------------------------------------------- | --------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| Copy through an owned ByteBuffer in L1 source.            | Reuses existing library contracts and needs no compiler or runtime ABI extension. | Adds O(n) staging allocation/copy work in addition to the resulting string or hash operation.                        |
| Add a runtime helper accepting the byte slice descriptor. | Can avoid staging and access the bounded source directly.                         | Adds public C declarations, descriptor validation, ABI/interface obligations and runtime preparation/inventory work. |

**Proposed first version.** Use the library copying path unless later workload evidence justifies a direct runtime
bridge. This recommendation remains open for later design. Do not select an approach by claiming an unmeasured speedup.

The library path can reserve a scoped `std.bytes::ByteBuffer`, copy with `append_range(source, 0, len(source))`, and use
`to_string` for conversion. Hashing can use a private synchronous `with_raw_range` callback to call unsafe
`rt_hash_data`. Its scalar result can travel through the existing range-action result without allocating a callback
context or retaining any pointer.

This import direction has no current cycle. `std.bytes` depends on runtime bindings, `std.assert` and `std.integer`,
without importing `std.string` or `sys.hash`. A high-level `std.hash` module would keep `sys.hash` as the raw extern
binding module. Recheck the dependency graph before implementation.

Do not promise an exact empty-input allocation count until the implementation policy is selected. Empty conversion and
hashing must remain valid, and a raw helper's non-null pointer rule must be satisfied internally even for zero bytes.

## Proposed implementation phases

1. After the prerequisite fixes close, settle the design questions below. Inspect the live library naming and module
   graph, confirm runtime ABI requirements for the chosen approach and finalize the ADR dispositions.
2. Add binary and empty-slice fixtures and the source/interface acceptance cases. Define the expected behavior using
   existing string byte construction and same-process DATA hashing as independent references.
3. Implement the two ordinary public helpers. Bound every read by the supplied slice, preserve single evaluation of
   slice/range arguments and release any staging resource on every exit. Keep private unsafe proofs inside the helpers.
4. Regenerate bundled semantic interfaces and prepared modules. Add the new module/API to the normal documentation,
   module inventory and example validation. Preserve the existing unsafe raw functions.
5. Run the acceptance matrix and the L1 validation gates. Record allocation measurements if they are used to choose or
   justify the implementation, then document the final cost and ownership contracts.

## Acceptance criteria

| Area          | Required evidence                                                                                                             |
| ------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| Inputs        | Empty slice, full fixed array, interior and zero-length subranges, and nested `slice` calls.                                  |
| Binary data   | Embedded NUL, all 256 byte values, high-bit bytes and invalid UTF-8 copied without decoding.                                  |
| Bounds        | Invalid subranges retain existing failures in default, basic and unchecked runtime modes.                                     |
| Ownership     | Source remains unchanged, output strings remain valid after source mutation/release, and staging is cleaned up.               |
| Evaluation    | Side effects in source/range operands occur once and keep existing short-circuit and cleanup order.                           |
| Hashes        | Match the raw DATA hash on identical bytes in the same process, including empty input.                                        |
| Safety typing | Source and interface-only clients call the new functions in ordinary code while raw operations still require unsafe contexts. |
| Interfaces    | Exported signatures, module imports and prepared artifacts agree with source compilation.                                     |
| Runtime       | Native tests pass all three checking modes, with balanced generated-program ARC/memory traces and valid sanitizer runs.       |

Run focused native/interface/ARC tests first, then `make test-ci check-examples` from `l1/` using the required explicit
bootstrap and supported C compiler selection. Run shared repository checks if module inventories or shared tooling
change. Run C documentation checks if the selected approach changes C contracts. Keep native Linux, macOS and Windows
evidence distinct and record unavailable platform validation.

## Diagnostics and documentation

This is a library feature. Reuse existing slice bounds failures, lifetime diagnostics and `TYP-0782` for retained raw
API calls. No new compiler diagnostic code or reservation is proposed. Recheck the live catalog if later design changes
introduce a new diagnostic condition.

Update the L1 library reference, ownership guidance, module inventory and examples with the final names, binary
semantics, allocation cost and synchronous borrow contract. A runtime bridge, if selected, also requires complete C
definition contracts, matching header briefs and applicable ABI/inventory tests.

## Decisions for later design

These questions are intentionally left for this separately scheduled feature and do not block the shared fixes.

1. Final module and function names, including whether the safe hash helper belongs in a new `std.hash` module.
2. Whole-slice functions alone or additional explicit start/count parameters. Whole slices plus `slice` are proposed.
3. Whether staging allocation/copying is acceptable for the first version, or a direct runtime bridge is required.
4. Any observable empty-input allocation guarantee. The proposed default makes no fixed allocation-count promise.

Before implementation, resolve these questions and review the complete proposal. Before closure, resolve every pending
ADR record, create/index the new L1 ADR, update covered ADR links, move the plan into `closed/` and update its roadmap
entries and incoming links.

[actions]: ../../../docs/decisions/0063-synchronous-byte-buffer-range-actions.md
[buffers]: ../../../docs/decisions/0052-owned-dynamic-byte-buffers.md
[fixes]: ../../../../work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md
[hash-domains]: ../../../../docs/decisions/0021-runtime-hash-semantic-domains-and-stability.md
[slices]: ../../../docs/decisions/0015-slice-types-and-intrinsics.md
