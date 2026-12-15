# Bug Fix Plan

## Preserve expression evaluation order

- Date: 2026-12-15
- Status: Completed
- Title: Define and preserve left-to-right evaluation of effectful operands in L0 and L1
- Kind: Bug Fix
- Severity: High
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: Stage 1 counter examples for ordinary operands and L1 ADR-0024 for named arguments.
- Porting rule: Port observable sequencing and cleanup across all targets. L1 additionally maps named arguments to
  declaration slots.
- Target status:
  - L0 Stage 1: Implemented
  - L0 Stage 2: Implemented
  - L1 canonical compiler: Implemented
- Subsystem: Expression lowering, argument conversion, propagation and ARC lifetimes
- Modules:
  - `l0/compiler/stage1_py/l0_backend_lowering.py`
  - `l0/compiler/stage2_l0/src/backend/lowering.l0`
  - `l1/compiler/src/backend/lower.l0`, `l1/compiler/src/backend/coerce.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/backend/test_codegen_semantics.py`,
    `l0/compiler/stage1_py/tests/backend/test_trace_arc.py`
  - `l0/compiler/stage2_l0/tests/backend_test.l0`, `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`
  - `l1/compiler/tests/backend_test.l0`, `l1/compiler/tests/l1c_build_run_multi_cu_test.py`
  - `l0/tests/fixtures/evaluation_order/main.l0`, `l1/compiler/tests/fixtures/evaluation_order/main.l1`
  - `l0/compiler/stage2_l0/tests/fixtures/backend_golden/`
- Related:
  - [docs/decisions/0031-expression-evaluation-order.md](../../../../docs/decisions/0031-expression-evaluation-order.md)
  - [l1/docs/reference/grammar.md](../../../../l1/docs/reference/grammar.md)
  - [l0/docs/reference/grammar.md](../../../../l0/docs/reference/grammar.md)
  - [l1/docs/decisions/0024-named-call-syntax-completeness-and-evaluation-order.md](../../../../l1/docs/decisions/0024-named-call-syntax-completeness-and-evaluation-order.md)
  - [docs/decisions/0002-arc-ownership-model.md](../../../../docs/decisions/0002-arc-ownership-model.md)
- Repro: Compare generated C for `digits(tick(n), tick(n))` and `digits(tick(n), maybe(n)?)`.

## Summary

The severity is High because the old lowering could reorder mutations, skip an earlier effect on propagation or read a
value after a later argument replaced its owner. L0 left sequencing underspecified. L1 already guaranteed written order
for named calls. Both levels now define left-to-right evaluation separately from precedence.

## ADR Impact

- Decision: Evaluate ordinary eager operands once from left to right in written order.
  - Scope: Shared
  - Disposition: New ADR
  - ADR: `docs/decisions/0031-expression-evaluation-order.md`
  - Rationale: Specifying order for positional calls, construction and eager binary operators makes observable behavior
    independent of C evaluation choices.
- Decision: Evaluate L1 named arguments in written order before placing values into declaration slots.
  - Scope: L1
  - Disposition: Covered by ADR
  - ADR: `l1/docs/decisions/0024-named-call-syntax-completeness-and-evaluation-order.md`
  - Rationale: The existing guarantee covers labels written in declaration order as well as permuted labels.

## Review evidence

```text
module ordering;
func tick(n: int*) -> int { *n = *n + 1; return *n; }
func maybe(n: int*) -> int? { return tick(n); }
func digits(a: int, b: int) -> int { return 10 * a + b; }
func plain(n: int*) -> int { return digits(tick(n), tick(n)); }
func propagated(n: int*) -> int? { return digits(tick(n), maybe(n)?); }
```

Before the fix, local generated C from L0 Stage 1, L0 Stage 2 and L1 left both calls to `tick` in the C argument list of
`plain`. For `propagated` each emitted the call to `maybe` and its presence test before the call to `tick`. L1 also left
both effects inline for `digits(a: tick(n), b: tick(n))`. The previous temporary path for permuted labels did not cover
this case. These observations concern generated C. No particular native result is assumed for the old code.

## Implementation

- Finish eager binary operands and call or constructor arguments in written order. Use typed temporaries after
  conversion where C could reorder observable evaluations. Constants, plain reads and a single checked operation that
  commutes with those reads can remain inline. Two operations that can fail still require ordering.
- Preserve the branch-local lowering of `&&` and `||`. Hold borrowed ARC snapshots across mutations. Register pending
  field owners for propagation cleanup and transfer them on successful construction. Emit the allocation after
  initializer statements that can propagate.
- In L1, evaluate an indirect callee before its arguments, bind named values to declaration slots after evaluation, and
  preserve order across array rows and packed variadic arguments. Keep existing named-call eligibility, the ABI,
  arithmetic checks and diagnostic codes.

## Verification

- The level-owned fixtures check `12` and a final count of two for both counter examples, `-1` for subtraction and
  short-circuit skips. A failing middle argument leaves the counter at two, skips the third argument and callee, and
  runs enclosing cleanup once. Other cases cover eager comparisons, a read before a write, checked division before
  propagation, value and heap construction, enum payloads, and replacement of a borrowed string's owner.
- L1 additionally checks `12` and `21` for in-order and permuted labels, an indirect callee, array and variadic argument
  order, and cleanup when a nested array initializer propagates.
- With freshly built compilers, both fixtures passed as C99 programs under Apple Clang 17 and GCC 15 at `-O0` and `-O2`
  on macOS, twelve combinations in total. ARC and memory traces on all three targets reported no errors, warnings,
  leaked objects or leaked strings. An additional optional-argument probe confirmed conversion before capture and an
  unwrap check before a later propagation test in the generated C.
- L0 passed 1,742 Stage 1 tests and all eight example checks. Of 59 Stage 2 cases, 56 passed initially. The backend and
  code generation cases passed after updating assertions and regenerating three Stage 2 goldens from Stage 1. In the
  initial `-O0` bootstrap, retained C was identical but native linker stubs differed in order. All 18 changed calls
  resolved to the same symbols. The strict `triple-test` rerun with default optimization passed the retained C and
  stripped native comparisons and the final compiler smoke test.
- L1 passed four example checks, the multi-module build-and-run test and the backend test with the updated shift
  sequencing assertion.
- All 34 L0 Stage 2 trace checks and the focused L1 backend trace passed with no leaked objects or strings.
