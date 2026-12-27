# Feature Plan

## Adopt explicit raw-pointer recovery and unsafe contexts in L2

- Date: 2026-12-27
- Status: Draft
- Title: Require explicit typed-pointer recovery and enforce unsafe contexts in L2 programs
- Kind: Feature
- Priority: Low
- Subsystem: Parser, pointer conversions, unsafe calls, control flow and standard library
- Modules:
  - `l2/compiler/src/ast.l1`, `l2/compiler/src/parser/stmt.l1`, `l2/compiler/src/locals.l1`
  - `l2/compiler/src/expr_types/convert.l1`, `l2/compiler/src/expr_types/expr.l1`, `l2/compiler/src/expr_types/stmt.l1`
  - `l2/compiler/src/backend/stmt.l1`, `l2/compiler/shared/l2/stdlib/`, `l2/examples/`
  - `l2/docs/reference/grammar.md`, `l2/docs/reference/ownership.md`, `l2/docs/reference/design-decisions.md`
- Test modules:
  - `l2/compiler/tests/parser_test.l1`, `l2/compiler/tests/expr_types_test.l1`, `l2/compiler/tests/backend_test.l1`
  - `l2/compiler/tests/interface_replay_test.l1`, `l2/compiler/tests/l2c_build_run_multi_cu_test.py`
  - `l2/compiler/tests/fixtures/typing/`, `l2/compiler/tests/fixtures/semantics/`
- Related:
  - [l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md][catch-up]
  - [work/plans/features/2026-12-19-shared-explicit-raw-pointer-recovery-noref.md][shared]
  - [docs/decisions/0033-mutable-pointer-invariance.md][pointers]
  - [l2/docs/roadmap.md][roadmap]
- Repro: In `l2/compiler/tests/fixtures/typing/typing_unsafe_func_ptr_ok.l2`, ordinary `invoke` calls an `unsafe func`
  parameter without an unsafe context.

## Summary and activation gate

Apply the delivered L1 rules to programs compiled by `l2c`. Readiness is `not-ready` and priority is Low because the
work follows L1 stabilization, selection of a named release or dated baseline, explicit activation of L2 development and
completion of [l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md][catch-up]. Catch-up owns the compatibility
of the compiler's `.l1` sources and implementation tests with the selected L1 toolchain.

Before implementation, compare the delivered contract and diagnostics with the L2 baseline. The current L2 checker
allows implicit pointer conversion in both directions through `void*`, restricts raw indexing to `unsafe func` bodies
and permits ordinary callers to invoke unsafe functions. Verify which rules still need adoption after catch-up.

## ADR Impact

- Decision: Extend the shared pointer invariance and explicit recovery rules to L2.
  - Scope: Shared
  - Disposition: Amend ADR
  - ADR: `docs/decisions/0033-mutable-pointer-invariance.md`
  - Rationale: The shared decision names L0 and L1. Include L2 when its compiler enforces the same conversion rules.
- Decision: Define lexical unsafe contexts and the operations that require them in L2.
  - Scope: L2
  - Disposition: New ADR
  - ADR: `l2/docs/decisions/`
  - Rationale: L2 owns the call-site, indexing and recovery obligations of its programs and exported interfaces.

## Implementation

1. Keep implicit `T*` to `void*` erasure. Require an explicit `as T*` for recovery even inside an unsafe context. Check
   aliases, nullable forms, initializers, assignments, arguments, returns and aggregate construction. Preserve optional
   presence and checked unwrap behavior. Enforce invariant typed pointees and reject nested conversions such as `T**` to
   `void**`.
2. Parse `unsafe { ... }` as a statement with ordinary block scope, control flow, lifetime analysis and cleanup. Carry
   it through AST display and lowering. Restore the enclosing context on block exit and preserve the function's declared
   type.
3. Require an unsafe block or an `unsafe func` body for recovery casts, raw-pointer indexing and calls through a
   resolved unsafe function type. Cover direct, imported and indirect calls, including signatures read from `.l2m`
   interfaces. Keep existing index, nullability and pointee size checks.
4. Migrate the L2-owned `.l2` standard library, examples and positive fixtures. Use narrow blocks where the code
   establishes the preconditions. Keep unsafe signatures where the caller must establish them. Document the caller's
   obligations for type, lifetime, alignment, extent and permitted access.

## Diagnostics

Recheck [docs/specs/compiler/diagnostic-code-catalog.md][catalog] and the selected L1 implementation at activation.
Reuse its final codes and meanings. The shared draft proposes `PAR-0603` for malformed blocks, `TYP-0781` for recovery
and `TYP-0782` for unsafe calls outside an unsafe context. These numbers remain provisional. Follow L1's updated
`TYP-0214` indexing rule and existing contextual mismatch codes for implicit recovery. Reserve no L2-specific block.

## Verification criteria

1. Use L2-owned `.l2` fixtures to pair each allowed operation with a rejected counterpart. Include a `void*` relay,
   nullable callbacks, nested blocks and an unsafe operation immediately after block exit. Check diagnostic codes,
   source locations and absence of generated output on failure.
2. Compare source imports and interface-only imports. Run accepted programs and verify ordinary wrapper signatures,
   early returns, loop exits and cleanup. Exercise default, basic and unchecked pointer modes with valid storage. Static
   restrictions must hold in every mode.
3. From `l2/` with the selected L1 bootstrap, run focused parser, typing, backend and interface tests, affected trace
   tests, `make check-examples` and `make test-ci`. Record native Linux x86_64, macOS Intel and ARM, and Windows UCRT64
   results and any unavailable coverage.
4. Update L2 references, the roadmap and the catch-up inventory. At closure amend the shared ADR, add and index the L2
   ADR and link both to the closed plan.

## Non-goals

Exclude bootstrap repairs, L0 or L1 compiler changes, new pointer representations, runtime validation changes and
unrelated language ports. An explicit cast leaves the storage obligations with the caller.

[catalog]: ../../../../docs/specs/compiler/diagnostic-code-catalog.md
[catch-up]: 2026-10-27-stable-l1-catch-up-noref.md
[pointers]: ../../../../docs/decisions/0033-mutable-pointer-invariance.md
[roadmap]: ../../../docs/roadmap.md
[shared]: ../../../../work/plans/features/2026-12-19-shared-explicit-raw-pointer-recovery-noref.md
