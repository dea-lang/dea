# ADR-0030: Semantic Error Recovery by Dependency

- Decision date: 2026-12-17
- Last edited: 2026-12-17
- Status: Accepted

## Context

A signature can fail before expression analysis starts. Stopping every function body hides unrelated errors. Checking a
body without its parameter or result types can instead produce internal diagnostics.

## Decision

After a clean parse, check each selected declaration whose required signature and inline layouts are available. Keep a
usable signature when only its body fails. Check the arguments of a call with an unavailable signature independently,
without using that signature for argument or result checks. Preserve the names of locals that depend on unavailable
values so later references do not appear undeclared.

## Rationale

Availability is a property of the facts required by a check. An error count cannot distinguish an invalid signature from
an unrelated bad expression. Keeping failed dependencies explicit also preserves `TYP-0002` for missing internal state.

## Consequences

Both stages can report independent failures in the same analysis. Stage 2 owns partial signature data through
`AnalysisResult` and releases it on the usual cleanup path. Frontend errors still stop semantic analysis and any error
still prevents C emission.

## Related Plans

- [l0/work/plans/bug-fixes/closed/2026-12-16-semantic-error-recovery-and-literal-spans-noref.md](../../work/plans/bug-fixes/closed/2026-12-16-semantic-error-recovery-and-literal-spans-noref.md)

## Current Docs

- [l0/docs/specs/compiler/diagnostic-code-policy.md](../specs/compiler/diagnostic-code-policy.md#semantic-recovery)
- [l0/docs/reference/architecture.md](../reference/architecture.md#2-pass-responsibilities)
