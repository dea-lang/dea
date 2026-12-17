# ADR-0029: Duplicate Binding Recovery

- Decision date: 2026-12-17
- Last edited: 2026-12-17
- Status: Accepted

## Context

Name resolution reports duplicate module declarations before their types are known. Replacing only the type can make a
correct initializer appear to belong to a different declaration.

## Decision

Keep the original symbol kind and report every later definition. For module-level `let` declarations, select the first
candidate with a resolved or inferred type. Bind that declaration, its location and its type together on the existing
symbol. Check its own initializer exactly once. If no candidate resolves, the name has no usable value type.

## Rationale

An initializer mismatch is independent evidence about the selected binding. Selecting another declaration after the
mismatch would hide that evidence. Keeping the same symbol also gives open imports and qualified references a common
view of the binding.

## Consequences

Recovery can select a later `let` after an unresolved annotation. Earlier errors still block generation. A different
declaration kind cannot replace the original symbol. Local shadowing rules are unchanged.

## Related Plans

- [l0/work/plans/bug-fixes/closed/2026-12-16-semantic-error-recovery-and-literal-spans-noref.md](../../work/plans/bug-fixes/closed/2026-12-16-semantic-error-recovery-and-literal-spans-noref.md)

## Current Docs

- [l0/docs/specs/compiler/diagnostic-code-policy.md](../specs/compiler/diagnostic-code-policy.md#semantic-recovery)
- [l0/docs/reference/architecture.md](../reference/architecture.md#2-pass-responsibilities)
