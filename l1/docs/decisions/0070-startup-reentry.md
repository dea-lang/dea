# ADR-0070: Startup Reentry Across Module and Foreign Boundaries

- Decision date: 2026-12-22
- Last edited: 2026-12-22
- Status: Accepted

## Context

An initialized dependency cannot import a dependent that is still starting. It can invoke a callback passed by that
dependent or retained in shared storage. An interface exposes signatures without bodies. Inspecting only visible
provider implementations would make acceptance depend on how a build locates dependencies.

## Decision

Treat imported functions identically with source or interface resolution. Treat calls into dependencies and foreign code
as possible calls to every function value formed in the current module during this or an earlier initializer. Include
addresses discovered while following these callbacks. Apply the same conservative bound to indirect calls and reject
unresolved targets.

Foreign code must respect lifecycle order. It may reenter an initializing module through callback values obtained from
Dea. It must not independently access pending storage, manufacture entry points by linker name or invoke lifecycle
functions. This obligation also applies to foreign code reached indirectly through prebuilt providers.

## Rationale

Under the acyclic import rule and the foreign contract, every path back to a starting module passes through a function
value formed by that module. Retaining those candidates across initializers covers callbacks stored in dependencies,
including through aliases. The compiler can check each candidate with the current set of available bindings. This
requires no trusted body summaries, extra interface fields or changes to provider fingerprints.

## Consequences

Opaque code can retain and invoke callbacks even when its immediate signature mentions none. The conservative set can
include functions never actually passed to it. An unrelated opaque result that could carry a callback may also prevent
proof of a later indirect call. Arbitrary native code is outside compiler verification. The existing real constant
getters, string concatenation and lifecycle observer satisfy the foreign contract.

## Related Plans

- [l1/work/plans/bug-fixes/closed/2026-12-17-premature-module-binding-reads-noref.md][plan]

## Current Docs

- [l1/docs/reference/separate-compilation.md][compilation]
- [l1/docs/reference/design-decisions.md][language]

[compilation]: ../reference/separate-compilation.md
[language]: ../reference/design-decisions.md
[plan]: ../../work/plans/bug-fixes/closed/2026-12-17-premature-module-binding-reads-noref.md
