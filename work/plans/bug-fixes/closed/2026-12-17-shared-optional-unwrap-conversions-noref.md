# Bug Fix Plan

## Check optional presence before converting the payload

- Date: 2026-12-17
- Status: Completed
- Last edited: 2026-12-19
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
  - L0 Stage 1: Implemented
  - L0 Stage 2: Implemented
  - L1 canonical compiler: Implemented
- Subsystem: Explicit cast checking, optional representation and generated C
- Modules:
  - `l0/compiler/stage1_py/l0_check_expr.py`, `l0/compiler/stage1_py/l0_backend_lowering.py`
  - `l0/compiler/stage2_l0/src/expr_types/expr.l0`, `l0/compiler/stage2_l0/src/backend/lowering.l0`
  - `l1/compiler/src/expr_types/expr.l0`, `l1/compiler/src/backend/lower.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/integration/test_casts.py`
  - `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`, `l0/tests/fixtures/optional_unwrap_cast/`
  - `l1/compiler/tests/l1c_build_run_multi_cu_test.py`, `l1/compiler/tests/fixtures/optional_unwrap_cast/`
- Related:
  - [l0/docs/decisions/0007-nullability-and-casts.md][casts]
  - [docs/specs/language/nullable-numeric-widening.md][widening]
  - [work/plans/bug-fixes/closed/2026-12-17-shared-mutable-pointer-invariance-noref.md][pointers]
  - [work/plans/features/2026-12-17-shared-language-safety-model-noref.md][safety]
- Original repro: Generate C and run `optionprobe` and `numprobe` below with each compiler.

## Summary

The pre-fix failure was Critical because an absent pointer could silently become a non-nullable `void*` with a null
representation. The same discrepancy between typing and lowering sent an optional integer wrapper to the host C compiler
as a scalar.

## ADR Impact

- Decision: Define which explicit casts can remove an optional layer and convert the payload in one expression.
  - Scope: Shared
  - Disposition: New ADR
  - ADR: `docs/decisions/0034-optional-unwrap-before-payload-conversion.md`
  - Rationale: Lifting preserves optional layers. Removing one while changing the payload type needs a separate shared
    rule for legality, evaluation order and failure.

## Reproduction before the fix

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

## Implementation

All three backends now check presence whenever an accepted explicit cast removes an optional layer. They extract the
payload in its own type and then apply the permitted implicit conversion. Pointer-shaped optionals use the existing
runtime unwrap check, while value optionals use their wrapper's presence field. L1 function pointers use a typed C null
check because C99 does not permit passing a function pointer to the object-pointer unwrap helper. The callable operand
is assigned to a temporary at its evaluation site and evaluated once.

The type checkers retain the existing payload compatibility rule. Provably null pointer and L1 function-pointer unwraps
now receive `TYP-0701` even when the target differs from the payload through a legal conversion. Invalid payload
conversions still receive `TYP-0230`. Casts that preserve the optional layer continue to preserve absence.

## Diagnostics

The existing [docs/specs/compiler/diagnostic-code-catalog.md][catalog] covers the conditions. No new diagnostic code was
assigned. A failed inferred initializer may also report `TYP-0051` after the cast error.

## Verification

- L0 Stage 1 passed its complete suite (1,782 tests), including C99 compilation, dynamic absence in default,
  `--check-basic`, and `--unchecked` modes, present-value controls, and static diagnostics under `--check` and `--gen`.
- L0 Stage 2 passed the focused expression typing and build/run suites. Its expression-type trace check reported zero
  leaked object and string pointers. The complete Stage 2 suite passed 60 cases and all eight examples passed.
- L1 rebuilt all bundled interfaces and passed focused expression typing, numeric widening, and multi-unit build/run
  suites. Tests covered absent pointer, numeric and callable operands in all three runtime modes, single evaluation,
  nested optional injection, static diagnostics and a present callable result. Its expression-type trace check reported
  zero leaked object and string pointers. Four generated-program optional-string ARC trace cases and all four examples
  passed.
- Both level references document the distinction between unwrapping and absence-preserving lifted conversion.

## Non-goals

Implicit assignment must still preserve every optional layer. Keep optional layouts, propagation, raw pointer privileges
and floating-point conversion policy unchanged. L2 is outside this plan.

[casts]: ../../../../l0/docs/decisions/0007-nullability-and-casts.md
[catalog]: ../../../../docs/specs/compiler/diagnostic-code-catalog.md
[pointers]: 2026-12-17-shared-mutable-pointer-invariance-noref.md
[safety]: ../../features/2026-12-17-shared-language-safety-model-noref.md
[widening]: ../../../../docs/specs/language/nullable-numeric-widening.md
