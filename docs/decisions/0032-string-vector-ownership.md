# ADR-0032: String Vector Ownership

- Decision date: 2026-12-16
- Last edited: 2026-12-16
- Status: Accepted

## Context

L0 and L1 store strings in raw vector slots. Each live slot owns one ARC reference. A transparent alias allowed callers
to pass a string vector to generic cleanup, which discarded the storage without releasing its contents. Releasing a
string manually also left a stale copy in the slot that survived a shrink. The next assignment released that copy again.

## Decision

In L0 and L1, `StringVector` is a distinct struct that owns a `VectorBase*`. The `sv_*` operations manage its logical
contents and lifetime. Removing a string replaces the live slot with the static empty string through ARC assignment
before shortening the vector. Clearing and destruction use the same removal operation.

The storage field permits a short-lived borrow for low-level reads such as passing a counted argument span to a
synchronous runtime call. Clients must keep the owner alive and unchanged during the borrow and must never dispose of
the backing vector independently.

## Rationale

Ordinary argument checking rejects accidental raw cleanup even when a vector passes through another function. Ownership
follows the declared container type. Raw buffers with the same element size as a string retain their existing behavior.
Typed assignment both releases the old reference and establishes a safe value for the next write.

## Consequences

- Each string vector requires one additional wrapper allocation. Generic vectors carry no additional state.
- Code relying on the old alias must move to typed operations and rebuild against the new standard library.
- Explicit access to raw storage remains a low-level responsibility. The type distinction protects calls on the wrapper
  but cannot enforce the lifetime of an explicitly borrowed pointer.

## Related Plans

- [work/plans/bug-fixes/closed/2026-12-15-shared-string-vector-cleanup-misuse-noref.md][cleanup]

## Current Docs

- [docs/decisions/0002-arc-ownership-model.md][arc]
- [l0/docs/reference/ownership.md][l0-ownership]
- [l0/docs/reference/standard-library.md][l0-library]
- [l1/docs/reference/ownership.md][l1-ownership]
- [l1/docs/reference/standard-library.md][l1-library]

[arc]: 0002-arc-ownership-model.md
[cleanup]: ../../work/plans/bug-fixes/closed/2026-12-15-shared-string-vector-cleanup-misuse-noref.md
[l0-library]: ../../l0/docs/reference/standard-library.md
[l0-ownership]: ../../l0/docs/reference/ownership.md
[l1-library]: ../../l1/docs/reference/standard-library.md
[l1-ownership]: ../../l1/docs/reference/ownership.md
