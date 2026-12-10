# ADR-0068: Explicit Child Output Capture

- Decision date: 2026-12-10
- Last edited: 2026-12-10
- Status: Accepted

## Context

A build driver needs the exit status and exact bytes from both output streams. A child can fill one pipe while the
parent waits for the other stream or for the child to exit.

## Decision

L1 exposes independent file and pipe routes for stdout and stderr. To capture both streams for later inspection, create
two private `std.temp` files, supply their open handles with `UseFile`, wait for the child, then rewind and read each
file. A caller selecting `Piped` consumes the bounded pipe while the child can still make progress.

## Rationale

File routing supports binary output of unknown size without requiring concurrent pipe reads or holding the entire output
in memory. Keeping the two files separate preserves each stream's contents and lets the caller choose how much to read.

## Consequences

The caller owns the temporary files, handles creation and I/O failures, and cleans up after inspection. Separate capture
preserves ordering within each stream. A combined inter-stream order, concurrent in-memory capture limits, timeouts and
partial-output policy would need their own contract. Concurrent capture is deferred to L2.

## Related Plans

- [l1/work/plans/features/closed/2026-08-30-process-spawning-and-anonymous-pipes-noref.md][plan]
- [l1/work/initiatives/closed/0006-process-and-host-services.md][initiative]

## Current Docs

- [l1/docs/reference/standard-library.md][process]
- [l1/docs/reference/standard-library.md][temp] (temporary files)

[initiative]: ../../work/initiatives/closed/0006-process-and-host-services.md
[plan]: ../../work/plans/features/closed/2026-08-30-process-spawning-and-anonymous-pipes-noref.md
[process]: ../reference/standard-library.md#stdprocess
[temp]: ../reference/standard-library.md#stdtemp
