# Bug Fix Plan

## Require valid defaults for non-null storage

- Date: 2026-12-15
- Status: Completed
- Title: Reject implicit initialization that creates invalid non-null values in L0 and L1
- Kind: Bug Fix
- Severity: Critical
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: L0 Stage 1 allocation reproducer and expression typing rule.
- Porting rule: Match the rule and diagnostics in Stage 2. Extend the same test to L1 callable types and fixed arrays.
- Target status:
  - L0 Stage 1: Implemented
  - L0 Stage 2: Implemented
  - L1 canonical compiler: Implemented
- Subsystem: Expression typing, heap initialization, nullable injection and array padding
- Modules:
  - `l0/compiler/stage1_py/l0_check_expr.py`, `l0/compiler/stage1_py/l0_diagnostics.py`
  - `l0/compiler/stage2_l0/src/expr_types/expr.l0`
  - `l1/compiler/src/expr_types/expr.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/backend/test_codegen_constructors.py`
  - `l0/compiler/stage1_py/tests/diagnostics/test_diagnostic_codes.py`
  - `l0/compiler/stage2_l0/tests/expr_types_test.l0`, `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`
  - `l1/compiler/tests/expr_types_test.l0`, `l1/compiler/tests/l1c_build_run_multi_cu_test.py`
  - `l0/tests/fixtures/default_initialization/`, `l1/compiler/tests/fixtures/default_initialization/`
  - `l1/compiler/tests/fixtures/diagnostics/codes.json`
- Related:
  - [l0/docs/decisions/0007-nullability-and-casts.md](../../../../l0/docs/decisions/0007-nullability-and-casts.md)
  - [l0/docs/reference/ownership.md](../../../../l0/docs/reference/ownership.md)
  - [l1/docs/reference/ownership.md](../../../../l1/docs/reference/ownership.md)
  - [l1/docs/decisions/0011-fixed-size-array-policy.md](../../../../l1/docs/decisions/0011-fixed-size-array-policy.md)
- Repro: Run `--check` or `--gen` on the example below or the level's `invalid_defaults` fixture.

## Summary

The severity is Critical because ordinary typed code could obtain a null pointer from a field declared non-null. A later
conversion that must produce a present optional could silently produce absence. A dereference or indirect call could
consume an invalid value.

## ADR Impact

- Decision: Require every implicitly initialized value to have a valid default for its resolved type.
  - Scope: Shared
  - Disposition: New ADR
  - ADR: `docs/decisions/0030-valid-default-initialization.md`
  - Rationale: A recursive rule limits the documented zero-initialization guarantee and changes which allocations are
    legal across both levels.
- Decision: Permit omitted L1 array elements only when their element type admits a default.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0011-fixed-size-array-policy.md`
  - Rationale: The array policy now conditions zero padding on the validity of the omitted values.

## Reproduction and findings

```text
module defaults;
struct Slot { value: int*; }

func main() -> int {
    let slot = new Slot();
    let item: int* = slot.value;
    let observed: int*? = item;
    drop slot;
    if (observed == null) { return 1; }
    return 0;
}
```

The original in-memory Stage 1 review found a zero-initialized C struct and a plain pointer copy on injection. The
review did not execute that program. Before the fix, fresh builds of all three compilers accepted the example. After the
fix, both `--check` and `--gen` report `TYP-0284` at `new Slot()` (line 5, column 16) with the path
`defaults::Slot.value` and no generated C.

## Implementation

- All three expression checkers inspect resolved types when `new T` or `new T()` omits the initializer. They visit each
  nominal layout once, walking struct fields and the first enum variant's payload in declaration order. An empty enum
  has no default. Signature analysis remains responsible for cycles and unresolved types.
- Non-null pointers, including L1 safe and unsafe function pointers, require explicit values. An outer optional stops
  the check because its default is absence. Direct enum allocation diagnostics, explicit initializer checks and existing
  scalar, string and empty struct defaults are unchanged.
- L1 checks fixed-array element types recursively. After selecting the outer literal or row fill, it checks the first
  omitted element of each incomplete tail. Suppressing diagnostics during the speculative check ensures that a nested
  allocation reports once. The checker retains the known expression type for error recovery.
- Rechecked the catalog and registered `TYP-0284` for invalid allocation defaults and `TYP-0819` for invalid L1 array
  padding in
  [docs/specs/compiler/diagnostic-code-catalog.md](../../../../docs/specs/compiler/diagnostic-code-catalog.md). Both
  diagnostics include the failing path. No bootstrap source, backend, pointer representation, raw allocator or cleanup
  change was needed.

## Verification

Local checks used Apple Clang 17.0.0 on Intel macOS, selected with `xcrun --find clang` for `L0_CC`, `L1_CC` and
`L1_RUNTIME_CC`. L1 used the freshly built `l0/build/dea/bin/l0c-stage2` through `L1_BOOTSTRAP_L0C`.

- From `l0/`, `gmake test-stage1` passed 1,740 tests and `gmake test-stage2` passed 59.
  `gmake triple-test check-examples` passed all bootstrap rounds, the final smoke check and eight examples. All 34
  `gmake test-stage2-trace` cases passed across the focused expression test and the remaining sweep, with no object or
  string leaks.
- From `l1/`, `gmake build runtime check-examples` built the compiler and runtime and checked four examples. Of the 104
  normal `gmake test-compiler` cases, 103 passed in the sandbox. Its loopback restriction blocked the remaining socket
  inheritance test. `gmake test-compiler TESTS=process_runtime_test.py` passed with loopback access.
  `gmake test-compiler-trace TESTS=expr_types_test` reported no object or string leaks.
- With both `--check` and `--gen`, the negative fixtures produced four allocation errors per L0 stage and ten allocation
  plus eight padding errors in L1. All exited with status 1 and empty stdout. Additional probes checked imported fields,
  empty enums, pointer allocation and recursive layouts. Invalid cycles and unresolved fields retained their original
  signature diagnostics. L1 also diagnosed invalid defaults through a compiled provider interface in both `--gen` and
  `--compile` modes.
- Each compiler's `--gen` output for `valid_defaults` compiled with `-std=c99`. The programs ran successfully with
  `--trace-arc --trace-memory`. Each L0 run dropped all five objects, L1 dropped all eight and each run freed its
  dynamic string. The trace checkers reported zero leaks.
