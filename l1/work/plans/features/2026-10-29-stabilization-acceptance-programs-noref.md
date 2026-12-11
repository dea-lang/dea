# Feature Plan

## Demonstrate the bounded L1 compiler and tool foundation

- Date: 2026-10-29
- Status: Draft
- Title: Validate L1 stabilization with public-API compiler and tool workloads
- Kind: Feature
- Parent Initiative: `l1/work/initiatives/0011-l1-stabilization.md`
- Priority: High
- Subsystem: Stdlib integration and stabilization acceptance

## Summary

After the required library contracts are delivered, exercise three bounded programs through public L1 APIs. These
workloads establish practical capability without migrating compiler-private support or expanding the language target.

## Acceptance Programs

1. Source indexer: traverse a source tree, read modules, emit deterministic index output and typed diagnostics, and
   publish output through a temporary file. Cover input and publication failures.
2. Build driver: execute a fixture child with exact arguments, explicit environment and working directory; redirect
   stdout/stderr to temporary files, wait and inspect exit status and binary output. No shell or concurrent in-memory
   capture helper is required.
3. Binary copier: copy arbitrary bytes in bounded reusable chunks, handling partial transfers and failures. Validate
   exact contents and byte count independently, with inputs larger than the working buffer.

The build-driver fixture is implemented in [l1/compiler/tests/fixtures/process_runtime/process_main.l1][build-driver].
Its integration test runs both environment modes and checks the exact file bytes and exit status.

## Verification

Run actual `.l1` programs against the delivered target stdlib. Cover spaces, quotes, empty arguments, Unicode, binary
bytes, EOF, partial transfers and resource cleanup. Keep native Windows evidence distinct from simulated path tests.
Require Linux, macOS Intel/ARM and Windows UCRT64 results plus fresh L1 artifact acceptance before stability
declaration.

## L2 compiler migration plan

When all three acceptance programs pass on the four supported native platforms, open a Draft L2 refactor plan under
`l2/work/plans/refactors/` in the same change that closes this acceptance plan. Link the new plan from this closure
record and [l2/docs/roadmap.md][l2-roadmap].

The follow-up covers the L2 compiler's L1 source. Map private native helpers and their callers to public L1 stdlib APIs
exercised by the acceptance programs. For each proposed replacement, identify the compiler behavior to preserve and the
L2 regression tests that will verify it. For example, assess whether `cfs_run_process` can preserve exact arguments and
distinguish a launch failure from a child exiting with status 127. Remove a helper only after its last caller has
migrated and the replacement passes those tests.

The L1 deliverable is the linked plan. Schedule its implementation after explicit L2 activation and completion of
[l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md][l2-catch-up], following the adoption boundary in
[l1/docs/decisions/0061-stdlib-first-io-delivery-boundary.md][stdlib-first].

## ADR Impact

- Decision: Verify the selected stabilization capabilities through bounded public-API workloads.
  - Scope: N/A
  - Disposition: ADR not warranted
  - ADR: None
  - Rationale: These programs validate the stabilization initiative's contracts without introducing an independent
    architecture.

## References

[build-driver]: ../../../compiler/tests/fixtures/process_runtime/process_main.l1
[l2-catch-up]: ../../../../l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md
[l2-roadmap]: ../../../../l2/docs/roadmap.md
[stdlib-first]: ../../../docs/decisions/0061-stdlib-first-io-delivery-boundary.md
