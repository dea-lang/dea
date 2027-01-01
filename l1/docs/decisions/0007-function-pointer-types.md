# ADR-0007: Function Pointer Types

- Decision date: 2026-04-18
- Last edited: 2027-01-01
- Status: Accepted

## Context

L1 programs need to store, pass, and call functions as first-class values, for callbacks, dispatch tables, and
higher-order patterns. The question was how to spell function pointer types and what their semantics should be.

## Decision

Function pointer types are spelled `func(T1, T2) -> U` and `unsafe func(T1, T2) -> U`:

- Bare references to top-level functions have the function pointer type matching their signature; they can be stored,
  passed, returned, and called indirectly.
- Generated C uses `dea_func_*` typedefs over plain C function pointers. Safe and unsafe callbacks share a typedef when
  their C signatures match. A variadic callback also shares a typedef with its fixed-slice equivalent because the final
  parameter lowers to the same slice descriptor.
- L1 compatibility requires matching arity, parameter types, result type, variadic status and `unsafe` marker.
- Nullable function pointers use the `T?` model: `(func(...) -> U)?`. The parentheses are needed because
  `func(...) -> U?` means a non-null function returning nullable `U`.
- Lambdas, closures, method pointers, and C variadic function pointers are explicitly out of scope for the current
  bootstrap.

The `unsafe` marker is part of the resolved function type. Calling such a value requires an unsafe context under
[ADR-0010](0010-unsafe-marker-and-raw-pointer-indexing.md), including after optional extraction.

## Rationale

- Spelling the type as `func(...)` rather than a C-style pointer syntax keeps the L1 type system consistent: function
  types are just types, not a special pointer category.
- Checking the resolved L1 signature preserves the call syntax and safety requirements even when two callbacks have the
  same C representation.
- Nullable function pointers via the standard `(T)?` pattern reuse the existing nullable machinery rather than inventing
  a new null-function-pointer primitive.

## Consequences

- Sharing a C typedef leaves LBI symbols, interface signatures and semantic fingerprints unchanged.
- Copying or passing a compatible unsafe function value preserves its call-site requirement.

## Related Plans

- [work/plans/bug-fixes/closed/2026-12-31-shared-wrapper-declarations-and-callable-identities-noref.md][wrapper-identities]
- [work/plans/features/closed/2026-12-19-shared-explicit-raw-pointer-recovery-noref.md][recovery]
- [l1/work/plans/features/closed/2026-04-18-l1-function-pointer-types-noref.md][fp-types]

## Current Docs

- [l1/docs/reference/c-backend-design.md][backend]
- [l1/docs/reference/design-decisions.md][design-decisions]: §8 (function pointer types)

[backend]: ../reference/c-backend-design.md#callable-and-optional-type-names
[design-decisions]: ../reference/design-decisions.md
[fp-types]: ../../work/plans/features/closed/2026-04-18-l1-function-pointer-types-noref.md
[recovery]: ../../../work/plans/features/closed/2026-12-19-shared-explicit-raw-pointer-recovery-noref.md
[wrapper-identities]: ../../../work/plans/bug-fixes/closed/2026-12-31-shared-wrapper-declarations-and-callable-identities-noref.md
