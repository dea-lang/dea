# Bug Fix Plan

## Preserve the type of mutable storage through pointer assignments

- Date: 2026-12-17
- Status: Completed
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
  - L0 Stage 1: Implemented
  - L0 Stage 2: Implemented
  - L1 canonical compiler: Implemented
- Subsystem: Assignment compatibility, implicit conversions and explicit pointer casts
- Modules:
  - `l0/compiler/stage1_py/l0_check_compat.py`, `l0/compiler/stage1_py/l0_check_expr.py`
  - `l0/compiler/stage2_l0/src/expr_types/compat.l0`, `l0/compiler/stage2_l0/src/expr_types/expr.l0`
  - `l1/compiler/src/expr_types/convert.l0`, `l1/compiler/src/expr_types/expr.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/integration/test_implicit_conversions.py`
  - `l0/tests/fixtures/pointer_invariance/`
  - `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`
  - `l1/compiler/tests/fixtures/pointer_invariance/`, `l1/compiler/tests/l1c_build_run_multi_cu_test.py`
- Related:
  - [docs/specs/language/nullable-numeric-widening.md][widening]
  - [docs/decisions/0030-valid-default-initialization.md][defaults]
  - [work/plans/features/2026-12-17-shared-language-safety-model-noref.md][safety]
  - [work/plans/bug-fixes/closed/2026-12-17-shared-optional-unwrap-conversions-noref.md][unwrap]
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
  - ADR: `docs/decisions/0033-mutable-pointer-invariance.md`
  - Rationale: Value conversion and writable alias compatibility need distinct rules across both levels. The nullable
    widening decision excludes pointer covariance from its scope but does not define general pointer compatibility.

## Reproduction before the fix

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

## Implementation

All three checkers now accept identical resolved types before considering conversions. For unequal pointer types only a
direct `void*` endpoint permits conversion. The old recursive checks applied value conversions to stored objects and
could change the type seen through an alias. Removing that recursion also removes the need to suppress lifted numeric
widening inside pointers. Explicit casts already delegate to assignment compatibility, including after removing an outer
optional layer.

Both level references document migration by copying the value or declaring optional storage. Compiler, runtime binding
and library builds required no compatibility casts.

## Diagnostics

The existing [docs/specs/compiler/diagnostic-code-catalog.md][catalog] covers every case. The fixtures check `TYP-0310`
through `TYP-0316` for contextual mismatches, `TYP-0286` for scalar heap initialization and `TYP-0230` with `TYP-0051`
for invalid casts in inferred initializers.

## Verification

On Intel macOS with Apple Clang 17.0.0 (`/usr/bin/clang`), all three compilers rejected the original probe at the alias
declaration with `TYP-0310`. Under both `--check` and `--gen`, the shared L0 fixtures matched 19 diagnostics per stage
and the L1 fixtures matched 23, including source lines and empty stdout. L1 adds wide integer, fixed array and function
pointer slots. The positive controls ran successfully with exact aliases, outer optional injection, direct raw round
trips and independent byte widening.

- L0 passed `make test-stage1` and `make test-stage2`, including triple bootstrap. The final pointer fixtures also
  passed the Stage 1 integration test and Stage 2 build/run test on rerun.
- L1 rebuilt 37 bundled interfaces and passed
  `make test-compiler TESTS="expr_types_test nullable_numeric_widening_test l1c_build_run_multi_cu_test"`.
- Both levels passed `make check-examples`. The change is trace-independent because it only rejects invalid programs
  during type checking and leaves runtime tracking, lowering and ownership unchanged.

## Non-goals

Do not change pointer representation, runtime tracking, ownership or the general numeric widening lattice. This fix does
not add a new raw pointer API or extend work to L2.

[catalog]: ../../../../docs/specs/compiler/diagnostic-code-catalog.md
[defaults]: ../../../../docs/decisions/0030-valid-default-initialization.md
[safety]: ../../features/2026-12-17-shared-language-safety-model-noref.md
[unwrap]: 2026-12-17-shared-optional-unwrap-conversions-noref.md
[widening]: ../../../../docs/specs/language/nullable-numeric-widening.md
