# Bug Fix Plan

## Order composite type declarations by C dependencies

- Date: 2026-12-16
- Status: Completed
- Title: Emit L1 nominal and synthesized C types before their dependent declarations
- Kind: Bug Fix
- Severity: High
- Subsystem: Per-module C emission, type definitions and wrapper dependencies
- Modules:
  - `l1/compiler/src/backend/types.l0`, `l1/compiler/src/backend/output.l0`
  - `l1/compiler/src/c_emitter/declarations.l0`, `l1/compiler/src/c_emitter/wrappers.l0`
  - `l1/compiler/src/c_emitter/state.l0`
- Test modules:
  - `l1/compiler/tests/fixtures/typing/slice_lifetime_ok.l1`
  - `l1/compiler/tests/fixtures/driver/composite_order_main.l1`, `l1/compiler/tests/fixtures/driver/slice_trace_main.l1`
  - `l1/compiler/tests/c_emitter_test.l0`, `l1/compiler/tests/signatures_test.l0`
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

The severity was High because valid combinations of slices, arrays and function pointers passed analysis but yielded
declarations a C99 compiler rejected. Replacing the callback or changing the storage type would alter the program's API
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
it by value. Separate reductions confirmed each failure. The nested descriptor for `int[][]` also used `__deaWi` too
early.

To reproduce from `l1/`, rebuild with `L1_BOOTSTRAP_L0C` set to the absolute path of a fresh L0 Stage 2 compiler and
select a supported GCC or capability-verified Clang as `L1_CC`.

```sh
out=$(mktemp -d)
fixtures=compiler/tests/fixtures/typing
./build/dea/bin/l1c --check -Rp "$fixtures" slice_lifetime_ok
./build/dea/bin/l1c --gen -Rp "$fixtures" -o "$out/slices.c" slice_lifetime_ok
"$L1_CC" -std=c99 -I compiler/shared/runtime/include -c "$out/slices.c" -o "$out/slices.o"
```

## Cause and scope

The [l1/work/plans/bug-fixes/closed/2026-10-29-borrowed-slice-escape-noref.md][slice-escape] plan explicitly recorded
this as an analysis-only positive with a separate C ordering failure. The
[work/plans/bug-fixes/closed/2026-11-11-shared-array-field-wrapper-ordering-noref.md][array-fields] repair emitted
array-related wrappers before aggregate fields and enum payloads. Its scope excluded general callable and slice ordering
and left the pointer-to-array self-reference open.

Collection already found the missing types. Separate wrapper passes ran too late for callable fields and array elements,
and neither the callable nor the descriptor pass followed every signature or element dependency. Conversely, the field
pass tried to complete `Node[1]` while `Node` was incomplete for `struct Node { next: Node[1]*; }`.

## Resolution

- Collect synthesized types by C name for the selected module, including imported signatures and visible layouts,
  aliases, body annotations, expressions, intrinsics and variadic packs.
- Retain the nominal topological sort. Both the sort and wrapper traversal follow arrays and non-niche optionals to the
  nominal value stored inside them. Emit field and payload dependencies before opening their containing type.
- Forward declare a wrapper that embeds a nominal value when a pointer, slice data pointer or callable signature needs
  only its name. Complete the tagged struct before its first storage use or in the sorted final traversal. Optional
  wrappers containing nominal values have stable tags across translation units. Track forward, visiting and emitted
  states separately.
- Preserve C names, guards, field layouts, flattened dimensions, nullable niches, interface identities and ARC behavior.
  No language, diagnostic or lifetime rule changed.

## Verification

On Intel macOS, `gmake -o venv install-dev-stage2` in `l0/` rebuilt the bootstrap compiler. In `l1/` its absolute path
was supplied as `L1_BOOTSTRAP_L0C`. The L1 build verified 37 bundled interfaces. Bootstrap and runtime used Apple Clang
17.0.0 at `/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin/clang`, checked with
`--no-default-config`. Target checks also used MacPorts GCC 15.3.0 at `/opt/local/bin/gcc-mp-15`. The host flags
included `-isysroot` with the SDK reported by `xcrun --show-sdk-path`.

- Both compilers accepted all 37 top-level `typing/*ok.l1` fixtures as C99 objects, both isolated reductions, the
  recursive pointers and the imported callback provider and consumer. Repeated generation of the ordering cases was
  byte-identical. Both compilers also built and ran the consumer against a separately compiled provider.
- The 37 positive typing fixtures and four driver fixtures produced byte-identical interfaces with the pre-fix and
  corrected compilers.
- `l1c_compile_only_test.py` passed with both compilers. The unchanged `slice_lifetime_ok`, `composite_order_main` and
  `fixed_array_field_main` passed direct C compilation, `--compile --keep-c` byte comparisons, linking and execution.
  The first two and both modules of the imported callback example matched `--build --keep-c` output.
- The focused normal suites passed for the backend, C emitter, wrapper emitter, signatures, slice lifetimes and slice
  traces. Invalid slice escapes retained `TYP-0818` and by-value cycles retained `SIG-0040`.
- Traced target programs passed with both compilers. The trace checker reported no errors or warnings for
  `fixed_array_field_main` or `slice_trace_main`, including indirect calls on slices of ARC-managed strings.
- `gmake test-compiler-trace` with
  `backend_test c_emitter_test wrapper_emitter_test slice_lifetimes_test slice_trace_test` reported zero leaked objects
  and strings in all five suites. All four examples passed `gmake check-examples`.
- `l1c_generated_c_identity_test.py`, `l1c_build_run_multi_cu_test.py`, `interface_fingerprint_runtime_test.py` and
  `l1c_arc_trace_regression_test.py` passed.

## Separate interface finding

For `type Op = func(int) -> int;` and `type Pair = Op[2];`, the pre-fix and corrected compilers both emit
`type Pair = func(int) -> int[2];` in the exported interface. Re-reading it changes the signature and fails `--compile`
with `SIG-0282`. This interface serialization issue is independent of C declaration order. The corresponding private
array of callbacks compiled and ran with both C compilers.

[array-fields]: ../../../../../work/plans/bug-fixes/closed/2026-11-11-shared-array-field-wrapper-ordering-noref.md
[backend]: ../../../../docs/reference/c-backend-design.md
[callables]: ../../../../docs/decisions/0007-function-pointer-types.md
[slice-escape]: 2026-10-29-borrowed-slice-escape-noref.md
