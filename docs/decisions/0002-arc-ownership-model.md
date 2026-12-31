# ADR-0002: ARC Ownership Model

- Decision date: 2025-12-29
- Last edited: 2026-12-31
- Status: Accepted

## Context

Dea languages allocate heap-managed values (strings, and future reference-counted types). A memory management discipline
was needed that is safe, deterministic, and implementable without a garbage collector or a tracing runtime.

The L0 ARC ownership model was established when ARC-managed strings were introduced on 2025-12-29. L1 was designed to
adopt the same model with no semantic divergence, making ARC a Dea-wide contract rather than an L0-specific detail.

## Decision

All Dea language levels use automatic reference counting (ARC) as the memory management contract for heap-managed types:

- Select and validate the destination before evaluating the RHS. Secure the converted incoming value by retaining a
  borrowed value or transferring ownership. After possible invalidation, revalidate the selected slot before accessing
  it. Release its current occupant once and install the secured value. Propagation skips the outer replacement.
- Keep owned temporaries alive through their use and clean up those whose ownership has not transferred.
- The caller protects each borrowed ARC argument from evaluation through later arguments, invocation and callee cleanup.
  This includes the last argument, indirect calls and calls with unknown effects. Release protection even when
  propagation skips the call. An existing owner suffices only if it covers the entire interval on every path.
- A read-only parameter borrows its ARC contents. If the callee can replace the parameter or its embedded storage,
  acquire independent ownership on entry and balance it on exit. In L1 this includes writing an embedded array element
  or exposing the array through a mutable view. A write through a pointer or a caller-backed slice changes separate
  storage.
- An ARC payload binding owns its value independently of the matched source from arm entry. On every exit, release each
  owner once unless it transferred to the result. A cleanup that cancels a return must discard its saved result.
- The `with` statement provides deterministic cleanup at block exit.
- `drop` releases an object allocated by `new` through its owning pointer. Cleanup releases any ARC fields it owns.
- Compiler backends insert the retain and release calls.

The C runtime provides the retain and release primitives for each level.

## Rationale

- ARC is simpler to implement than tracing GC and requires no stop-the-world pauses or runtime scanning.
- Compiler-inserted calls keep user code ARC-clean without manual retain/release discipline.
- A single shared model across Dea levels avoids inventing different memory contracts for each level.
- The runtime kernel boundary keeps reference-count manipulation in auditable C, not scattered through generated output.

## Consequences

- Every Dea backend must correctly handle ARC cleanup across all control-flow paths: `if`, `while`, `for`, `with`,
  `match`, `break`, `continue`, `return`, and the null-propagation operator `?`.
- Self-assignment is safe because the incoming value is secured first. In `*p = replace_and_return(p)`, if the call
  replaces A with B and returns C, the call releases A. The outer store releases B and installs C. If the RHS propagates
  instead, B remains in place.
- Callee entry ownership cannot protect a borrow from mutation during evaluation of later arguments. Retaining an ARC
  payload does not extend the lifetime of a manually managed allocation containing it.

## Related Plans

- [work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md][pointer-fixes]
- [work/plans/bug-fixes/closed/2026-12-27-shared-assignment-targets-and-borrowed-arc-noref.md][assignment-targets]
- [work/plans/bug-fixes/closed/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md][assignment-order]

## Current Docs

- [l1/docs/reference/ownership.md](../../l1/docs/reference/ownership.md)
- [l0/docs/reference/ownership.md](../../l0/docs/reference/ownership.md): normative ARC rules, slot-replacement
  contract, borrowed parameter discipline, `with` and `drop` semantics
- [l0/docs/decisions/0008-arc-ownership-model.md](../../l0/docs/decisions/0008-arc-ownership-model.md): L0-scoped ADR
  with full rationale and related bug-fix plans

[assignment-order]: ../../work/plans/bug-fixes/closed/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md
[assignment-targets]: ../../work/plans/bug-fixes/closed/2026-12-27-shared-assignment-targets-and-borrowed-arc-noref.md
[pointer-fixes]: ../../work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md
