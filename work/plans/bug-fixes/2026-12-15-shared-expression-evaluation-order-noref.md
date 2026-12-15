# Bug Fix Plan

## Preserve expression evaluation order

- Date: 2026-12-15
- Status: Draft
- Title: Define and preserve left-to-right evaluation of effectful operands in L0 and L1
- Kind: Bug Fix
- Severity: High
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: Use the Stage 1 counter examples to specify ordinary operands and L1 ADR-0024 for named arguments.
- Porting rule: Port observable sequencing and cleanup across all targets. L1 additionally maps named arguments to
  declaration slots.
- Target status:
  - L0 Stage 1: Pending
  - L0 Stage 2: Pending
  - L1 canonical compiler: Pending
- Subsystem: Expression lowering, argument conversion, propagation and ARC lifetimes
- Modules:
  - `l0/compiler/stage1_py/l0_backend_lowering.py`, `l0/compiler/stage1_py/l0_backend_lifetime.py`
  - `l0/compiler/stage2_l0/src/backend/lowering.l0`, `l0/compiler/stage2_l0/src/backend/lifetime.l0`
  - `l1/compiler/src/backend/lower.l0`, `l1/compiler/src/backend/coerce.l0`, `l1/compiler/src/backend/lifetime.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/backend/test_codegen_semantics.py`,
    `l0/compiler/stage1_py/tests/backend/test_trace_arc.py`
  - `l0/compiler/stage2_l0/tests/backend_test.l0`, `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`
  - `l1/compiler/tests/backend_test.l0`, `l1/compiler/tests/l1c_build_run_multi_cu_test.py`
  - `l1/compiler/tests/fixtures/typing/typing_named_args_ok.l1`
- Related:
  - [l0/docs/reference/grammar.md](../../../l0/docs/reference/grammar.md)
  - [l1/docs/decisions/0024-named-call-syntax-completeness-and-evaluation-order.md](../../../l1/docs/decisions/0024-named-call-syntax-completeness-and-evaluation-order.md)
  - [docs/decisions/0002-arc-ownership-model.md](../../../docs/decisions/0002-arc-ownership-model.md)
- Repro: Compare generated C for `digits(tick(n), tick(n))` and `digits(tick(n), maybe(n)?)`.

## Summary

The severity is High because lowering a later operand into a separate statement can move a visible mutation ahead of an
earlier one or skip the earlier effect on propagation. Ordinary C call syntax cannot guarantee the proposed order. L0
describes precedence and permits side effects but leaves general operand sequencing underspecified. L1 already requires
written order for named calls and constructors.

## ADR Impact

- Decision: Evaluate ordinary eager operands once from left to right in written order.
  - Scope: Shared
  - Disposition: New ADR
  - ADR: `docs/decisions/`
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

In the local L0 Stage 1 review, generated C left both `tick` calls inside the argument list for `plain`. For
`propagated` it materialized `maybe(n)` and tested for absence before evaluating `tick(n)`. Both helpers increment the
same counter. These are generated-C observations. They establish neither a particular native result for `plain` nor a
cross-compiler runtime comparison.

In L1, `backend/coerce.l0` forces ordinary scalar temporaries for reordering when `is_out_of_order` is set. ARC
materialization has a separate path. In-order named calls may still leave effects in C arguments. Verify that hypothesis
at the call sites in `backend/lower.l0` and check Stage 2 independently.

## Scope and approach

1. Specify left-to-right evaluation for positional arguments, struct and enum payloads, `new` initializers and ordinary
   eager binary operands. Include observable reads, checked conversions and failures. Preserve existing grouping,
   short-circuit conditions and L1 named argument eligibility.
2. Finish each earlier evaluation before emitting the next operand's statements. Save its converted value if a later
   effect can change it, even for a simple read. Use typed temporaries for calls, constructors and C helper arguments.
   Only elide a temporary where sequencing and the captured value are provably unchanged.
3. For L1 compute in written order, then assemble the call or initializer from saved slots. Keep conditional right
   operands inside their branch. On `?` failure stop before later effects and clean up exactly the already acquired
   owners, including pending ARC arguments and enclosing `with` resources.
4. Document the order separately from precedence in the level references. Audit bootstrap code for dependence on
   incidental C order. Keep the ABI, arithmetic rules, ownership transfers and short-circuit semantics unchanged. No new
   diagnostic codes are expected.

## Verification criteria

- Use fresh compilers and a fresh `new int(0)` for each call. Under the proposed rule both examples return `12` (present
  for `propagated`) with counter `2`. A failing `maybe` that increments then returns null must leave `2`, skip a third
  argument in a three-argument control and skip the callee. Drop the counter in the caller.
- Require `12` for L1 `digits(a: tick(n), b: tick(n))` and `21` for `digits(b: tick(n), a: tick(n))`. Exercise value and
  heap constructors, enum payloads, an earlier read followed by a write, and `tick(n) - tick(n)` yielding `-1`. Assert
  skipped right operands for `false &&` and `true ||`.
- Inspect sequencing in generated C and compile and run level-owned probes under supported GCC and Clang at low and high
  optimization. Check normal and propagating exits with heap-backed strings under ARC and memory traces. Require no
  double releases, leaks or changes to bootstrap results.
