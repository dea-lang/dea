# ADR-0073: C Declaration Requirements

- Decision date: 2026-12-30
- Last edited: 2027-01-01
- Status: Accepted

## Context

A callback can accept an array of descriptors whose data points to rows of its enclosing nominal type. The callback
needs the parameter's C name before the nominal is defined. Completing every descendant at that point creates a
declaration cycle even though the source stores a function pointer and has finite size.

Generated array values and borrowed raw rows also have different C representations. Inferring declaration requirements
from the presence of a nominal descendant made valid compositions depend on the number of enclosing wrappers.

## Decision

Every C type use requests either a name or a complete layout.

| Use                                                           | Requirement                                    |
| ------------------------------------------------------------- | ---------------------------------------------- |
| Pointer referent or callable parameter/result declaration     | Name                                           |
| Stored field, enum payload, array element or optional payload | Complete layout                                |
| Raw row typedef                                               | Complete layout of its ultimate stored element |
| Pointer-shaped optional                                       | Requirement of its existing representation     |

A name request stops at a wrapper with a stable struct tag. Forward declare that name without traversing its storage
dependencies. Callable typedefs and anonymous optional wrappers must be defined to supply a name. Keep the existing
choice of tagged and anonymous representations in every translation unit.

Use a distinct declaration key for each incompatible C type. A callable key starts with `fn_<arity>` and appends
`_<length>_<key>` for the result and each parameter in declaration order. Apply this rule recursively. Array and slice
components contribute their exact generated C identifiers to callable and optional wrapper keys.

Definition guards preserve each generated type's case-sensitive identity. Forward declarations and completed layouts use
the same guard. Immediate optional builtins retain the shared runtime's existing uppercase guards. LBI names, struct
tags and layouts retain their separate-compilation identities.

Track forward declarations, definitions being visited and completed definitions separately. Complete layouts when
storage requires them or during the final deterministic traversal. A definition being visited is not complete.

Use one semantic query to identify a nominal embedded by value. Fixed arrays and value optionals contain their elements.
Pointers, slices and callables stop that walk. Signature cycle detection and nominal ordering consume the same answer. C
name availability, slice escape checks and exported visibility retain their distinct rules.

## Rationale

The callback can be declared after the outer wrapper's name. Define the enclosing nominal next, then its raw row,
descriptor and outer array layouts. Each step requests only what C needs at that use.

This separates finite source storage from legal C declaration order. It also lets a change to row storage compose with
existing callable and wrapper representations.

Flattening a signature lost the distinction between `func(int, int) -> int` and `func(func(int) -> int) -> int`. Length
prefixes also distinguish a nested parameter from a nested result at the same arity. Arrays and slices of safe and
unsafe callbacks have distinct C struct types even when their elements share a function-pointer typedef.

## Consequences

- Legal recursive callbacks remain supported. Infinitely sized values fail with `SIG-0040` before C emission, including
  cycles through fixed arrays.
- Raw rows preserve their dimensions, stride and alignment. Value loads still use owning array wrappers.
- Regenerate C and rebuild affected providers and consumers together after the typedef change. There are no aliases for
  ambiguous old names. LBI link symbols, descriptor fields and calling conventions remain unchanged.
- Tests check required declaration precedence and unique definitions. The order of unrelated declarations is
  implementation-defined.
- A new wrapper must state whether its name can be forward declared and which stored types need complete layouts.

## Related Plans

- [work/plans/bug-fixes/closed/2026-12-31-shared-wrapper-declarations-and-callable-identities-noref.md][wrapper-identities]

- [work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md][pointer-fixes]

- [l1/work/plans/bug-fixes/closed/2026-12-30-row-access-sequencing-and-contextual-c-dependencies-noref.md][plan]

## Current Docs

- [l1/docs/reference/c-backend-design.md][backend]
- [l1/docs/specs/compiler/abi.md][abi]

[abi]: ../specs/compiler/abi.md
[backend]: ../reference/c-backend-design.md
[plan]: ../../work/plans/bug-fixes/closed/2026-12-30-row-access-sequencing-and-contextual-c-dependencies-noref.md
[pointer-fixes]: ../../../work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md
[wrapper-identities]: ../../../work/plans/bug-fixes/closed/2026-12-31-shared-wrapper-declarations-and-callable-identities-noref.md
