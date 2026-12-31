# Feature Plan

## Definite assignment for local data and function pointers

- Date: 2026-12-31
- Status: Draft
- Title: Require definite assignment before use of uninitialized local data and function pointers in L2
- Kind: Feature
- Priority: Low
- Subsystem: Local declarations, control flow, pointer liveness and C lowering
- Modules:
  - `l2/compiler/src/parser/stmt.l1`, `l2/compiler/src/ast.l1`, `l2/compiler/src/ast_printer.l1`
  - `l2/compiler/src/locals.l1`, `l2/compiler/src/expr_types/liveness.l1`, `l2/compiler/src/expr_types/stmt.l1`
  - `l2/compiler/src/expr_types/expr.l1`, `l2/compiler/src/expr_types/lookup.l1`, `l2/compiler/src/backend/lower.l1`
  - `l2/compiler/src/expr_types/convert.l1`, `l2/compiler/src/backend/types.l1`
  - `l2/docs/reference/grammar.md`, `l2/docs/reference/ownership.md`, `l2/docs/reference/c-backend-design.md`
- Test modules:
  - `l2/compiler/tests/parser_test.l1`, `l2/compiler/tests/locals_test.l1`, `l2/compiler/tests/expr_types_test.l1`
  - `l2/compiler/tests/backend_test.l1`, `l2/compiler/tests/l2c_build_run_multi_cu_test.py`
  - `l2/compiler/tests/fixtures/typing/`, `l2/compiler/tests/fixtures/semantics/`
- Related:
  - [l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md][catch-up]
  - [l2/work/plans/features/2026-12-27-explicit-raw-pointer-recovery-noref.md][recovery]
  - [l2/docs/reference/ownership.md][ownership]
  - [l2/docs/roadmap.md][roadmap]
- Repro: The local declaration parser currently requires `=` and an initializer after an explicit type (`PAR-0112`).

## Summary and activation gate

**On hold until completion of [l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md][catch-up].** Readiness is
`not-ready`. Defer implementation and L2 validation until the project maintainer declares L1 stable, selects a named
release or dated baseline, explicitly starts L2 development and the compiler catch-up is complete. This feature applies
to `.l2` programs and does not gate catch-up.

Allow a local data or function pointer to be declared without an initial value. Every reachable path to a use must
supply a value first. This lets a block initialize an outer pointer or branches select a callback without introducing
artificial nullability. Priority is Low because the existing initialized form remains available and the work follows
catch-up.

## ADR Impact

- Decision: Require definite assignment before any evaluated use of a local data or function pointer.
  - Scope: L2
  - Disposition: New ADR
  - ADR: `l2/docs/decisions/`
  - Rationale: L2 needs a durable rule for when a binding becomes readable across branches, loops, drops and cleanup.
- Decision: How should a declaration express that the pointer has no initial value?
  - Scope: L2
  - Disposition: Pending
  - ADR: None
  - Rationale: The spelling remains open. Resolve it against the post-catch-up grammar and record it with the language
    rule.

## Motivating examples and provisional syntax

**No declaration syntax has been selected.** Both examples use provisional spellings. The first assumes `raw` points to
a live, readable integer and uses the unsafe block proposed in
[l2/work/plans/features/2026-12-27-explicit-raw-pointer-recovery-noref.md][recovery].

```dea
let p: int*;
unsafe {
    p = raw as int*;
}
let value = *p;
```

The assignment initializes the outer binding. The dereference follows the ordinary pointer rules. Definite assignment
proves only that a value was supplied. It cannot prove the recovered storage's type, extent, alignment, lifetime or
ownership. The core feature can be tested using an ordinary block and an already typed pointer before L2 supports unsafe
blocks.

The second example selects between two functions with the same signature.

```dea
let callback: func(int) -> int;
if (increase) {
    callback = increment;
} else {
    callback = decrement;
}
let result = callback(42);
```

Calling `callback` reads the binding. Both branches initialize it. Removing the `else` branch would make the call
invalid if execution could reach it with `increase` false.

## Proposed rules

- Cover explicitly typed, mutable, block-local data pointers and function pointers, including aliases, nullable forms
  and `unsafe func` signatures. A declaration without an initializer supplies no value. Assigning `null` to a nullable
  pointer establishes assignment but leaves it absent. Calling a nullable callback still requires a successful unwrap.
- Preserve function signature compatibility, including parameter and result types, variadic status and the unsafe
  marker. Assigning an unsafe callback leaves its call-site requirements unchanged.
- Track the resolved binding from its declaration. Only a successful assignment to the whole binding initializes it.
  Check the right-hand side in the incoming state, so `p = p;` cannot initialize `p`. A write through `*p` or `p.field`
  requires a readable pointer. Assignment to a shadowing local or a qualified name leaves the outer state unchanged.
- Reject any reachable read before assignment, including copying, comparing, passing, returning or unwrapping the
  pointer, or using it as a callee. Dereferencing, indexing or dropping a data pointer also requires a live value.
  Function pointers remain ineligible for `drop`. Preserve existing unevaluated operand rules. Unsafe contexts never
  bypass definite assignment. Leaving scope without using the pointer requires no assignment or cleanup.
- At a join, mark the pointer readable only if it is live on every reachable incoming path. Diagnose a later use that
  lacks this guarantee. A subsequent unconditional assignment can still make the pointer readable. A returning branch
  contributes no state to the following statement. A missing branch contributes the incoming state. Account for zero
  loop iterations, backedges, `break`, `continue` and loop updates. Re-entering a declaration starts it uninitialized
  again.
- Check pending `with` cleanup on each exit, including propagation via `?` before a store completes. Distinguish
  never-assigned paths from paths invalidated by `drop`. Preserve the existing rules for reassignment after a drop.

## Implementation after catch-up

1. Recheck the parser, binding resolution and liveness analysis against the selected baseline. Settle the syntax before
   changing the grammar. Represent the missing initializer explicitly in the AST and its printed form. Resolve the
   annotated type without inferring a value or introducing a placeholder expression. Recognize both `TY_POINTER` and
   `TY_FUNC` after alias resolution, including their nullable forms.
2. Extend the existing drop analysis and loop fixed points. Keep enough information at joins to identify a missing
   assignment or a prior drop. Check local callee reads during ordinary checking and control-flow replay. Resolve
   shadowing before deciding whether a call names a local callback or a function declaration.
3. Emit a local pointer slot without reading, releasing or validating its previous contents on the first store. Generate
   no runtime initialization flag, synthetic allocation or implicit nullable conversion. Collect function pointer types
   from the annotation even when there is no initializer. Preserve the existing typed indirect call, pointer
   representation and module interface.
4. Document the selected syntax, control-flow rules and examples in the L2 references. Resolve the pending syntax
   decision before closure, then add and index the L2 ADR and update [l2/docs/roadmap.md][roadmap] to link to the closed
   plan.

## Diagnostics

Use nearby gaps in the existing declaration, assignment and liveness ranges in
[docs/specs/compiler/diagnostic-code-catalog.md][catalog]. Provisionally use `TYP-0157` for either pointer kind at a
possibly uninitialized use, including a callback in callee position or a data pointer in `drop`. Use `TYP-0318`
provisionally for an ineligible declared type. Preserve the existing dropped-variable, skipped-header and
assignment-mismatch diagnostics, including `TYP-0780` for unsafe/plain signature mismatches. Retain `PAR-0112` where `=`
is required. Revisit parser diagnostics when the spelling is selected. No new diagnostic family or 20-code block is
proposed. Recheck the live catalog and outstanding reservations at implementation time and replace any occupied numbers.

## Verification criteria

1. Add paired `.l2` fixtures for nested blocks, exhaustive `if`, `match` and `case` arms, early returns and missing
   assignments. Accept a read when every path reaching it assigns the pointer. Reject the same read with one reachable
   assignment removed. Accept an unconditional assignment after a partial join followed by a read. Check shadowing,
   self-assignment, writes through the pointer and unused locals.
2. Exercise zero-trip loops, assignment on every reachable break, a skipped store on `continue`, repeated declaration
   inside a loop, propagation before assignment, cleanup reads, drop before assignment and reassignment after drop.
   Distinguish an explicitly assigned null from a missing value. Once L2 has unsafe blocks, test the motivating example
   and a failing read inside the block.
3. Execute both branches of the callback example and check the selected result. Reject an unassigned callback at the
   call site, including after a zero-trip loop or assignment to a shadow. Cover aliases, passing and returning
   callbacks, explicit null, checked unwraps, mismatched signatures and invalid `drop`. After L2 adopts unsafe contexts,
   reject calls to uninitialized callbacks even inside one. For an assigned unsafe callback, accept the call inside an
   unsafe context and reject it outside.
4. Check diagnostic codes and use-site spans under `--check` and `--gen`. Rejected programs must emit no C. Run accepted
   programs with valid storage in default, `--check-basic` and `--unchecked` modes. Verify that static rejection is
   independent of runtime mode and generated code never reads an uninitialized slot.
5. After activation, from `l2/` with the selected `L2_BOOTSTRAP_L1C`, run
   `make test-compiler TESTS="parser_test locals_test expr_types_test backend_test"`, affected trace tests,
   `make check-examples` and `make test-ci`. Keep compiler implementation tests in `.l1` and target fixtures in `.l2`.

## Non-goals

Exclude L0 and L1 changes, implicit type inference without an initializer, module bindings, constants, declaration
headers, aggregate or partial initialization, general uninitialized storage, and changes to function signatures,
ownership, alias analysis or the unsafe-context rules.

[catalog]: ../../../../docs/specs/compiler/diagnostic-code-catalog.md
[catch-up]: 2026-10-27-stable-l1-catch-up-noref.md
[ownership]: ../../../docs/reference/ownership.md
[recovery]: 2026-12-27-explicit-raw-pointer-recovery-noref.md
[roadmap]: ../../../docs/roadmap.md
