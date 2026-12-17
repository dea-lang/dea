# Feature Plan

## Demonstrate the bounded L1 compiler and tool foundation

- Date: 2026-10-29
- Last reviewed: 2026-12-17
- Status: Completed
- Title: Validate L1 stabilization with public-API compiler and tool workloads
- Kind: Feature
- Parent Initiative: `l1/work/initiatives/0011-l1-stabilization.md`
- Priority: High
- Subsystem: Stdlib integration and stabilization acceptance

## Summary

All three public-API workloads passed native L1 CI on Linux x86_64, macOS Intel, macOS ARM and Windows UCRT64. This
completes the acceptance-program gate of [l1/work/initiatives/0011-l1-stabilization.md][initiative]. The capability
audit, documentation review and fresh artifact acceptance remain separate requirements for L1 stability.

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

[l1/compiler/tests/fixtures/stabilization/source_indexer.l1][indexer] walks sorted directory entries depth first, skips
symlinks, and writes each regular `.l1` file's slash-separated relative path and LF count as a tab-separated row. The
fixture uses names without tabs or newlines. It closes the temporary file before replacing the destination and consumes
the temporary owner on both success and failure.

[l1/compiler/tests/fixtures/stabilization/binary_copier.l1][copier] reuses a 4096-byte buffer through explicit EOF,
drains each valid prefix with `write_all`, and reports a 64-bit byte count after both closes succeed. It creates a new
destination exclusively and removes incomplete copies.

[l1/compiler/tests/stabilization_test.py][integration] checks exact index bytes, preserved destinations, temporary
cleanup, binary contents and counts independently. Inputs include empty files, one full buffer and multiple buffers with
a short tail. A separate traced driver uses the file runtime test shim to force one-byte transfers, failures after
partial progress, zero-progress writes, timeouts and close failures.

## Verification

The build driver covers exact arguments, including spaces, quotes, empty strings and Unicode, plus environment, working
directory, redirected binary output and exit status. Native CI confirmed the indexer and copier on all four platforms.
The local path simulation below is separate from native Windows evidence.

### Local evidence (2026-12-17)

On native macOS Intel, set `L0_CC`, `L1_CC` and `L1_RUNTIME_CC` to `/usr/bin/clang` (Apple Clang 17.0.0,
`clang-1700.6.4.2`). Run from `l1/`:

```sh
make test-compiler TESTS="stabilization_test file_runtime_test process_runtime_test l1c_child_trace_runner_test"
make test-compiler-trace-children TESTS="source_indexer binary_copier process_main pipe_main"
```

All four focused tests passed, including checked, traced and fault-injected indexer and copier cases. All four child
traces reported zero leaked object and string pointers. A separate command construction probe passed with POSIX paths
and simulated Windows drive and UNC paths, including mixed separators, spaces, Unicode and distinct destinations.

## L2 compiler migration plan

The follow-up [l2/work/plans/refactors/2026-12-17-compiler-stdlib-io-migration-noref.md][migration] is a Draft linked
from [l2/docs/roadmap.md][l2-roadmap]. It maps private helpers to candidate public APIs and caller-specific regressions.
Implementation follows explicit L2 activation and completion of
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

[build-driver]: ../../../../compiler/tests/fixtures/process_runtime/process_main.l1
[copier]: ../../../../compiler/tests/fixtures/stabilization/binary_copier.l1
[indexer]: ../../../../compiler/tests/fixtures/stabilization/source_indexer.l1
[initiative]: ../../../initiatives/0011-l1-stabilization.md
[integration]: ../../../../compiler/tests/stabilization_test.py
[l2-catch-up]: ../../../../../l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md
[l2-roadmap]: ../../../../../l2/docs/roadmap.md
[migration]: ../../../../../l2/work/plans/refactors/2026-12-17-compiler-stdlib-io-migration-noref.md
[stdlib-first]: ../../../../docs/decisions/0061-stdlib-first-io-delivery-boundary.md
