# Bug Fix Plan

## Check optional presence before converting the payload

- Date: 2026-12-17
- Status: Draft
- Title: Prevent explicit casts from bypassing optional unwrap checks or emitting invalid C in L0 and L1
- Kind: Bug Fix
- Severity: Critical
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: Define the accepted cast combinations and failure behavior with L0 Stage 1 reproductions.
- Porting rule: Match typing and failure semantics in Stage 2. Use L1's own legal payload conversions and
  representations.
- Target status:
  - L0 Stage 1: Pending
  - L0 Stage 2: Pending
  - L1 canonical compiler: Pending
- Subsystem: Explicit cast checking, optional representation and generated C
- Modules:
  - `l0/compiler/stage1_py/l0_check_compat.py`, `l0/compiler/stage1_py/l0_check_expr.py`
  - `l0/compiler/stage1_py/l0_backend_lowering.py`, `l0/compiler/stage1_py/l0_backend_convert.py`
  - `l0/compiler/stage2_l0/src/expr_types/compat.l0`, `l0/compiler/stage2_l0/src/expr_types/expr.l0`
  - `l0/compiler/stage2_l0/src/backend/lowering.l0`, `l0/compiler/stage2_l0/src/backend/convert.l0`
  - `l1/compiler/src/expr_types/convert.l0`, `l1/compiler/src/expr_types/expr.l0`
  - `l1/compiler/src/backend/lower.l0`, `l1/compiler/src/backend/coerce.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/integration/test_casts.py`
  - `l0/compiler/stage1_py/tests/type_checker/test_expr_typechecker_casts_and_nullability.py`
  - `l0/compiler/stage2_l0/tests/expr_types_test.l0`, `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`
  - `l1/compiler/tests/expr_types_test.l0`, `l1/compiler/tests/nullable_numeric_widening_test.py`
  - `l1/compiler/tests/l1c_build_run_multi_cu_test.py`
- Related:
  - [l0/docs/decisions/0007-nullability-and-casts.md][casts]
  - [docs/specs/language/nullable-numeric-widening.md][widening]
  - [work/plans/bug-fixes/closed/2026-12-17-shared-mutable-pointer-invariance-noref.md][pointers]
  - [work/plans/features/2026-12-17-shared-language-safety-model-noref.md][safety]
- Repro: Generate C and run `optionprobe` and `numprobe` below with each compiler.

## Summary

Severity is Critical because an absent pointer can silently become a non-nullable `void*` with a null representation.
The same discrepancy between typing and lowering sends an optional integer wrapper to the host C compiler as a scalar.

## ADR Impact

- Decision: Define which explicit casts can remove an optional layer and convert the payload in one expression.
  - Scope: Shared
  - Disposition: New ADR
  - ADR: `docs/decisions/`
  - Rationale: Lifting preserves optional layers. Removing one while changing the payload type needs a separate shared
    rule for legality, evaluation order and failure.

## Reproduction and current behavior

Save each module under its own name with the level's extension in a temporary source root. From the owning level
directory use `<compiler> -Rp <root> --gen <module>` and `--run`. Use `./scripts/l0c` and `./build/dea/bin/l0c-stage2`
in L0 and `./build/dea/bin/l1c` in L1.

```text
module optionprobe;
func absent() -> int*? { return null; }
func main() -> int {
    let maybe = absent();
    let region: void* = maybe as void*;
    let seen: void*? = region;
    if (seen == null) { return 42; }
    return 0;
}
```

```text
module numprobe;
func absent() -> byte? { return null; }
func main() -> int {
    let maybe = absent();
    let seen: int = maybe as int;
    return seen;
}
```

On Intel macOS with Apple Clang 17.0.0, all three compilers emitted a plain pointer cast for `optionprobe`. Each checked
run returned 42. Replacing both `void*` spellings with `int*` produced the expected `unwrap of empty optional` failure.
For `numprobe`, all three emitted a direct cast of the optional wrapper to the C integer type. Clang rejected that C
before execution.

## Root cause and approach

1. The checkers accept an explicit cast from an optional when its payload is assignable to the destination. The backends
   select the unwrap helper only for an exact payload match. Inventory these paths for both pointer and wrapper
   representations, including aliases and L1 callable types.
2. Preserve accepted one-layer unwraps followed by a legal implicit payload conversion, including `byte` to `int` and
   supported direct `int*` to `void*` conversion. Apply the pointer compatibility plan to that second step. Reject
   unsupported combinations during analysis. Do not infer permission for an additional explicit narrowing cast or for
   discarding multiple layers.
3. Evaluate the operand once, check presence, extract the correctly typed payload and only then convert it. Preserve ARC
   ownership and cleanup. Keep lifted conversions such as `byte?` to `int?` on the absence-preserving path. Document the
   distinction and examples in both level references.

## Diagnostics

Use [docs/specs/compiler/diagnostic-code-catalog.md][catalog]. Preserve `TYP-0701` for provably null pointer unwraps,
including otherwise legal pointer conversions, and `TYP-0230` for illegal casts. Recheck the catalog and L0 parity when
implementing. Dynamic absence uses the existing runtime unwrap failure. No new diagnostic code is planned.

## Verification criteria

- Both programs must pass semantic analysis and compile to C99 objects on all three targets. Running each with an absent
  operand must report `unwrap of empty optional` in default, `--check-basic` and `--unchecked` modes. Assert the failure
  reason independently of the exit status and host compilation.
- Present controls must preserve pointer identity and yield the widened integer value. Count calls to an effectful
  operand. Include the exact-type control, nested optional injection and lifted widening with absent and present
  payloads. Retain ARC trace checks for managed unwraps.
- Check static failures under `--check` and `--gen` with expected codes and no C output. Share fixtures between the L0
  stages and keep L1 fixtures local. Run the affected typing, backend and driver suites for each target.

## Non-goals

Implicit assignment must still preserve every optional layer. Keep optional layouts, propagation, raw pointer privileges
and floating-point conversion policy unchanged. L2 is outside this plan.

[casts]: ../../../l0/docs/decisions/0007-nullability-and-casts.md
[catalog]: ../../../docs/specs/compiler/diagnostic-code-catalog.md
[pointers]: closed/2026-12-17-shared-mutable-pointer-invariance-noref.md
[safety]: ../features/2026-12-17-shared-language-safety-model-noref.md
[widening]: ../../../docs/specs/language/nullable-numeric-widening.md
