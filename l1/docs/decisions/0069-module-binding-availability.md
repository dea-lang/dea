# ADR-0069: Module Binding Availability During Startup

- Decision date: 2026-12-22
- Last edited: 2026-12-22
- Status: Accepted

## Context

A deferred binding has storage before it has a value. An initializer can call a function that reads another binding
before its initializer runs. In particular, converting a supposedly non-null pointer to an optional could silently
produce absence. Checking for omitted initializers cannot detect this defect.

## Decision

Check availability statically. Direct storage initializers and completed dependencies are available at the start of each
module. A deferred binding becomes available after its own initializer stores its result in source order. Follow
reachable calls and possible callbacks separately for each initializer. Reject a premature read or an unresolved
indirect call with `TYP-0055` before lowering.

## Rationale

The source order already defines the instant a binding becomes readable. The compiler can use this order without
changing observable effects. A guard in a shared helper would charge ordinary reads even after startup. Reordering
initializers would change programs with side effects.

## Consequences

The backend consumes the typed declaration's classification. There are no runtime readiness flags, new parameters,
special startup copies of helpers or changes to the lifecycle ABI. An ordinary store leaves the binding pending. A read
through a helper can be illegal in one initializer and legal in a later one. Conservative callback analysis can reject a
program that would execute safely. [ADR-0070][callbacks] defines the separate-compilation boundary.

## Related Plans

- [l1/work/plans/bug-fixes/closed/2026-12-17-premature-module-binding-reads-noref.md][plan]

## Current Docs

- [l1/docs/reference/design-decisions.md][language]
- [l1/docs/reference/c-backend-design.md][backend]

[backend]: ../reference/c-backend-design.md
[callbacks]: 0070-startup-reentry.md
[language]: ../reference/design-decisions.md
[plan]: ../../work/plans/bug-fixes/closed/2026-12-17-premature-module-binding-reads-noref.md
