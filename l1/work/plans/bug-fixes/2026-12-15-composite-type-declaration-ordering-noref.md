# Bug Fix Plan

## Order composite type declarations by C dependencies

- Date: 2026-12-15
- Status: Draft
- Title: Emit L1 nominal and synthesized C types before their dependent declarations
- Kind: Bug Fix
- Severity: High
- Subsystem: Per-module C emission, type definitions and wrapper dependencies
- Modules:
  - `l1/compiler/src/backend/types.l0`, `l1/compiler/src/backend/output.l0`
  - `l1/compiler/src/c_emitter/declarations.l0`, `l1/compiler/src/c_emitter/wrappers.l0`
  - `l1/compiler/src/c_emitter/types.l0`, `l1/compiler/src/c_emitter/type_names.l0`
- Test modules:
  - `l1/compiler/tests/fixtures/typing/slice_lifetime_ok.l1`
  - `l1/compiler/tests/fixtures/driver/fixed_array_field.l1`,
    `l1/compiler/tests/fixtures/driver/fixed_array_field_main.l1`
  - `l1/compiler/tests/slice_lifetimes_test.l0`, `l1/compiler/tests/slice_trace_test.l0`
  - `l1/compiler/tests/backend_test.l0`, `l1/compiler/tests/wrapper_emitter_test.l0`
  - `l1/compiler/tests/l1c_compile_only_test.py`
- Related:
  - [l1/work/plans/bug-fixes/closed/2026-10-29-borrowed-slice-escape-noref.md][slice-escape]
  - [work/plans/bug-fixes/closed/2026-11-11-shared-array-field-wrapper-ordering-noref.md][array-fields]
  - [l1/docs/reference/c-backend-design.md][backend]
  - [l1/docs/decisions/0007-function-pointer-types.md][callables]
- Repro: Generate C for `slice_lifetime_ok` and compile it with the L1 runtime headers.

## Summary

The severity is High because valid combinations of slices, arrays and function pointers pass analysis but yield
declarations a C99 compiler rejects. Replacing the callback or changing the storage type would alter the program's API
or behavior.

## ADR Impact

- Decision: Satisfy C declaration dependencies for the existing L1 type representations.
  - Scope: N/A
  - Disposition: ADR not warranted
  - ADR: None
  - Rationale: Ordering definitions inside the current per-module emitter preserves the type system, ownership rules,
    layouts, linkage and interface format.

## Review evidence and reproduction

The local review used the existing development `l1c` and Apple Clang 17. `slice_lifetime_ok.l1` passed `--check`. Its
generated C referred to `dea_func_int_sl_int` and `__deaWi` before the required typedefs. The fixture contains both a
callable field and an array of slice descriptors.

```text
type Consumer = func(int[]) -> int;
struct Callback { consume: Consumer; }
```

Inside `test`, `let rows: int[][2] = [outer, holder.data];` requires the element descriptor before the array can store
it by value. Reduce each dependency separately and retain the complete fixture as the integration case.

From `l1/` rebuild with `L1_BOOTSTRAP_L0C` set to the absolute path of a fresh L0 Stage 2 compiler. Set `L1_CC` to a
supported GCC or capability-verified Clang executable and record its path and version. Include any required host flags
used by the compile-only suite.

```sh
out=$(mktemp -d)
fixtures=compiler/tests/fixtures/typing
./build/dea/bin/l1c --check -Rp "$fixtures" slice_lifetime_ok
./build/dea/bin/l1c --gen -Rp "$fixtures" -o "$out/slices.c" slice_lifetime_ok
"$L1_CC" -std=c99 -I compiler/shared/runtime/include -c "$out/slices.c" -o "$out/slices.o"
```

## Current state and scope

The [l1/work/plans/bug-fixes/closed/2026-10-29-borrowed-slice-escape-noref.md][slice-escape] plan explicitly recorded
this as an analysis-only positive with a separate C ordering failure. The
[work/plans/bug-fixes/closed/2026-11-11-shared-array-field-wrapper-ordering-noref.md][array-fields] repair emitted
array-related wrappers before aggregate fields and enum payloads. Its scope excluded general callable and slice ordering
and left the pointer-to-array self-reference open.

The current output pass emits nominal definitions before its final array, slice and function-pointer sweeps.
`cem_emit_array_field_wrappers` handles a subset of field dependencies. `cem_emit_type_typedef_deps` has no slice
branch, and callable dependency traversal focuses on other callables. Confirm the first unmet dependency for each
failure and check collection separately from ordering. Moving one whole sweep earlier may break arrays of nominal
values.

## Approach

1. Collect required names for each translation unit from local and imported declarations, signatures, aliases and
   body-only types. Account for structs, enum payloads, arrays, slice descriptors, optional wrappers and callable
   parameters and results.
2. Distinguish references needing an available name or forward tag from storage requiring a complete definition. Emit
   prerequisites before opening a dependent definition. For example, emit the slice descriptor before the array of
   descriptors and make the slice type available to the callable typedef before defining `Callback`.
3. Use a deterministic dependency traversal with explicit visiting and emitted states. Reuse existing name and guard
   rules. Handle legal pointer recursion with forward declarations and preserve rejection of actual by-value cycles.
   Include `struct Node { next: Node[1]*; }` as a test of the distinction between naming the wrapper and completing its
   element.
4. Keep ABI names, layout, flattened dimensions, nullable niches, interface identities and ARC behavior stable. Preserve
   slice escape checks and their negative fixtures. Update the backend ordering description during implementation. No
   new diagnostic code or lifetime rule is proposed.

## Verification criteria

- Compile the unmodified positive fixture directly as C99 and through `--compile --keep-c`. Build and run its `main` and
  require exit zero. Check both isolated reductions and existing fixed-array field programs.
- Cover nested descriptors, callable fields and enum payloads, arrays of nominal values and pointers, optional wrappers,
  legal recursive pointers and imported signatures. Assert prerequisites precede uses, each definition appears once and
  repeated generation is deterministic. Require identical module C across equivalent generation and retained-C modes.
- Run the focused backend, wrapper, compile-only and lifetime suites with a fresh canonical compiler. Verify supported
  GCC and Clang builds. Exercise ARC-bearing arrays and callable invocation with traced target programs and require zero
  leaked objects or strings. Keep invalid slice escapes rejected.

[array-fields]: ../../../../work/plans/bug-fixes/closed/2026-11-11-shared-array-field-wrapper-ordering-noref.md
[backend]: ../../../docs/reference/c-backend-design.md
[callables]: ../../../docs/decisions/0007-function-pointer-types.md
[slice-escape]: closed/2026-10-29-borrowed-slice-escape-noref.md
