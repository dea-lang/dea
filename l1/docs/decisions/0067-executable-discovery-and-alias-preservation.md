# ADR-0067: Executable Discovery and Alias Preservation

- Decision date: 2026-12-10
- Last edited: 2026-12-10
- Status: Accepted

## Context

A tool can select an executable by name, override the child's environment, and change its working directory in one
launch. A final symlink or executable alias can be part of the program's invocation contract.

## Decision

`find_executable` searches a bare name in the parent's `PATH` in order. An empty component selects the parent working
directory, a relative component starts there, and an unset `PATH` yields `NotFound`. Explicit paths bypass search.
Anchor the selected spelling before applying the child's working directory and preserve its final alias for launch and
the first argument.

POSIX checks effective execute access to a regular file. Windows follows file links, checks execute access, recognizes
App Execution Aliases, and accepts native `.exe` and `.com` suffixes case-insensitively. A suffixless name gains `.exe`.
Search continues past missing or inaccessible candidates and retains a permission failure if no candidate succeeds.

## Rationale

Resolving the program in the parent gives the same choice when the child receives a replacement environment or a
different working directory. Keeping the alias spelling supports programs that choose behavior from their invocation
name.

## Consequences

`current_executable` queries the host for the running image independently of the original first argument. The host can
return a different spelling. Both discovery functions return paths whose targets can change before a later launch.

## Related Plans

- [l1/work/plans/features/closed/2026-08-30-process-spawning-and-anonymous-pipes-noref.md][plan]
- [l1/work/initiatives/closed/0006-process-and-host-services.md][initiative]

## Current Docs

- [l1/docs/reference/standard-library.md][process]

[initiative]: ../../work/initiatives/closed/0006-process-and-host-services.md
[plan]: ../../work/plans/features/closed/2026-08-30-process-spawning-and-anonymous-pipes-noref.md
[process]: ../reference/standard-library.md#stdprocess
