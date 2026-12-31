# ADR-0031: Expression Evaluation Order

- Decision date: 2026-12-15
- Last edited: 2026-12-31
- Status: Accepted

## Context

L0 and L1 lower expressions to C. C leaves argument order unspecified. A compiler can also emit statements for a later
argument, such as a presence test for `?`, while an earlier call remains inside a C expression. Either choice can change
the value of a counter or skip an effect entirely. L1 already specifies written order for named calls.

## Decision

In L0 and L1, evaluate eager binary operands and the arguments of calls, struct constructors, enum variants and `new`
once in written order, from left to right. Complete each conversion and check at that point. Capture values before later
mutations. In L1, evaluate an indirect callee first, evaluate array elements and variadic arguments in source order, and
map named results to declaration slots as specified by L1 ADR-0024.

For an assignment, including a `for` update, select the destination once from left to right before the RHS. Capture each
component that identifies the slot, checking intermediate accesses as they occur. Finish destination checks before the
RHS even when the RHS could propagate absence. A whole binding can be selected without reading its value. After possible
invalidation, revalidate the selected storage before using it again. Secure the converted incoming value before
releasing the slot's current ARC occupant.

Preserve lazy `&&` and `||`. When `?` propagates absence, skip subsequent evaluations and the enclosing operation. Clean
up owners acquired so far and active `with` resources. Pending field ownership transfers to the aggregate only on
success. Propagation from either assignment operand preserves completed effects and skips the outer replacement,
including its final access check.

## Rationale

If `tick(n)` increments a counter and returns the new value, starting from zero makes `digits(tick(n), tick(n))` pass
`1` then `2`. Replacing the second call with a successful optional and `?` preserves that order. Written order also
makes the first failing check independent of the host compiler.

In `holder.child.value = redirect(holder, other)`, the destination is the original child's `value` field. Changing the
pointer in `holder` during the call cannot redirect the store. A getter returning that child must select the same slot
once.

## Consequences

- Precedence and associativity determine grouping. Sequencing applies within each group.
- Backends may leave commuting expressions inline. Saved operands use the type after conversion, and borrowed ARC values
  must survive subsequent writes to the original owner.
- Existing code that depended on an incidental C order may observe different results. Calling conventions, arithmetic
  rules and the manual lifetime of pointer targets are unchanged.

## Related Plans

- [work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md][pointer-fixes]
- [work/plans/bug-fixes/closed/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md][assignment-order]
- [work/plans/bug-fixes/closed/2026-12-15-shared-expression-evaluation-order-noref.md][evaluation-order]

## Current Docs

- [l0/docs/reference/grammar.md][l0-grammar]
- [l1/docs/reference/grammar.md][l1-grammar]
- [l1/docs/decisions/0024-named-call-syntax-completeness-and-evaluation-order.md][named]
- [docs/decisions/0002-arc-ownership-model.md][arc]

[arc]: 0002-arc-ownership-model.md
[assignment-order]: ../../work/plans/bug-fixes/closed/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md
[evaluation-order]: ../../work/plans/bug-fixes/closed/2026-12-15-shared-expression-evaluation-order-noref.md
[l0-grammar]: ../../l0/docs/reference/grammar.md
[l1-grammar]: ../../l1/docs/reference/grammar.md
[named]: ../../l1/docs/decisions/0024-named-call-syntax-completeness-and-evaluation-order.md
[pointer-fixes]: ../../work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md
