# Refactor Plan

## Unchecked pointer access and assignment in L0 and L1

- Date: 2026-12-29
- Status: Draft
- Title: Eliminate unchecked pointer access calls and aggregate initialization of pending accesses in L0 and L1
- Kind: Refactor
- Priority: Medium
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: TinyCC disassembly of L1 indexed stores and L0 string replacement with `--unchecked`.
- Porting rule: Both L0 stages share one runtime header. Apply the same unchecked operations in L1 with its own integer
  types, slice handling and runtime delivery. Keep the two levels independently buildable.
- Target status:
  - L0 Stage 1: Pending
  - L0 Stage 2: Pending
  - L1 canonical compiler: Pending
- Subsystem: C runtime headers, pointer access, assignment selection and ARC replacement
- Modules:
  - `l0/compiler/shared/runtime/l0_runtime.h`
  - `l1/compiler/shared/runtime/include/dea_rt.h`
- Test modules:
  - `l0/compiler/stage1_py/tests/backend/test_runtime_pointer_validation.py`,
    `l0/compiler/stage1_py/tests/backend/test_codegen_lvalue_caching.py`
  - `l0/compiler/stage2_l0/tests/backend_test.l0`, `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`
  - `l0/tests/fixtures/evaluation_order/main.l0`, `l0/tests/fixtures/assignment_ownership/main.l0`
  - `l1/compiler/tests/runtime_pointer_validation_test.py`, `l1/compiler/tests/backend_test.l0`,
    `l1/compiler/tests/l1c_build_run_multi_cu_test.py`, `l1/compiler/tests/runtime_symbol_manifest_test.py`
  - `l1/compiler/tests/fixtures/typing/typing_index_ok.l1`, `l1/compiler/tests/fixtures/native/runtime_checks.l1`,
    `l1/compiler/tests/fixtures/evaluation_order/main.l1`, `l1/compiler/tests/fixtures/assignment_ownership/main.l1`
- Related:
  - [docs/decisions/0010-checked-runtime-pointer-access-validation.md][checks]
  - [work/plans/bug-fixes/closed/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md][assignment]
  - [l0/docs/reference/c-backend-design.md][backend-l0], [l1/docs/reference/c-backend-design.md][backend-l1]
- Repro: Generate `typing_index_ok` with `--unchecked --gen` and inspect TinyCC's `write_value` at `-O0` and `-O2`.

## Summary

Keep the generated C unchanged. In unchecked builds, use C99 macros to compute addresses and save the selected
destination in a single local pointer. TinyCC currently emits calls even for empty `static inline` helpers. On the
measured L1 integer store the prototype removed every call and reduced the caller from 275 to 89 bytes. Medium priority
reflects a measurable code generation improvement on a supported compiler without a release dependency.

## ADR Impact

- Decision: Specialize unchecked pointer access in the runtime headers while preserving the generated C interface.
  - Scope: Shared
  - Disposition: Covered by ADR
  - ADR: `docs/decisions/0010-checked-runtime-pointer-access-validation.md`
  - Rationale: The existing decision places the opt-out behind runtime defines and keeps the emitted operations common
    across modes. The private representation of a saved address can change within that boundary.

## TinyCC measurements

The in-memory experiment used `/usr/local/bin/tcc` 0.9.28rc (2026-02-07) on x86-64 macOS and the LLVM 19.1.7
disassembler. L1 `write_value` stores an integer through a raw pointer with a variable index. The measured callers had
the same instruction sequences at `-O0` and `-O2`. Counts cover each complete caller, including its prologue and
epilogue. Frame bytes are the fixed stack reservation. Calls count direct call instructions in the caller. These figures
describe code generation and do not establish a timing improvement.

| Caller           | Runtime or control              | Code bytes | Instructions | Calls | Frame bytes |
| ---------------- | ------------------------------- | ---------: | -----------: | ----: | ----------: |
| L1 `write_value` | Current unchecked helpers       |        275 |           75 |     4 |          80 |
| L1 `write_value` | Macros, existing 24-byte record |        119 |           34 |     1 |          80 |
| L1 `write_value` | Macros, single-pointer struct   |        119 |           34 |     1 |          64 |
| L1 `write_value` | Macros, scalar pointer          |         89 |           27 |     0 |          64 |
| L1 control       | C with explicit temporaries     |         75 |           23 |     0 |          64 |
| L1 control       | Direct C store                  |         47 |           15 |     0 |          32 |
| L0 `later`       | Current unchecked helpers       |        730 |          184 |    10 |         176 |
| L0 `later`       | Macros, existing 24-byte record |        566 |          142 |     7 |         176 |
| L0 `later`       | Macros, single-pointer struct   |        551 |          142 |     7 |         160 |
| L0 `later`       | Macros, scalar pointer          |        521 |          135 |     6 |         160 |

The L1 caller invokes `memset`, capture, selection and resumption. Capture calls the indexed address helper and
`_rt_save_access`. The caller and five access helpers total 171 instructions, excluding `memset` and linkage stubs. Even
an eight-byte struct initialized with `{0}` caused a `memset` call. A scalar pointer kept the same initializer and
compiled to a zero store. The 16-byte static site type stayed unchanged for these measurements.

Both L0 stages gave the same counts for `later`. This function concatenates strings, replaces the current string and
returns an optional integer. Its remaining calls include string operations and aggregate initialization. Check which
object each `memset` initializes when looking for a regression in the pending access.

The original and scalar variants passed isolated TinyCC probes for L0 string replacement and L1 indexed stores,
including an in-bounds negative offset. A separate C probe changed the base and index during RHS evaluation and
exercised a skipped store. Apple Clang 17 (`/usr/bin/clang`) accepted the probes in C99 syntax checks. The production
regression suite remains part of implementation.

### Reproduction

Before editing either header, save independent copies of each level's runtime include tree and the generated C. Use the
same input for each header variant. Record the compiler versions and host architecture.

```sh
# From l0/
./scripts/l0c --unchecked --gen -Rp tests/fixtures/assignment_ownership main
./build/dea/bin/l0c-stage2 --unchecked --gen -Rp tests/fixtures/assignment_ownership main

# From l1/
./build/dea/bin/l1c --unchecked --gen -Rp compiler/tests/fixtures/typing typing_index_ok
```

1. Retain the generated prelude and the complete `later` or `write_value` definition. Supply the matching runtime
   headers from `l0/compiler/shared/runtime/` or `l1/compiler/shared/runtime/include/`. Keep the fixture body fixed.
2. Compare the original headers with the macro variants. For the two struct controls, store the address in the existing
   `uintptr_t offset` field or in a sole `void *` field. Use the same scalar index arithmetic in all variants.
3. For the L1 controls use the same three parameters. One C function copies the base and index, selects the element
   address, copies the value and stores through that address. The other performs a direct indexed store.
4. Append an empty marker function immediately after the caller and a `main` that prints the code bytes between their
   addresses. Feed the translation unit to `tcc -O0 -run -` and `tcc -O2 -run -` with the matching include directory. On
   this host TinyCC places the functions consecutively. Verify their order and boundaries before decoding. Count calls
   and inspect their targets, distinguishing the pending initializer from unrelated calls. Keep the comparison
   reproducible and platform-specific counts informational.

## Implementation phases

### 1. Preserve the generated interface

Capture the preprocessed and unpreprocessed fixtures separately. Keep every generated declaration, argument and
statement in place, including the `{0}` initializer, typed temporaries and source locations. Select the macros only
under `L0_RT_UNCHECKED` or `DEA_RT_UNCHECKED`. Keep the existing definitions for full, basic and traced builds.

Use the following unchecked representation and operations in both headers.

```c
typedef void *_rt_pending_access;

// Save the address before evaluating the RHS.
#define _rt_select_slot(access, slot, ...) ((void)(*(access) = (void *)(slot)))

// Recover that same address after a successful RHS.
#define _rt_resume_slot(access, ...) (*(access))
```

### 2. Specialize the remaining access operations

- Have `_rt_check_ptr_site` return the input pointer and `_rt_capture_ptr_site` use the same expansion. Handle
  `_rt_check_index_ptr_site` and `_rt_capture_index_ptr_site` together. Preserve the existing conversion to the level's
  signed 32-bit integer, signed 64-bit multiplication by element size and addition in `uintptr_t`. Exercise a negative
  offset from an interior pointer that stays inside its allocation.
- Remove tracking work from `_rt_save_access`, `_rt_confirm_access` and L1 `_rt_watch_base`. Audit generated and
  handwritten runtime call sites before discarding arguments. Only discard side-effect-free metadata. Evaluate the
  pointer, index, stride and selected address exactly once. Parenthesize macro arguments and complete expressions. Use
  an unevaluated reference such as `(void)sizeof(site)` for otherwise unused site addresses.
- Keep the existing static `_rt_ptr_site` declarations and layout for the first implementation. A one-byte placeholder
  gave the same caller counts in a separate probe. Changing the site layout is independent of eliminating the calls.
- Preserve L0's public `dea_rt.h` boundary and L1's exported symbols, archive selection and TinyCC object selection.
  Rebuild dependent runtime objects and generated modules against the matching headers.

### 3. Add regression tests

Keep tests in the owning level. Run common cases through L0 Stage 1, L0 Stage 2 and canonical L1.

- **Generated C.** Compare each compiler's output against its own baseline for the same fixture, flags and paths. Check
  the helper calls and sequencing before preprocessing. Compare the assignment bodies across full, basic and unchecked
  builds separately from the mode defines in the prelude.
- **Unchecked expansion.** Compile a C99 probe with the generated declarations and helper signatures. Assign the pending
  value directly to a `void *` after selection and compare it with the original and resumed addresses. This catches a
  one-field struct even when it has pointer size. Inspect the preprocessed probe body for residual access calls.
  Exercise reads as well as writes, including a field store that uses a plain address without a pending record.
- **Single evaluation.** Use counters to check base, index and RHS order. Redirect the base or change the index in the
  RHS. Only the initially selected live slot receives the result. Repeat with recursion at the same site.
- **ARC and propagation.** Cover borrowed self-assignment and an inner write replacing A with B before returning C. The
  outer store releases B once and installs C. On absence, preserve B and skip the outer release and store. Verify
  cleanup on both exits.
- **L1 indexing.** Exercise fixed arrays, nested rows, slice descriptor replacement, raw pointers and effectful indexes.
  Propagation from the index skips the RHS. Test bounds and wide offset conversion failures in isolated processes.
  Assert the expected failure and absence of RHS effects even in unchecked mode.
- **Mode isolation.** Run valid stores in full, basic and unchecked modes. Run invalid lifetime cases only in checked
  modes that guarantee detection. Preserve checked error locations and use separate traced runs to check ARC balance.
- **Integration.** Exercise L0's direct runtime define and L1's unchecked archive and TinyCC objects. Check normal and
  multi-unit builds, C99 warnings and the L1 runtime symbol manifest.

## Non-goals

Leave compiler lowering, remaining temporaries, public APIs, language semantics, diagnostics, flags and mode defaults
unchanged. Exclude L2 implementation and validation. No timing target or exact instruction count belongs in portable CI.

## Verification criteria

- The unchecked L1 integer store has no access helper calls or pending `memset` on the measured TinyCC target. The L0
  string store eliminates the same operations while preserving required ARC work. Repeat at both optimization levels.
  Compare generated C and functional results with supported GCC and Clang, including builds without optimization.
- Run the focused suites below and the level-local extended gates. Set `L0_CC`, `L1_CC` and `L1_RUNTIME_CC` explicitly
  for the selected GCC or Clang toolchain. Exercise TinyCC separately where available.
- Update [l0/docs/reference/c-backend-design.md][backend-l0] and [l1/docs/reference/c-backend-design.md][backend-l1]
  during implementation. Explain the scalar address, the retained temporaries and the difference between emitted and
  preprocessed C. Check C documentation with `python3 scripts/check_c_docs.py` from the repository root.
- At closure, link the closed plan from [docs/decisions/0010-checked-runtime-pointer-access-validation.md][checks].

```sh
# From l0/
make test-stage1
make test-stage2 TESTS="backend_test l0c_build_run_test l0c_stage2_arc_trace_regression_test"
make test-native-fixtures FIXTURE=runtime_checks
make test-extended

# From l1/
make test-compiler TESTS="backend_test runtime_pointer_validation_test runtime_symbol_manifest_test"
make test-compiler TESTS="l1c_build_run_multi_cu_test l1c_arc_trace_regression_test"
make test-native-fixtures FIXTURE=runtime_checks
make test-native-fixtures FULL=1 FIXTURE=typing_conversions_ok
make test-extended
```

[assignment]: ../bug-fixes/closed/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md
[backend-l0]: ../../../l0/docs/reference/c-backend-design.md
[backend-l1]: ../../../l1/docs/reference/c-backend-design.md
[checks]: ../../../docs/decisions/0010-checked-runtime-pointer-access-validation.md
