# Dea/L2 Roadmap

Version: 2026-12-31

L2 establishes an independent canonical compiler implemented in L1, with owned `.l2` stdlib/runtime inputs and `.l2m`
interfaces. The initial milestone passed native compiler CI on all four platforms and two-phase Linux isolation with
sibling trees inaccessible and an explicitly installed L1 bootstrap toolchain.

## Completed shared milestone

- [work/plans/refactors/closed/2026-10-10-shared-l1-l2-canonical-compiler-split-noref.md](../../work/plans/refactors/closed/2026-10-10-shared-l1-l2-canonical-compiler-split-noref.md):
  completed the canonical split, independent ownership, coordinated development reuse, and optional isolation.

## Deferred development phase

Defer L2 implementation and validation until the project maintainer declares L1 stable, selects a named release or dated
baseline and explicitly starts L2 development. L0 and L1 changes may break compatibility with the current L2 sources.
Record known incompatibilities in [l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md][catch-up]. L0 and L1
plans can close independently of L2 builds and tests.

At activation, first restore the L2 compiler's `.l1` sources and implementation tests against the selected L1 toolchain.
Recheck clock widths, string vector APIs and any new pointer recovery and unsafe-context requirements. Then reconcile
the delivered L1 compiler, library, runtime, support and regression changes while preserving L2-owned target inputs.

After catch-up, adopt explicit pointer recovery and unsafe contexts in `.l2` programs under the standalone plan below.
The L2 port of [work/plans/bug-fixes/closed/2026-11-27-shared-wildcard-fallbacks-noref.md][shared-fallbacks] also
follows catch-up. Verify enum `match` and scalar `case` with L2-owned `.l2` fixtures and the canonical L2 compiler.

## Active standalone plans

These plans remain Draft and are scheduled after that activation gate. Readiness uses `ready`, `almost-ready`,
`not-ready`, and `speculative` as defined in the L1 [roadmap][l1-roadmap]; it is independent of lifecycle status.

| Readiness   | Plan                                                                                 | Activation or design gate                                                                         |
| ----------- | ------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------- |
| not-ready   | [2026-10-27-stable-l1-catch-up-noref][catch-up]                                      | Stable L1 baseline and explicit start of sustained L2 development.                                |
| not-ready   | [2026-12-31-definite-assignment-local-pointers-noref][definite-assignment]           | On hold until stable L1 catch-up is complete. Declaration syntax remains provisional.             |
| not-ready   | [l2/work/plans/features/2026-12-27-explicit-raw-pointer-recovery-noref.md][recovery] | Complete catch-up before changing the rules for `.l2` programs and migrating the L2 library.      |
| not-ready   | [2026-12-22-nullable-numeric-widening-noref][widening]                               | Complete stable L1 catch-up and repair the L2 clock-width bootstrap mismatch before the port.     |
| not-ready   | [2026-12-17-compiler-stdlib-io-migration-noref][migration]                           | After activation and catch-up, verify public L1 I/O against each compiler helper's contract.      |
| not-ready   | [2026-06-21-cheap-string-slices-noref][string-slices]                                | Complete catch-up, recheck the target-runtime inventory, and activate the optional optimization.  |
| speculative | [2026-08-30-iff-scope-and-format-selection-noref][iff-scope]                         | Complete catch-up and identify an exact format, concrete L2 consumer, and justified module scope. |

## Deferred initiatives and reassigned plans

- [l2/work/initiatives/0001-blocking-networking.md](../work/initiatives/0001-blocking-networking.md) owns blocking TCP,
  UDP, and DNS after concrete endpoints and streams.
- [l2/work/initiatives/0002-data-format-modules.md](../work/initiatives/0002-data-format-modules.md) owns JSON after
  byte buffers, streams, and data-model decisions.
- [l2/work/initiatives/0003-safe-concurrency.md](../work/initiatives/0003-safe-concurrency.md) owns concurrency
  memory-model and runtime-readiness design.
- [l2/work/plans/features/2026-08-30-streams-and-buffering-noref.md](../work/plans/features/2026-08-30-streams-and-buffering-noref.md)
  is a standalone plan for generic adapters and later integration with the adopted L1 typed formatter.
- [l2/work/plans/features/2026-08-30-file-watch-api-design-noref.md](../work/plans/features/2026-08-30-file-watch-api-design-noref.md)
  is a standalone portable-event investigation.

These active lifecycle documents are deferred work, not permission to start sustained L2 development. Completed L1
history stays in L1. The catch-up plan adopts delivered predecessor behavior; unimplemented drafts are adopted only by
explicit reassignment.

## Future placement

Owned slices and escaping buffer views, closures, generics, broader first-class C interoperability, and concurrent
in-memory process capture belong to future L2 design. Owned-slice syntax, mutation policy, and runtime ownership are
unresolved. Typed string formatting remains required L1 work; direct formatting through generic writers belongs here.
Self-hosting and release productization remain separate future work.

[catch-up]: ../work/plans/features/2026-10-27-stable-l1-catch-up-noref.md
[definite-assignment]: ../work/plans/features/2026-12-31-definite-assignment-local-pointers-noref.md
[iff-scope]: ../work/plans/features/2026-08-30-iff-scope-and-format-selection-noref.md
[l1-roadmap]: ../../l1/docs/roadmap.md#open-plan-readiness
[migration]: ../work/plans/refactors/2026-12-17-compiler-stdlib-io-migration-noref.md
[recovery]: ../work/plans/features/2026-12-27-explicit-raw-pointer-recovery-noref.md
[shared-fallbacks]: ../../work/plans/bug-fixes/closed/2026-11-27-shared-wildcard-fallbacks-noref.md
[string-slices]: ../work/plans/features/2026-06-21-cheap-string-slices-noref.md
[widening]: ../work/plans/features/2026-12-22-nullable-numeric-widening-noref.md
