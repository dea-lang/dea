# ADR-0007: Function Pointer Types

- Decision date: 2026-04-18
- Last edited: 2026-12-31
- Status: Accepted

## Context

L1 programs need to store, pass, and call functions as first-class values, for callbacks, dispatch tables, and
higher-order patterns. The question was how to spell function pointer types and what their semantics should be.

## Decision

Function pointer types are spelled `func(T1, T2) -> U` and `unsafe func(T1, T2) -> U`:

- Bare references to top-level functions have the function pointer type matching their signature; they can be stored,
  passed, returned, and called indirectly.
- Generated C represents each distinct signature with a `dea_func_*` typedef over a plain C function pointer.
- Two function pointer types are compatible only when parameter arity, parameter types, result type, and the `unsafe`
  marker all match exactly.
- Nullable function pointers use the `T?` model: `(func(...) -> U)?`. The parentheses are needed because
  `func(...) -> U?` means a non-null function returning nullable `U`.
- Lambdas, closures, method pointers, and C variadic function pointers are explicitly out of scope for the current
  bootstrap.

The `unsafe` marker is part of the resolved function type. Calling such a value requires an unsafe context under
[ADR-0010](0010-unsafe-marker-and-raw-pointer-indexing.md), including after optional extraction.

## Rationale

- Spelling the type as `func(...)` rather than a C-style pointer syntax keeps the L1 type system consistent: function
  types are just types, not a special pointer category.
- The strict compatibility rule (arity + types + unsafe marker) prevents silent ABI mismatches when calling through
  function pointer values.
- Nullable function pointers via the standard `(T)?` pattern reuse the existing nullable machinery rather than inventing
  a new null-function-pointer primitive.

## Consequences

- Each distinct function pointer signature generates one `dea_func_*` typedef; programs that use many distinct
  signatures produce more typedefs but no runtime overhead.
- Copying or passing a compatible unsafe function value preserves its call-site requirement.

## Related Plans

- [work/plans/features/closed/2026-12-19-shared-explicit-raw-pointer-recovery-noref.md][recovery]
- [l1/work/plans/features/closed/2026-04-18-l1-function-pointer-types-noref.md][fp-types]

## Current Docs

- [l1/docs/reference/design-decisions.md][design-decisions]: §8 (function pointer types)

[design-decisions]: ../reference/design-decisions.md
[fp-types]: ../../work/plans/features/closed/2026-04-18-l1-function-pointer-types-noref.md
[recovery]: ../../../work/plans/features/closed/2026-12-19-shared-explicit-raw-pointer-recovery-noref.md
