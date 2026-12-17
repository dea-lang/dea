# ADR-0031: Inline Layout Cycle Diagnostics

- Decision date: 2026-12-17
- Last edited: 2026-12-17
- Status: Accepted

## Context

A type that embeds a cyclic type cannot have a finite layout. Reporting the first blocked type can blame a declaration
outside the cycle and hide other cycles.

## Decision

Both L0 stages use an iterative implementation of Kosaraju's algorithm to find strongly connected components in the
resolved by-value graph. Struct fields, enum payloads and inline nullable values require their embedded layouts.
Pointers end the dependency.

Report one `SIG-0040` per component with multiple members or a self-edge, ordered by module name and then source
declaration order. Anchor the diagnostic at the first member and show a real closed dependency path through it.

## Rationale

Component membership separates causes from dependents. The first pass records depth-first finish order on the reversed
graph. The second follows by-value dependencies in decreasing finish order, so each component's external dependencies
are already classified when the compiler checks its layout. Iterative traversal keeps long dependency chains off the
host call stack.

A separate breadth-first search along incoming edges finds a shortest cycle through the selected member. Visiting those
edges in declaration order makes the choice between equally short paths reproducible.

## Consequences

Mark cyclic and incomplete layouts and their inline dependents unavailable for checks requiring a complete layout.
Pointer-only references remain usable. Alias recursion is a separate resolution error and retains one `SIG-0020` per
participating alias.

## Related Plans

- [l0/work/plans/bug-fixes/closed/2026-12-16-semantic-error-recovery-and-literal-spans-noref.md](../../work/plans/bug-fixes/closed/2026-12-16-semantic-error-recovery-and-literal-spans-noref.md)

## Current Docs

- [l0/docs/specs/compiler/diagnostic-code-policy.md](../specs/compiler/diagnostic-code-policy.md#semantic-recovery)
- [l0/docs/reference/architecture.md](../reference/architecture.md#2-pass-responsibilities)
