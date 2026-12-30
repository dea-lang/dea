# ADR-0024: L1 Named-Call Syntax, Completeness, and Evaluation Order

- Decision date: 2026-04-22
- Last edited: 2026-12-30
- Status: Accepted

## Context

Positional calls couple source order to declaration order. L1 needed labels for function and constructor arguments
without simultaneously introducing default arguments, partial naming, or unspecified side-effect order.

Named arguments create two independent orders: the order in which expressions appear and must be evaluated, and the
declaration order in which values must reach the callee or constructed object. A durable rule is required so backend
reordering cannot silently change program behavior.

## Decision

Top-level function calls, struct constructors, and enum-variant constructors accept named arguments with the syntax
`label: expression`.

Each argument list is entirely positional or entirely named. A named list must supply every required parameter, field,
or payload label exactly once. Unknown labels, duplicate labels, and omissions are static errors. Named arguments may
appear in any written order and resolve to the corresponding declaration-order slots.

Resolve labels to a bijection between written positions and declaration slots in the active expression context. Check
each argument against its slot type in written order. Collect uses, replay cleanup diagnostics and evaluate arguments in
that order. A failed propagation skips later arguments and releases earlier owners. Lowering stabilizes the values
before selecting them by destination slot. Static initialization and interface projection can use the same mapping in
declaration order.

Compiler intrinsics do not accept labels. Function-pointer calls do not accept labels because function-pointer types do
not retain source parameter names. Named variadic calls are outside the named-call surface.

## Rationale

An all-positional or all-named rule makes call interpretation deterministic without adding defaults or partial naming.
Exact completeness catches misspellings and omissions at the call site. Preserving written evaluation order keeps
visible side effects independent of parameter order and backend implementation details.

The rejected alternatives were allowing a positional prefix followed by named arguments, evaluating named expressions in
declaration order, and treating omitted labels as an implicit default-argument mechanism.

## Consequences

- The AST preserves labels and written argument order until semantic resolution and lowering are complete.
- Type checking maps labels to declaration slots and diagnoses unknown, duplicate, and missing labels.
- Static initialization and interface projection use the same mapping to declaration slots as dynamic constructors.
- Backends may need temporaries when written order differs from declaration order.
- Positional calls retain their existing behavior.
- Adding labels to function-pointer calls would require a separate type-identity and metadata decision.

## Related Plans

- [work/plans/bug-fixes/closed/2026-12-30-shared-array-trials-row-slices-loop-exits-and-query-order-noref.md][array-trials]
- [l1/work/plans/features/closed/2026-04-22-named-arguments-noref.md][named-arguments]
- [work/plans/tools/closed/2026-07-27-shared-historical-adr-backlog-publication-noref.md][publication-plan]
- [work/plans/bug-fixes/closed/2026-12-15-shared-expression-evaluation-order-noref.md][evaluation-order]
- [l1/work/plans/features/closed/2026-12-27-checked-integer-conversions-and-intrinsics-noref.md][conversions]

## Current Docs

- [l1/docs/reference/design-decisions.md][design-decisions]: named-call completeness, exclusions, and evaluation order
- [l1/docs/reference/grammar.md][grammar]: named argument syntax and accepted call surfaces

[array-trials]: ../../../work/plans/bug-fixes/closed/2026-12-30-shared-array-trials-row-slices-loop-exits-and-query-order-noref.md
[conversions]: ../../work/plans/features/closed/2026-12-27-checked-integer-conversions-and-intrinsics-noref.md
[design-decisions]: ../reference/design-decisions.md
[evaluation-order]: ../../../work/plans/bug-fixes/closed/2026-12-15-shared-expression-evaluation-order-noref.md
[grammar]: ../reference/grammar.md
[named-arguments]: ../../work/plans/features/closed/2026-04-22-named-arguments-noref.md
[publication-plan]: ../../../work/plans/tools/closed/2026-07-27-shared-historical-adr-backlog-publication-noref.md
