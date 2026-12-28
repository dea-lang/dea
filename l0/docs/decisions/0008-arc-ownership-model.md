# ADR-0008: ARC Ownership Model

- Decision date: 2025-12-29
- Last edited: 2026-12-28
- Status: Accepted

## Context

L0 strings are immutable heap-allocated values that can be passed around, returned from functions, stored in structs,
and used in temporaries. Without a memory management strategy, strings would either leak or require manual
`retain`/`release` calls everywhere.

The broader question was: what ownership discipline governs all ARC-managed types, not just strings?

## Decision

Strings (and any future ARC-managed types) use automatic reference counting (ARC) with compiler-inserted
`retain`/`release` calls.

The ARC model:

- Select and validate the destination before evaluating the RHS. Secure the converted incoming value by retaining a
  borrowed value or transferring ownership. After possible invalidation, revalidate the selected slot before accessing
  it. Release its current occupant once and install the secured value. Propagation skips the outer replacement.
- Keep owned temporaries alive through their use and clean up those whose ownership has not transferred.
- The caller protects each borrowed ARC argument from evaluation through later arguments, invocation and callee cleanup.
  This includes the last argument and calls with unknown effects. Release protection even when propagation skips the
  call. An existing owner suffices only if it covers the entire interval on every path.
- A read-only parameter borrows its ARC contents. If the callee can replace the parameter or its embedded storage,
  acquire independent ownership on entry and balance it on exit. A write through a pointer changes separate storage.
- An ARC payload binding owns its value independently of the matched source from arm entry. On every exit, release each
  owner once unless it transferred to the result. A cleanup that cancels a return must discard its saved result.
- The `with` statement provides deterministic cleanup at block exit.
- `drop` releases an object allocated by `new` through its owning pointer. Cleanup releases any ARC fields it owns.

The C kernel owns `rt_string_retain` and `rt_string_release`. The Stage 1 Python backend and Stage 2 L0 backend handle
ARC insertion logic.

## Rationale

- ARC is simpler to implement than a tracing garbage collector and requires no runtime scanning.
- Compiler-inserted calls mean user code stays ARC-clean without manual retain/release discipline.
- The kernel boundary keeps reference-count manipulation in auditable C code, not scattered through generated output.

## Consequences

- The backend must correctly handle ARC cleanup in all control-flow paths: `if`, `while`, `for`, `with`, `match`,
  `break`, `continue`, `return`, and the null-propagation operator `?`.
- Several early bug-fix plans addressed ARC correctness in edge cases (see Related Plans below).
- Self-assignment is safe because the incoming value is secured first. In `*p = replace_and_return(p)`, if the call
  replaces A with B and returns C, the call releases A. The outer store releases B and installs C. If the RHS propagates
  instead, B remains in place.
- Callee entry ownership cannot protect a borrow from mutation during evaluation of later arguments. Retaining an ARC
  payload does not extend the lifetime of a manually managed allocation containing it.

## Related Plans

- [work/plans/bug-fixes/closed/2026-12-27-shared-assignment-targets-and-borrowed-arc-noref.md][assignment-targets]
- [work/plans/bug-fixes/closed/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md][assignment-order]
- [l0/work/plans/bug-fixes/closed/2026-11-21-stage1-nullable-conversions-and-ownership-noref.md](../../work/plans/bug-fixes/closed/2026-11-21-stage1-nullable-conversions-and-ownership-noref.md)
  covers borrowed calls with converted temporaries and cleanup of allocated optional slots.
- [l0/work/plans/bug-fixes/closed/2026-02-15-arc-bug-fixes-noref.md](../../work/plans/bug-fixes/closed/2026-02-15-arc-bug-fixes-noref.md):
  ARC leaks for temporaries and discarded results
- [l0/work/plans/bug-fixes/closed/2026-02-17-arc-return-expression-temp-cleanup-noref.md](../../work/plans/bug-fixes/closed/2026-02-17-arc-return-expression-temp-cleanup-noref.md):
  leaked ARC temporaries in return expressions
- [l0/work/plans/bug-fixes/closed/2026-02-17-missing-cleanup-when-try-fails-in-with-noref.md](../../work/plans/bug-fixes/closed/2026-02-17-missing-cleanup-when-try-fails-in-with-noref.md):
  missing cleanup when `?` fails in `with` headers
- [l0/work/plans/bug-fixes/closed/2026-02-25-arc-opt-as-string-unwrap-ownership-noref.md](../../work/plans/bug-fixes/closed/2026-02-25-arc-opt-as-string-unwrap-ownership-noref.md):
  ownership lowering for `string?` unwrap
- [l0/work/plans/bug-fixes/closed/2026-03-11-general-logical-short-circuit-arc-temp-lowering-noref.md](../../work/plans/bug-fixes/closed/2026-03-11-general-logical-short-circuit-arc-temp-lowering-noref.md):
  ARC temps and `&&`/`||` short-circuit lowering
- [l0/work/plans/bug-fixes/closed/2026-03-11-stage1-backend-condition-arc-temp-control-flow-noref.md](../../work/plans/bug-fixes/closed/2026-03-11-stage1-backend-condition-arc-temp-control-flow-noref.md):
  ARC temps hoisted out of `if`/`while`/`for` headers
- [work/plans/bug-fixes/closed/2026-04-21-shared-arc-borrowed-param-reassignment-noref.md](../../../work/plans/bug-fixes/closed/2026-04-21-shared-arc-borrowed-param-reassignment-noref.md):
  defensive entry retain for borrowed param reassignment
- [work/plans/bug-fixes/closed/2026-04-30-shared-arc-owned-local-reassignment-semantics-noref.md](../../../work/plans/bug-fixes/closed/2026-04-30-shared-arc-owned-local-reassignment-semantics-noref.md):
  slot-replacement semantics correctness

## Current Docs

- [l0/docs/reference/ownership.md](../reference/ownership.md): normative ownership rules, ARC contract, and normative
  rules matrix
- [l0/docs/reference/design-decisions.md](../reference/design-decisions.md): §11 (string value semantics)

[assignment-order]: ../../../work/plans/bug-fixes/closed/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md
[assignment-targets]: ../../../work/plans/bug-fixes/closed/2026-12-27-shared-assignment-targets-and-borrowed-arc-noref.md
