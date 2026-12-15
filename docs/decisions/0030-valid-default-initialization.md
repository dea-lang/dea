# ADR-0030: Valid Default Initialization

- Decision date: 2026-12-15
- Last edited: 2026-12-15
- Status: Accepted

## Context

L0 and L1 use zero initialization for allocations without arguments. L1 also pads short fixed-array literals with
zeroes. A zeroed field of type `int*` can yield a null pointer. Copying that field into an `int*?` then produces absence
even though injecting a non-null value must produce presence.

## Decision

In L0 and L1, allow an omitted initializer only when zero initialization produces a valid value of the resolved type.
Apply the rule to `new T`, `new T()` and each omitted tail of an L1 array literal.

- A non-null pointer requires an explicit value. This includes safe and unsafe L1 function pointers, even when the
  function returns an optional.
- An outer optional defaults to absence. Its payload is inactive.
- A struct requires defaults for all its fields. A fixed array requires a default for its element type.
- For an embedded enum, tag zero selects the first variant. Check only its payload. An empty enum has no default.
  Allocating an enum directly still requires a variant.

Preserve the existing defaults for scalars such as integers and strings. Resolve aliases before applying these rules.

## Rationale

The checker knows which values will be observable. It can reject an invalid default at the omission and identify the
field or element that needs a value. Checking inactive payloads would unnecessarily reject absent optionals and enums
whose first variant carries no pointers.

## Consequences

Code that allocated invalid storage and assigned its fields later must supply the required values at construction. An
optional field expresses intentional absence. Complete array literals and explicit fills remain available. No change to
pointer representation, raw allocation or cleanup is required.

## Related Plans

- [work/plans/bug-fixes/closed/2026-12-15-shared-non-null-default-initialization-noref.md][defaults]

## Current Docs

- [l0/docs/reference/ownership.md][l0-ownership]
- [l1/docs/reference/ownership.md][l1-ownership]
- [l1/docs/decisions/0011-fixed-size-array-policy.md][arrays]
- [docs/specs/compiler/diagnostic-code-catalog.md][diagnostics]

[arrays]: ../../l1/docs/decisions/0011-fixed-size-array-policy.md
[defaults]: ../../work/plans/bug-fixes/closed/2026-12-15-shared-non-null-default-initialization-noref.md
[diagnostics]: ../specs/compiler/diagnostic-code-catalog.md
[l0-ownership]: ../../l0/docs/reference/ownership.md
[l1-ownership]: ../../l1/docs/reference/ownership.md
