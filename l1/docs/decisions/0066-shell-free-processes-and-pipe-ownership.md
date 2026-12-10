# ADR-0066: Shell-Free Processes and Pipe Ownership

- Decision date: 2026-12-10
- Last edited: 2026-12-10
- Status: Accepted

## Context

A build driver must pass arguments and environment entries literally, choose which streams a child can access, and
observe how the child terminates. Pipes have blocking reads and writes. A spare writer can keep a reader waiting for
EOF.

## Decision

`std.process::spawn` launches one direct child with an argument vector, optional environment and working directory. Its
three standard streams default to `Null`. Only explicitly selected streams cross the launch boundary. A supplied file or
pipe stays caller-owned. A `Piped` route creates an endpoint owned by the process result and borrowed by the caller.
Endpoints from `std.pipe::create` each have an independent owner.

`wait` and `try_wait` cache the terminal status. POSIX reports an exit code or signal, and Windows preserves the
unsigned native exit code in a `long`. Cleanup closes owned endpoints and reaps the child. Result copies share that one
cleanup obligation.

## Rationale

Literal argument transport supports empty words, quotes and shell metacharacters. Selecting handles explicitly avoids
inheriting unrelated files, sockets and pipe ends. Retaining terminal status lets observation and cleanup agree even
after the native child has been reaped.

## Consequences

Readers see EOF once the last writer closes and buffered bytes are consumed. Runtime writes preserve partial progress
and report `BrokenPipe` when no readers remain. A native child on POSIX retains its signal policy on fresh piped output.
A supplied macOS pipe writer carries its existing `SIGPIPE` suppression into the child. Callers must account for
blocking when closing and waiting.

## Related Plans

- [l1/work/plans/features/closed/2026-08-30-process-spawning-and-anonymous-pipes-noref.md][plan]
- [l1/work/initiatives/closed/0006-process-and-host-services.md][initiative]

## Current Docs

- [l1/docs/reference/standard-library.md][process]
- [l1/docs/reference/standard-library.md][pipe] (pipe endpoints)

[initiative]: ../../work/initiatives/closed/0006-process-and-host-services.md
[pipe]: ../reference/standard-library.md#stdpipe
[plan]: ../../work/plans/features/closed/2026-08-30-process-spawning-and-anonymous-pipes-noref.md
[process]: ../reference/standard-library.md#stdprocess
