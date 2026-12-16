# Bug Fix Plan

## Protect string-vector ownership during cleanup and reuse

- Date: 2026-12-16
- Status: Completed
- Title: Reject generic cleanup of StringVector and prevent duplicate releases after clear in L0 and L1
- Kind: Bug Fix
- Severity: High
- Scope: Shared
- Targets:
  - L0 Stage 1 (L0 std.vector)
  - L0 Stage 2 (L0 std.vector)
  - L1 canonical compiler (L1 std.vector)
- Origin: L0 standard library under Stage 1, with the same ownership defect reproduced in both other targets.
- Porting rule: Validate the same L0 source through Stage 2. Carry the ownership guarantee into the L1 library with
  L1-owned target tests.
- Target status:
  - L0 Stage 1 (L0 std.vector): Implemented
  - L0 Stage 2 (L0 std.vector): Implemented
  - L1 canonical compiler (L1 std.vector): Implemented
- Subsystem: Standard library containers, raw storage and string ARC
- Modules:
  - `l0/compiler/shared/l0/stdlib/std/vector.l0`
  - `l1/compiler/shared/l1/stdlib/std/vector.l1`, `l1/compiler/shared/l1/stdlib/std/process.l1`
  - `l0/compiler/stage2_l0/src/backend/lowering.l0`, `l1/compiler/src/backend/coerce.l0`
  - `l1/compiler/src/expr_types/lookup.l0`, `l1/compiler/src/link_driver/`
- Test modules:
  - `l0/tests/fixtures/string_vector/main.l0`, `l1/compiler/tests/fixtures/string_vector/main.l1`
  - `l0/compiler/stage1_py/tests/backend/test_trace_arc.py`
  - `l0/compiler/stage1_py/tests/type_checker/test_expr_typechecker_calls.py`
  - `l0/compiler/stage2_l0/tests/l0c_stage2_arc_trace_regression_test.py`
  - `l1/compiler/tests/l1c_arc_trace_regression_test.py`, `l1/compiler/tests/process_runtime_test.py`
  - `l0/compiler/stage2_l0/tests/string_vector_test.l0`, `l0/compiler/stage2_l0/tests/vector_test.l0`
  - `l0/compiler/stage2_l0/tests/vector_logical_bounds_test.py`
  - `l1/compiler/tests/vector_aliasing_test.py`, `l1/compiler/tests/vector_logical_bounds_test.py`
  - `l1/compiler/tests/string_vector_test.l0`
- Related:
  - [docs/decisions/0032-string-vector-ownership.md](../../../../docs/decisions/0032-string-vector-ownership.md)
  - [l0/docs/reference/ownership.md](../../../../l0/docs/reference/ownership.md)
  - [l1/docs/reference/ownership.md](../../../../l1/docs/reference/ownership.md)
  - [docs/decisions/0002-arc-ownership-model.md](../../../../docs/decisions/0002-arc-ownership-model.md)
- Repro: Pass an owning vector to generic cleanup, or clear a heap string with `sv_clear` and push a new value.

## Summary

Severity is High. Generic cleanup accepted a string vector and leaked owned references. Even callers using only the
documented string helpers could crash after clearing and reusing a vector. Avoiding generic cleanup alone could not
prevent that failure. Both defects affected L0 Stage 1, L0 Stage 2 and L1.

## ADR Impact

- Decision: Give StringVector a distinct owning wrapper around raw vector storage.
  - Scope: Shared
  - Disposition: New ADR
  - ADR: `docs/decisions/0032-string-vector-ownership.md`
  - Rationale: Changing a public transparent alias into a nominal type establishes a shared source and ownership
    boundary for both libraries. Explicit low-level access must preserve that boundary.

## Reproduction and evidence

```text
module cleanup_probe;
import std.system;
import std.vector;

func main() -> int {
    let words = sv_create(2);
    sv_push(words, argv(0) + "a");
    sv_clear(words);
    sv_push(words, "new");
    sv_free(words);
    return 0;
}
```

With the pre-fix development compilers and Apple Clang 17 on Intel macOS, `--run --trace-arc --trace-memory` on this
program produced `panic-invalid-state` on all three targets. Shrinking the array preserved its first slot. The next
assignment released the old string again because `sv_clear` had released its reference without resetting the slot.

Replacing the last three calls with `vec_free(words)` or with `vec_clear(words)` followed by `sv_free(words)` left one
leaked heap string in each run. The transparent alias allowed raw cleanup to bypass string releases. Both `sv_free`
alone and `sv_clear` followed immediately by `sv_free` passed with no leaks.

## Implementation

- `StringVector` owns its `VectorBase*` and requires one additional allocation. Passing the wrapper to `vec_free` or
  `vec_clear` now produces the existing `TYP-0312` argument mismatch, including through a function parameter. The
  generic vector implementation, type alias rules and diagnostic catalog are unchanged.
- `sv_remove_last` assigns the static empty string to the final slot before shortening the vector. Both `sv_clear` and
  `sv_free` use this operation to release all entries exactly once. Clear then resets the capacity to one. Free destroys
  both the backing vector and the wrapper.
- Both compiler backends and L1 named argument resolution use `sv_size`. The L1 link driver uses `sv_remove_last`. L1
  `std.process` borrows the backing storage for a synchronous call and retains its capacity and stride checks.
- Migrate raw operations on the old alias to typed helpers, including `sv_reserve`. Rebuild clients against the new
  layout. Map keys, set conversions and split results continue to use `sv_free`.

## Verification

On Intel macOS the bootstrap, runtime and target builds used Apple Clang 17.0.0 at
`/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin/clang`, checked with
`--no-default-config`. In `l0/`, `gmake -o venv install-dev-stage2` rebuilt the bootstrap. In `l1/`,
`gmake -o venv build runtime` used that compiler via `L1_BOOTSTRAP_L0C` and verified 37 bundled interfaces.

- All three compilers rejected both generic cleanup cases at `--check` with `TYP-0312`. The original reuse program,
  typed cleanup controls and a raw vector with `sizeof(string)` stride passed `--run --trace-arc --trace-memory` and the
  respective `check_trace_log.py --triage` with zero object and string leaks.
- The new native fixtures covered shared dynamic strings with a surviving caller, growth, reserve, removal, sorting,
  repeated clear, reuse and destruction. Removing from an already cleared vector failed the logical bounds check.
- L0 `gmake test-stage1` passed 1,759 tests. `gmake test-stage2` passed 59 tests including triple bootstrap and the
  native ARC regressions. All 34 `gmake test-stage2-trace` suites passed with zero leaks.
- L1 `gmake test-compiler` passed for `string_vector_test`, `vector_test`, `backend_test`, `expr_types_test`,
  `link_driver_test`, `vector_aliasing_test.py`, `vector_logical_bounds_test.py`, `l1c_arc_trace_regression_test.py`,
  `l1c_link_set_test.py`, `l1c_build_run_multi_cu_test.py` and `process_runtime_test.py`. The process suite passed with
  loopback socket binding available. The ARC regression compiled and traced the L1 fixture against L1 `std.vector`.
- L1 `gmake test-compiler-trace` passed the five implementation suites above and
  `gmake test-compiler-trace-children TESTS=process_main` passed with zero object and string leaks.
  `gmake check-examples` passed all eight L0 and four L1 examples.
