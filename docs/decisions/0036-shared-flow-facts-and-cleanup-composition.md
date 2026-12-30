# ADR-0036: Shared Flow Facts and Cleanup Composition

- Decision date: 2026-12-30
- Last edited: 2026-12-30
- Status: Accepted

## Context

A statement can end its own sequence and still reach another destination. For example, a cleanup can continue a loop
whose update continues an enclosing loop. Treating a warning about the next statement as evidence that no transfer is
possible suppressed the outer update. Other passes independently inferred evaluation from the shape of an expression and
reachable cleanup from the presence of type information. These inferences disagreed on dropped bindings, partial headers
and replacing returns.

## Decision

Keep structured traversal in each compiler. Share the following decisions among its passes.

- Resolve the binding and the operand's use in the same context. A type query requires a valid type. A whole-slot store
  requires writable storage. A value read also requires liveness. When an operand's type determines its use, infer it
  once and defer the value checks until the type is known.
- Isolate tentative expression checks. Share immutable natural types and compatibility answers within one analysis. Key
  each by expression, resolution context (including the completed cleanup prefix) and operation. Include the target type
  for compatibility. Cache failure separately from a missing result. A nested trial may consume an established answer
  without descending again.
- Check the selected interpretation in the enclosing context once. Only that check publishes resolutions, types,
  argument mappings, diagnostics and deferred uses. Replay those uses against the incoming state on each path. A type or
  compatibility answer says nothing about the liveness of a value.
- Compute each Boolean proof once per analysis, expression, resolution context and proof kind. An unknown result permits
  both outcomes and is reusable. A missing result requires computation. Keep statement flow distinct from logical
  operand selection when their proof rules differ. Preserve evaluated effects and recheck path-specific liveness on
  replay.
- Start alternatives from the same input. Sequence only through fallthrough and merge states only at a common
  destination. Collect surviving continues for the body loop before checking the update in its enclosing context. Keep
  warnings local to the sequence. Speculative convergence cannot publish dead statements to later passes.
- Identify inline cleanup metadata by its owner and completed prefix. A failed operand and a completed header return can
  transfer to the same destination with different registrations. Track which prefixes can run independently of the name
  and type tables.
- Run a cleanup sequence with the pending exit held separately. Fallthrough resumes that exit with the updated state.
  Any replacement starts at its own lexical site. A lowering traversal that has no surviving path closes its scopes and
  stops before further releases or transfers.
- Lower branch groups using their settled successor and each arm's entry reachability. Represent a proved terminal path
  in the generated C. Evaluate the controlling expression once and emit a sole feasible branch directly. Use a marker
  for a syntactic continuation only when the source proof rules it out.

The checker owns binding liveness. L1 startup analysis owns initializer dependencies and slice analysis owns backing
lifetimes. Lowering owns labels, temporaries and ARC values. Each pass applies its own state changes to the same
feasible paths. Implementations can share a predicate directly or record a decision when later consumers lack the
original resolution or flow context.

## Rationale

The source-level rules in
[docs/decisions/0012-shared-for-header-control-flow-liveness-and-cleanup-semantics.md](0012-shared-for-header-control-flow-liveness-and-cleanup-semantics.md)
and [docs/decisions/0035-writable-storage.md](0035-writable-storage.md) compose at evaluation, registration and exit
boundaries. Keeping these boundaries explicit lets each pass use its existing representation. For example, a replacing
cleanup releases an abandoned result exactly once even when both exits are returns.

## Consequences

A new intrinsic, statement or transfer must specify how it affects these decisions. Tests check diagnostics and
execution together. Generated C checks count operand evaluations and terminal transfers because unreachable copies can
leave runtime results and ownership traces unchanged.

## Related Plans

- [work/plans/bug-fixes/closed/2026-12-30-shared-array-trials-row-slices-loop-exits-and-query-order-noref.md][array-trials]
- [work/plans/bug-fixes/closed/2026-12-30-shared-cleanup-backedges-type-queries-and-emission-noref.md][cleanup]
- [work/plans/bug-fixes/closed/2026-12-30-shared-cleanup-branch-emission-boolean-proofs-and-speculative-typing-noref.md][branches]

## Current Docs

- [l0/docs/reference/c-backend-design.md](../../l0/docs/reference/c-backend-design.md)
- [l0/docs/reference/ownership.md](../../l0/docs/reference/ownership.md)
- [l1/docs/reference/c-backend-design.md](../../l1/docs/reference/c-backend-design.md)
- [l1/docs/reference/ownership.md](../../l1/docs/reference/ownership.md)
- [CONTRIBUTING.md](../../CONTRIBUTING.md#native-fixture-validation-for-l0-and-l1)

[array-trials]: ../../work/plans/bug-fixes/closed/2026-12-30-shared-array-trials-row-slices-loop-exits-and-query-order-noref.md
[branches]: ../../work/plans/bug-fixes/closed/2026-12-30-shared-cleanup-branch-emission-boolean-proofs-and-speculative-typing-noref.md
[cleanup]: ../../work/plans/bug-fixes/closed/2026-12-30-shared-cleanup-backedges-type-queries-and-emission-noref.md
