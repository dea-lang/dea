# Bug Fix Plan

## Preserve the type of mutable storage through pointer assignments

- Date: 2026-12-17
- Status: Draft
- Title: Reject pointer conversions that let a writable alias change the stored type in L0 and L1
- Kind: Bug Fix
- Severity: Critical
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: Establish the shared pointer compatibility rule and its negative fixtures in L0 Stage 1.
- Porting rule: Match the rule and diagnostics in Stage 2. Apply it to L1's full set of pointee types and aliases.
- Target status:
  - L0 Stage 1: Pending
  - L0 Stage 2: Pending
  - L1 canonical compiler: Pending
- Subsystem: Assignment compatibility, implicit conversions and explicit pointer casts
- Modules:
  - `l0/compiler/stage1_py/l0_check_compat.py`, `l0/compiler/stage1_py/l0_check_expr.py`
  - `l0/compiler/stage2_l0/src/expr_types/compat.l0`, `l0/compiler/stage2_l0/src/expr_types/expr.l0`
  - `l1/compiler/src/expr_types/convert.l0`, `l1/compiler/src/expr_types/expr.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/integration/test_implicit_conversions.py`
  - `l0/compiler/stage1_py/tests/type_checker/test_expr_typechecker_casts_and_nullability.py`
  - `l0/compiler/stage2_l0/tests/expr_types_test.l0`, `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`
  - `l1/compiler/tests/expr_types_test.l0`, `l1/compiler/tests/l1c_build_run_multi_cu_test.py`
- Related:
  - [docs/specs/language/nullable-numeric-widening.md][widening]
  - [docs/decisions/0030-valid-default-initialization.md][defaults]
  - [work/plans/features/2026-12-17-shared-language-safety-model-noref.md][safety]
  - [work/plans/bug-fixes/2026-12-17-shared-optional-unwrap-conversions-noref.md][unwrap]
- Repro: Run `slotprobe` below in default checked mode with each compiler.

## Summary

Severity is Critical because ordinary typed code can silently write null into a non-null pointer slot. Both aliases
refer to live, aligned storage of the right size, so the pointer tracker accepts the access. The same compatibility rule
also admits conversions that produce invalid C.

## ADR Impact

- Decision: Require invariant pointee types for mutable typed pointers and specify the boundary of raw `void*`
  conversions.
  - Scope: Shared
  - Disposition: New ADR
  - ADR: `docs/decisions/`
  - Rationale: Value conversion and writable alias compatibility need distinct rules across both levels. The nullable
    widening decision excludes pointer covariance from its scope but does not define general pointer compatibility.

## Reproduction and current behavior

Save as `slotprobe.l0` or `slotprobe.l1` under a temporary source root. From the owning level directory run
`<compiler> -Rp <root> --run slotprobe` with `./scripts/l0c` and `./build/dea/bin/l0c-stage2` in L0 and
`./build/dea/bin/l1c` in L1.

```text
module slotprobe;
type Ptr = int*;
type Maybe = Ptr?;
func main() -> int {
    let n = new int(7);
    let slot = new Ptr(n);
    let writable: Maybe* = slot;
    *writable = null;
    let seen: Ptr? = *slot;
    let result = 0;
    if (seen == null) { result = 42; }
    drop slot;
    drop n;
    return result;
}
```

All three checked runs returned 42 on Intel macOS with Apple Clang 17.0.0. Removing the store made each return 0. In a
separate program, assigning a `byte*` parameter to an `int*` local passed `--gen` on all three targets. Clang rejected
the incompatible pointer initialization during native compilation.

## Root cause and approach

1. The checkers recursively apply assignment compatibility to pointees. A value can acquire an optional layer or widen
   numerically, but copying an address performs neither conversion on the stored value. Compare resolved pointee types
   for equality, retaining nominal identities and all nested pointer and nullable layers.
2. Keep outer injection from `T*` to `T*?` and ordinary value widening. Preserve supported direct conversions to and
   from `void*` at the raw storage boundary. Review nested forms such as `T**` to `void**` separately and prevent the
   direct exception from applying recursively. Check compiler, runtime binding and library callers for dependencies.
3. Apply the rule to initializers, assignments, arguments, returns, aggregate construction, heap initialization and
   explicit casts. The companion unwrap plan uses this same compatibility decision after removing an optional layer.
   Document legal conversions, raw pointer obligations and migration examples in the level references.

## Diagnostics

Use the existing context-specific mismatches in [docs/specs/compiler/diagnostic-code-catalog.md][catalog], including
`TYP-0051` and `TYP-0310` through `TYP-0316` as applicable. Use `TYP-0230` for invalid explicit casts. Check the actual
context against Stage 1 and the live catalog during implementation. No new code or reservation is planned.

## Verification criteria

- Both L0 stages share negative fixtures. L1 owns equivalent cases plus wide integers, arrays and function pointer
  slots. Reject `slotprobe` at the alias declaration even without the store. Reject `byte*` to `int*` before C emission.
  Require the expected diagnostic and source location under `--check` and `--gen`, with no C output.
- Exercise aliases, nested pointers and explicit casts. Positive controls must compile as C99 and run with exact pointee
  types, outer optional injection, legal raw pointer round trips and independent value widening.
- Rebuild the native compilers and run each owning level's affected suites and examples. Verify that the compilers and
  standard libraries still build without adding casts that hide incompatible typed aliases.

## Non-goals

Do not change pointer representation, runtime tracking, ownership or the general numeric widening lattice. This fix does
not add a new raw pointer API or extend work to L2.

[catalog]: ../../../docs/specs/compiler/diagnostic-code-catalog.md
[defaults]: ../../../docs/decisions/0030-valid-default-initialization.md
[safety]: ../features/2026-12-17-shared-language-safety-model-noref.md
[unwrap]: 2026-12-17-shared-optional-unwrap-conversions-noref.md
[widening]: ../../../docs/specs/language/nullable-numeric-widening.md
