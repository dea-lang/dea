# Feature Plan

## Catch L2 up with the stable L1 baseline

- Date: 2026-11-27
- Last edited: 2026-12-31
- Status: Draft
- Title: Catch L2 up with stable L1 compiler and standard-library work before sustained L2 development
- Kind: Feature
- Priority: Low
- Subsystem: Compiler / stdlib / runtime / bootstrap / validation
- Modules:
  - `l2/compiler/src/`
  - `l2/compiler/shared/l2/stdlib/`
  - `l2/compiler/shared/runtime/`
  - `l2/compiler/support/`
  - `l2/scripts/`
  - `l2/Makefile`
  - `l2/docs/`
- Test modules:
  - `l2/compiler/tests/`
  - `l2/tests/`
- Related:
  - [l2/docs/decisions/0001-independent-canonical-compiler.md][independent-compiler]
  - [l2/docs/roadmap.md][roadmap]
  - [work/plans/features/closed/2026-12-19-shared-explicit-raw-pointer-recovery-noref.md][shared-recovery]
  - [l2/work/plans/features/2026-12-27-explicit-raw-pointer-recovery-noref.md][recovery]

## Summary and activation gate

Reconcile L2 with one stable L1 baseline before sustained L2 feature development begins. Preserve L2's independent
lineage, explicit bootstrap contract and Git history. Readiness is `not-ready` and priority is Low because work starts
only after the project maintainer declares L1 stable, selects a named release or dated baseline, and explicitly starts
L2 development.

Until activation, record known incompatibilities here. L0 and L1 plans can close without rebuilding L2. At activation,
recheck the inventory against the selected toolchain and include any additional changes needed to build and test L2.

## Phase 1. Restore compiler construction with stable L1

Select the installed stable L1 compiler explicitly with `L2_BOOTSTRAP_L1C`. From `l2/`, check the compiler sources with
`"$L2_BOOTSTRAP_L1C" --check --project-root compiler/src l2c`. Keep the existing opt-in development mode available.

The development L1 compiler reported nine errors on 2026-12-27, before the proposed pointer rules.

- **Clock width.** Three assignments of `std.time.WallTime.sec` (`long`) to inferred `int` locals fail with `TYP-0311`
  in `compiler_filesystem.l1`, `compile_driver/transaction.l1` and `link_driver/transaction.l1` under
  `l2/compiler/src/`. Preserve the full width through workspace and transaction identity construction. Test a workspace
  collision at 2147483648 seconds.
- **String vectors.** Four `TYP-0312` errors in `l2/compiler/src/expr_types/lookup.l1` concern `vec_size` on
  `StringVector*`. Use `sv_size` for names and labels. In `l2/compiler/src/link_driver/model.l1`, replace generic slot
  access and direct length mutation (`TYP-0312`, `TYP-0221`) with `sv_remove_last`. Check named argument ordering and
  verify the removed string is released exactly once.

The development L1 compiler enforces explicit pointer recovery and unsafe contexts. Migrate `.l1` compiler sources and
implementation tests at catch-up. Include calls to `vec_push_bytes` and raw `lm_*` key/value operations. Require
explicit recovery from `void*` and audit existing casts, including `ptr_vec_get` and `vec_get` results. Use narrow
`unsafe` blocks for recovery, raw-pointer indexing and unsafe calls where the implementation establishes the
preconditions. Preserve caller obligations on `unsafe func` signatures.

The shared pointer safety fixes also make `std.string::bytes_to_s`, `sys.rt::rt_string_from_byte_array` and
`sys.hash::rt_hash_data` unsafe in L1. Source inspection finds byte conversion calls in
`l2/compiler/src/compiler_filesystem.l1` and `l2/compiler/src/preparation.l1`, plus raw data hashing in
`l2/compiler/tests/linear_map_base_test.l1`. Audit their readable initialized extents and lifetimes, then migrate calls
and callback types at activation. Rebuild dependent objects and semantic interfaces because the Dea string-wrapper
symbol and function type change; the runtime C extern ABI is unchanged. The source inspection establishes migration
sites, not L2 build or test results. See
[work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md][pointer-fixes].

Finish this phase when `make build` succeeds and the `.l1` implementation tests pass with the selected bootstrap. Keep
the rules that `l2c` applies to `.l2` programs unchanged during this phase.

## Phase 2. Reconcile delivered L1 changes

1. Inventory the stable L1 delta against L2, including compiler fixes/features, profiles and dependency discovery,
   stdlib additions, runtime support, and affected tooling/docs. Record each item as adopted, already present, or
   deliberately deferred with a reason. Exclude unimplemented L1 drafts.
2. Port the selected behavior with `.l1` compiler implementation/tests, `.l2` target programs/stdlib, `.l2m` interfaces,
   L2 configuration and driver names, and physically L2-owned support. Preserve the explicit installed L1 construction
   dependency and existing opt-in development mode. Resolve target inputs entirely within L2.
3. Port meaningful regressions, adapt bootstrap/target-language fixtures, and refresh the L2 reference and roadmap.
   Account for native ABI/cache invalidation where the adopted baseline requires it. Complete this catch-up before the
   deferred string-slice and IFF plans are activated.

## Language work after catch-up

Record the following items as deferred in the inventory. Keep ported `.l2` library code compatible with the current
target language until the corresponding feature lands. None of these ports gates catch-up closure.

- [l2/work/plans/features/2026-12-27-explicit-raw-pointer-recovery-noref.md][recovery] owns explicit recovery and unsafe
  contexts in `.l2` programs, including the L2 standard library, examples and fixtures.
- [l2/work/plans/features/2026-12-22-nullable-numeric-widening-noref.md][widening] owns L2 adoption of ADR-0029.
- [work/plans/bug-fixes/closed/2026-11-27-shared-wildcard-fallbacks-noref.md][wildcards] records the accepted rule,
  diagnostic retirement and L2 verification matrix for the deferred wildcard fallback port.

## Diagnostic-code planning

Inspect the live [docs/specs/compiler/diagnostic-code-catalog.md][diagnostics] at activation. Preserve shared code
meanings and corresponding L1C/L2C numeric identities. Reuse diagnostics delivered by the selected stable baseline; no
new diagnostic block is reserved by this draft. Independently new conditions require explicit planning against the live
catalog before assigning codes.

## ADR Impact

- Decision: Adopt the stable predecessor baseline while preserving L2-owned target inputs and explicit L1 construction.
  - Scope: L2
  - Disposition: Covered by ADR
  - ADR: `l2/docs/decisions/0001-independent-canonical-compiler.md`
  - Rationale: The catch-up preserves the accepted level ownership and bootstrap boundary. Record any independently new
    L2 architectural choice before implementing it; at closure link this plan from the existing ADR.

## Verification criteria

1. Every selected baseline item is reconciled, with representative compiler and stdlib behavior tested through L2-owned
   fixtures. Implementation tests exercise the selected L1 bootstrap; target fixtures execute under `l2c`.
2. Focused normal/trace tests and L2 `make test-ci` pass from rebuilt affected artifacts. Record actual compiler paths
   and versions, and obtain native Linux x86_64, macOS Intel/ARM, and Windows UCRT64 coverage.
3. With an explicit installed Linux-compatible L1 bootstrap, run opt-in `make test-isolation` and prove L2 build and
   target operation with sibling trees inaccessible. Retain independent target-runtime operation after construction.
4. Current docs, the delta inventory, and ADR links agree on the delivered baseline before closing the plan.

## Non-goals

No catch-up implementation now, perpetual source parity, L1 stabilization work, new L2 language features, string-slice
or IFF implementation, self-hosting, release productization, tags, remote writes, or publication.

[diagnostics]: ../../../../docs/specs/compiler/diagnostic-code-catalog.md
[independent-compiler]: ../../../docs/decisions/0001-independent-canonical-compiler.md
[pointer-fixes]: ../../../../work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md
[recovery]: 2026-12-27-explicit-raw-pointer-recovery-noref.md
[roadmap]: ../../../docs/roadmap.md
[shared-recovery]: ../../../../work/plans/features/closed/2026-12-19-shared-explicit-raw-pointer-recovery-noref.md
[widening]: 2026-12-22-nullable-numeric-widening-noref.md
[wildcards]: ../../../../work/plans/bug-fixes/closed/2026-11-27-shared-wildcard-fallbacks-noref.md
