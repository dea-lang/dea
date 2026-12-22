# Feature Plan

## Port lifted nullable numeric widening to L2

- Date: 2026-12-22
- Status: Draft
- Title: Port lifted nullable numeric widening to the canonical L2 compiler
- Kind: Feature
- Priority: Low
- Subsystem: Assignment compatibility, expected-type lowering and native validation
- Modules:
  - `l2/compiler/src/expr_types/convert.l1`, `l2/compiler/src/backend/coerce.l1`
  - `l2/docs/reference/grammar.md`
- Test modules:
  - `l2/compiler/tests/expr_types_test.l1`, `l2/compiler/tests/l2c_build_run_multi_cu_test.py`
  - `l2/tests/fixtures/nullable_numeric_widening/` (planned)
- Related:
  - [work/plans/features/closed/2026-11-25-shared-nullable-numeric-widening-noref.md][l0-l1-plan]
  - [l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md][catch-up]
  - [docs/specs/language/nullable-numeric-widening.md][spec]
  - [docs/decisions/0029-lifted-nullable-numeric-widening.md][widening-adr]
  - [l2/docs/decisions/0001-independent-canonical-compiler.md][independent-compiler]
- Repro: Build L2 with an explicit L1 development bootstrap; construction currently reports `TYP-0311` at
  `sec = now.sec`.

## Summary and activation gate

L0 Stage 1, L0 Stage 2 and L1 implement the accepted Dea-wide rule. L2 remains unimplemented. This plan is deferred
until the project maintainer selects a stable L1 baseline and explicitly starts the L2 development phase. Complete the
[l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md][catch-up] before the widening port, so the selected
predecessor interfaces and L2-owned sources form a coherent baseline. Low priority reflects that activation gate.

The L2 bootstrap currently fails before conformance tests can run. The catch-up plan owns the clock-width repair. Once
L2 builds with the selected baseline, port and validate the numeric rule with L2-owned target programs and runtime
inputs.

## ADR Impact

- Decision: Lift L2's existing implicit numeric widenings through nullable layers before adding destination layers.
  - Scope: Dea-wide
  - Disposition: Covered by ADR
  - ADR: `docs/decisions/0029-lifted-nullable-numeric-widening.md`
  - Rationale: ADR-0029 already defines the value semantics for every Dea level; L2 needs an implementation and
    conformance evidence, not a new language decision.

## Bootstrap prerequisite

With `L2_BOOTSTRAP_MODE=development` and `L2_BOOTSTRAP_L1C` set to the built L1 launcher, compiler construction stopped
with `TYP-0311` at `sec = now.sec`. L1's `std.time.WallTime.sec` is `long`; three L2 helpers infer `int` from
`let sec = 0` while constructing workspace or transaction names:

- `cfs_workspace_create` in `l2/compiler/src/compiler_filesystem.l1`
- `cd_create_transaction` in `l2/compiler/src/compile_driver/transaction.l1`
- `ld_create_transaction` in `l2/compiler/src/link_driver/transaction.l1`

Before this port, the catch-up must confirm the clock type against the selected stable L1 toolchain, carry seconds at
full width where needed, test a workspace collision at 2147483648 seconds and rebuild L2. This plan depends on that
result and preserves the explicit L1 construction dependency and L2-owned target inputs.

## Implementation

1. Compare L2 conversion classification and lowering with the completed L1 implementation. Reuse L2's own type-based
   numeric widening pairs. Do not lift contextual literal coercions or other assignment conversions.
2. Preserve each source nullable layer and its presence state. Widen only a present numeric payload, then inject any
   extra destination layers as present. Evaluate the source once and use the destination's native representation.
3. Apply the rule in implicit assignment contexts and corresponding accepted `as` casts. Preserve rejection of
   narrowing, lost nullable layers and pointer or aggregate conversions. Update the L2 reference with delivered
   behavior.

## Diagnostics

The live [docs/specs/compiler/diagnostic-code-catalog.md][diagnostics] assigns `TYP-0310`, `TYP-0311`, `TYP-0312`,
`TYP-0315` and `TYP-0230` to the affected mismatch and cast contexts. The port should retain those meanings and L1/L2
numeric identities. No new diagnostic category or code reservation is planned. Recheck the catalog at implementation
time before assigning any code if a new condition proves necessary.

## Verification criteria

- Use L2-owned `.l2` fixtures to enumerate every existing type-based numeric widening pair, including applicable integer
  and floating pairs. Cover absence, zero, signed minima, unsigned maxima, nested presence states and destination
  injection. Count evaluations of effectful absent and present sources.
- Compile and execute accepted initializers, assignments, arguments, returns and casts. Reject narrowing, layer removal
  and nonnumeric controls during checking, before C generation, with the expected diagnostic codes.
- Run the focused `expr_types_test` and native build/run suite with an explicit L1 bootstrap. Then run L2 `make test-ci`
  on Linux x86_64, Windows UCRT64, macOS Intel x86_64 and macOS ARM64. Record the selected L1 toolchain and native C
  compiler for each environment. Use the catch-up plan's isolation gate for the completed L2 baseline.
- Update the L2 reference, roadmap and ADR related-plan link when implementation completes.

## Non-goals

L0 or L1 changes, new numeric widening pairs, operator promotion, nullable equality, unrelated explicit casts,
self-hosting, release productization and publication are outside this port.

[catch-up]: 2026-10-27-stable-l1-catch-up-noref.md
[diagnostics]: ../../../../docs/specs/compiler/diagnostic-code-catalog.md
[independent-compiler]: ../../../docs/decisions/0001-independent-canonical-compiler.md
[l0-l1-plan]: ../../../../work/plans/features/closed/2026-11-25-shared-nullable-numeric-widening-noref.md
[spec]: ../../../../docs/specs/language/nullable-numeric-widening.md
[widening-adr]: ../../../../docs/decisions/0029-lifted-nullable-numeric-widening.md
