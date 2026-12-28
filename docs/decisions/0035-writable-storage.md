# ADR-0035: Writable Storage and Assignment Targets

- Decision date: 2026-12-28
- Last edited: 2026-12-28
- Status: Accepted

## Context

The assignment grammar admits expressions that produce values without designating storage. Emitting them as C
destinations can reject a program late or silently change a temporary. Using the spelling of a name to track ownership
can also revive a dropped local after a store to a different declaration.

## Decision

L0 and L1 resolve an assignment target to writable storage during semantic analysis. Use the resolved declaration,
including qualification and shadowing, and follow the typed path to the selected storage.

- A mutable binding can be replaced as a whole. Parentheses preserve the location. A by-value parameter and a mutable
  pattern binding designate their own slots.
- An embedded field inherits the writability of its containing storage. The same holds for an L1 fixed-array element or
  row. These projections can write part of the owning binding.
- A dereference, a field reached through a pointer, or an L1 index into a raw pointer or slice selects separate backing.
  A call can supply the pointer. Writing the pointee does not replace the pointer.
- A literal, computation, cast result, function declaration or temporary value supplies no assignment slot. Projecting
  an embedded field from a temporary does not make it writable. An L1 mutable variable of function type is a slot.
- L1 constants remain immutable through qualification and embedded projections. Forming a mutable view requires writable
  backing. To modify a copy of a constant array, first bind a separate mutable array.

Selecting an entire local for replacement does not read it. After `drop p`, only a successful store to that whole
binding revives it. Reads needed to select a projection or evaluate the RHS must still be live. A propagating `?` skips
the store, so active cleanup runs with the liveness state on that exit.

## Rationale

In `make_box().value = v` the write would disappear with the temporary. In `get_pointer().value = v` the pointer selects
a distinct object. For a parameter `box` passed by value, `box.text = v` replaces part of the callee's own copy. If that
field owns a string, the callee must be able to release its copy independently of the caller.

After `drop p`, `(p) = fresh()` restores the local on success. A store to `other::p` leaves the local dropped. In
`(p) = maybe_fresh()?`, a cleanup reachable on absence still needs a live `p` if it reads that binding.

## Consequences

The checker, flow analysis and backend must agree on the binding and storage path. Preserve specific lookup and
projection errors. Use `TYP-0317` for an otherwise valid value without a writable location, `TYP-0360` for L1 constant
storage and `TYP-0150` for a dropped binding read. A type mismatch on a valid assignment still uses `TYP-0311`. Static
writability alone cannot keep an allocation live through the RHS. See
[docs/decisions/0031-expression-evaluation-order.md][order] for sequencing,
[docs/decisions/0010-checked-runtime-pointer-access-validation.md][checks] for access validation and
[docs/decisions/0002-arc-ownership-model.md][arc] for ownership.

## Related Plans

- [work/plans/bug-fixes/closed/2026-12-27-shared-assignment-targets-and-borrowed-arc-noref.md][assignment-targets]

## Current Docs

- [l0/docs/reference/grammar.md](../../l0/docs/reference/grammar.md)
- [l0/docs/reference/ownership.md](../../l0/docs/reference/ownership.md)
- [l1/docs/reference/grammar.md](../../l1/docs/reference/grammar.md)
- [l1/docs/reference/ownership.md](../../l1/docs/reference/ownership.md)
- [docs/specs/compiler/diagnostic-code-catalog.md](../specs/compiler/diagnostic-code-catalog.md)

[arc]: 0002-arc-ownership-model.md
[assignment-targets]: ../../work/plans/bug-fixes/closed/2026-12-27-shared-assignment-targets-and-borrowed-arc-noref.md
[checks]: 0010-checked-runtime-pointer-access-validation.md
[order]: 0031-expression-evaluation-order.md
