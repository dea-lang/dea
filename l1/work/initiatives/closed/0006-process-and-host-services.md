# L1 Initiative 0006 - Process and Host Services

- Version: 2026-12-10
- Status: Completed
- Kind: Initiative
- Open plans: (none)
- Closed plans:
  - `l1/work/plans/features/closed/2026-08-30-process-spawning-and-anonymous-pipes-noref.md`
  - `l1/work/plans/features/closed/2026-08-30-secure-temporary-files-and-directories-noref.md`
  - `l1/work/plans/features/closed/2026-08-30-secure-os-entropy-noref.md`
  - `l1/work/plans/features/closed/2026-08-30-time-width-sleep-and-deadlines-noref.md`

## Summary

This initiative adds the host services needed by compiler drivers and build tools: secure OS entropy, race-free
temporary objects, shell-free process spawning with anonymous pipes, and time primitives for sleep, deadlines, and
timeouts. Public `std.*` modules remain typed and portable; `sys.*` modules and the C runtime contain POSIX and Win32
differences.

This initiative executes under the [L1 roadmap] and consumes the shared error and endpoint contracts from
[Initiative 0005].

## Stdlib-first delivery and compiler follow-up

Define complete public L1 host-service contracts and use existing compiler-private C helpers/tests as reference material
for implementation and platform edge cases. Private argument carriers, temporary-parent policy, fixed probe limits, and
coarse errors do not become the stdlib contract. Relevant child plans inventory those references before implementation.

L2 can later consume L1 stdlib through separately scoped migration work and remove superseded private helpers. Preserve
canonical L1's L0 bootstrap boundary. Compiler migration/removal and shared-private-code extraction are not completion
requirements for this initiative or its stdlib plans.

## Current baseline

- `std.process` launches direct children with explicit argv, environment, cwd and stream routing.
- `std.pipe` provides independently owned reader and writer endpoints with checked binary transfers.
- `std.entropy` supplies fallible secure host bytes through the synchronous buffer range protocol. Native CI passed on
  all four platforms, and ADR-0064 records the completed feature. `std.rand` is deterministic and is not a secure
  entropy source.
- `std.temp` creates exclusive private files and directories with result-owned cleanup and captured partial failures.
- `std.time` uses `long` seconds and normalized `int` nanoseconds. Checked calendar conversion, monotonic sleep,
  deadlines, structured errors, and explicit interruption/resumption are implemented.

## Decisions and invariants

1. `std.process` is shell-free by default and passes arguments as an argument vector.
2. `std.pipe` owns anonymous byte-pipe endpoints separately; broken-pipe behavior is reported as an error and must not
   terminate the process through `SIGPIPE`.
3. `SpawnOptions` controls arguments, environment replacement or overrides, working directory, and standard streams.
4. Native handles are non-inherited by default; only explicitly selected child endpoints cross the spawn boundary.
5. `std.entropy` is distinct from repeatable `std.rand` and is backed by the operating system.
6. Temporary objects are created exclusively and race-free; name-then-check construction is forbidden.
7. General wall, monotonic, and duration second fields use `long`; normalized nanoseconds remain `int`.
8. Deadline helpers use monotonic time, and timeout results remain distinguishable from operation failures.

## Phases and stdlib tiers

### Phase 0 - Secure entropy (Stdlib Tier 2)

Completed: `fill` and `random_bytes` use supported OS entropy facilities without a deterministic fallback. Native L1
`make test-ci` passed on Linux x86_64, macOS Intel, macOS ARM, and Windows UCRT64, including the entropy runtime suite
and child trace with zero leaked object or string pointers. ADR-0064 records the accepted contract.

Spawned plan: [secure OS entropy].

### Phase 1 - Temporary objects (Stdlib Tier 2)

Completed. Callers select a parent or use the validated host default. Cleanup consumes the owner once, preserves
published files, and reports partial progress. Native `make -C l1 test-ci` passed on Linux x86_64, macOS Intel, macOS
ARM64, and Windows UCRT64. ADR-0065 records the accepted contract.

[l1/work/plans/features/closed/2026-08-30-secure-temporary-files-and-directories-noref.md][secure temporary objects]

### Phase 2 - Process spawning and pipes (Stdlib Tier 2)

Completed. The build-driver fixture passes literal arguments and captures stdout and stderr to separate private files,
then waits and verifies the exit status and exact output bytes. Unified CI passed L1 `make test-ci` on Linux x86_64,
macOS Intel, macOS ARM64, and Windows UCRT64. The process runtime suite and both child traces passed on each platform
with zero leaked object or string pointers in the traces. All four host-service plans are closed.

[l1/work/plans/features/closed/2026-08-30-process-spawning-and-anonymous-pipes-noref.md][process spawning and anonymous pipes]

### Phase 3 - Sleep, deadlines, and timeouts (Stdlib Tier 3)

Completed: general time seconds use `long`; `sleep`, `sleep_until`, `deadline_after`, and `remaining` use monotonic
deadlines with checked arithmetic, structured failures, and caller-controlled interruption/resumption. Hosted
`Unified CI` on 2026-10-29 passed L1 `test-ci` on native Linux x86_64, macOS Intel, macOS ARM, and Windows UCRT64,
including the time runtime tests and canonical time traces with zero leaked object or string pointers.

Spawned plan: [time width, sleep, and deadlines].

## Dependencies

- OS errors, byte buffers, and file handles come from [Initiative 0005].
- Temporary-object work depends on the filesystem mutation and secure-entropy plans.

## Non-goals

- shell parsing in the primary process API
- pseudo-terminal support, job control, or daemonization
- named local IPC, shared memory, or an event loop
- cryptographic algorithms beyond obtaining host entropy
- calendaring or timezone-database management
- process-wide signal-handler APIs

## ADR Impact

- Decision: Define shell-free process spawning, separately owned anonymous pipe endpoints, explicit standard-stream
  routing, and inheritance of selected handles.
  - Scope: L1
  - Disposition: New ADR
  - ADR: `l1/docs/decisions/0066-shell-free-processes-and-pipe-ownership.md`
  - Rationale: Process construction and endpoint inheritance are durable portability, security, and ownership contracts.
- Decision: Anchor executable discovery in the parent and preserve the selected alias.
  - Scope: L1
  - Disposition: New ADR
  - ADR: `l1/docs/decisions/0067-executable-discovery-and-alias-preservation.md`
  - Rationale: Search and working-directory rules determine which program a caller launches.
- Decision: Let callers select files or pipes for child output capture.
  - Scope: L1
  - Disposition: New ADR
  - ADR: `l1/docs/decisions/0068-explicit-child-output-capture.md`
  - Rationale: Output routing determines when callers can wait and who owns capture storage.
- Decision: Separate secure operating-system entropy from deterministic pseudorandom generation.
  - Scope: L1
  - Disposition: Covered by ADR
  - ADR: `l1/docs/decisions/0064-secure-operating-system-entropy.md`
  - Rationale: The completed entropy contract records secure host sources, explicit partial failures, captured native
    errors, and no predictable fallback.
- Decision: Create private temporary objects under a validated, pinned parent and consume their cleanup owner once.
  - Scope: L1
  - Disposition: Covered by ADR
  - ADR: `l1/docs/decisions/0065-secure-temporary-files-and-directories.md`
  - Rationale: Temporary-object ownership ties cleanup to the original entry and preserves publication and partial
    failure outcomes.
- Decision: Use `long` seconds for general time values and monotonic time for deadlines.
  - Scope: L1
  - Disposition: Covered by ADR
  - ADR: `l1/docs/decisions/0050-wide-time-and-monotonic-deadlines.md`
  - Rationale: Wide seconds and monotonic deadline semantics are implemented and recorded in the accepted time ADR.
- Decision: Expose sleep interruption with the original deadline and leave restart policy to callers.
  - Scope: L1
  - Disposition: Covered by ADR
  - ADR: `l1/docs/decisions/0051-explicit-sleep-interruption-and-restart.md`
  - Rationale: The completed sleep contract preserves deadline budgets, captured errors, and explicit retry policy.

## References

[initiative 0005]: 0005-filesystem-and-stream-io.md
[l1 roadmap]: ../../../docs/roadmap.md
[process spawning and anonymous pipes]: ../../plans/features/closed/2026-08-30-process-spawning-and-anonymous-pipes-noref.md
[secure os entropy]: ../../plans/features/closed/2026-08-30-secure-os-entropy-noref.md
[secure temporary objects]: ../../plans/features/closed/2026-08-30-secure-temporary-files-and-directories-noref.md
[time width, sleep, and deadlines]: ../../plans/features/closed/2026-08-30-time-width-sleep-and-deadlines-noref.md
