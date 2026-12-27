# Feature Plan

## Checked floating-point casts and integer conversion intrinsics

- Date: 2026-12-27
- Status: Draft
- Language contract: Accepted on 2026-12-27. Implementation and verification are pending.
- Title: Check L1 `float` and `double` casts to every integer type and add `dea::fits`, `dea::try_cast` and
  `dea::saturate`
- Kind: Feature
- Priority: High
- Subsystem: Numeric conversions, constant evaluation, module interfaces, virtual prelude, C backend and runtime
- Modules:
  - `l1/compiler/src/type_resolve/ref.l0`, `l1/compiler/src/type_resolve/const_value.l0`,
    `l1/compiler/src/type_resolve/const_eval.l0`, `l1/compiler/src/interface_projection.l0`,
    `l1/compiler/src/interface_literal.l0`
  - `l1/compiler/src/dea_prelude.l0`, `l1/compiler/src/parser/expr.l0`, `l1/compiler/src/sem_context.l0`
  - `l1/compiler/src/expr_types/expr.l0`, `l1/compiler/src/expr_types/convert.l0`,
    `l1/compiler/src/expr_types/lookup.l0`
  - `l1/compiler/src/expr_types/state.l0`, `l1/compiler/src/expr_types/startup.l0`, `l1/compiler/src/ast.l0`
  - `l1/compiler/src/backend/lower.l0`, `l1/compiler/src/backend/expr.l0`, `l1/compiler/src/backend/coerce.l0`
  - `l1/compiler/src/c_emitter/expr.l0`, `l1/compiler/src/c_emitter/declarations.l0`, `l1/Makefile`
  - `l1/compiler/shared/runtime/include/dea_rt.h`, `l1/compiler/shared/runtime/src/dea_rt_math.c`
- Test modules:
  - `l1/compiler/tests/type_resolve_test.l0`, `l1/compiler/tests/signatures_test.l0`,
    `l1/compiler/tests/fixtures/typing/typing_const_casts_ok.l1`
  - `l1/compiler/tests/fixtures/typing/typing_float_ok.l1`, `l1/compiler/tests/fixtures/typing/typing_float_err.l1`
  - `l1/compiler/tests/interface_test.l0`, `l1/compiler/tests/interface_replay_test.l0`,
    `l1/compiler/tests/interface_fingerprint_test.l0`, `l1/compiler/tests/l1c_build_run_multi_cu_test.py`
  - `l1/compiler/tests/parser_test.l0`, `l1/compiler/tests/name_resolver_test.l0`,
    `l1/compiler/tests/runtime_build_config_test.py`
  - `l1/compiler/tests/expr_types_test.l0`, `l1/compiler/tests/backend_test.l0`, `l1/compiler/tests/l1c_lib_test.l0`
  - `l1/compiler/tests/l1c_compile_only_test.py`, `l1/compiler/tests/l1c_toplet_test.py`,
    `l1/compiler/tests/analysis_trace_test.l0`
  - `l1/compiler/tests/integer_boundary_runtime_test.py`, `l1/compiler/tests/fixtures/integer_boundary/`
  - `l1/compiler/tests/fixtures/native.toml`, `l1/compiler/tests/fixtures/native/runtime_checks.l1`,
    `l1/compiler/tests/fixtures/native/failures.toml`
- Related:
  - [work/plans/features/2026-12-17-shared-language-safety-model-noref.md][safety]
  - [l1/work/initiatives/0011-l1-stabilization.md][stabilization]
  - [l1/docs/reference/design-decisions.md][design]
  - [l1/docs/specs/compiler/module-interface-format.md][interfaces]
  - [docs/specs/compiler/diagnostic-code-catalog.md][catalog]
- Repro: From `l1/`, run
  `./build/dea/bin/l1c --gen --no-managed-stdlib -Rp compiler/tests/fixtures/driver float_ops_main` and inspect the
  initialization of `back_to_int`.

## Summary

Make every explicit real-to-integer cast either return the truncated integer or panic predictably. Give callers three
ways to handle the same conversion without a conversion panic. They can test whether it succeeds, request a nullable
result or clamp to the destination range.

Priority is High because the backend currently emits `((dea_int)(from_int))` and the driver test requires that spelling.
The fixture uses a safe value, but the same lowering lets NaN, infinities and out-of-range results reach an undefined C
conversion. Repair the existing cast first, then correct real constant folding and narrow integer evaluation so all four
operations see the same source value in every context. This standalone plan addresses the L1 gap in the shared safety
model without adding the new intrinsics to the stabilization gate or changing L0 or L2.

## ADR Impact

- Decision: Check every real-to-integer `as` conversion after truncation toward zero, independently of pointer checks.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0005-floating-point-semantics.md`
  - Rationale: Define the conversion boundary while preserving non-panicking floating arithmetic, including division by
    zero.
- Decision: Use round-to-nearest, ties-to-even when narrowing `double` to `float` and produce signed infinity on
  overflow.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0005-floating-point-semantics.md`
  - Rationale: Real narrowing is non-panicking. Its rounded result determines whether a later integer cast succeeds.
- Decision: Round eligible integer literals directly to the expected real type even when the result is inexact.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0005-floating-point-semantics.md`
  - Rationale: Define rounding within the existing literal exception without adding implicit conversions for variables.
- Decision: Apply the floating-point contract to separately compiled conversion helpers.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0005-floating-point-semantics.md`
  - Rationale: Generated C and runtime objects can use different compiler flags. Both must preserve NaNs and infinities.
- Decision: Round real constants at each source and target precision before serializing the folded value.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0016-compile-time-constant-value-contexts.md`
  - Rationale: Specify how halfway values round and how chained casts retain intermediate rounding in C and interfaces.
- Decision: Restore the declared integer width after C promotions and before further conversions.
  - Scope: L1
  - Disposition: Covered by ADR
  - ADR: `l1/docs/decisions/0004-wide-integer-types.md`
  - Rationale: Direct expressions and typed temporaries must observe the same fixed-width integer value.
- Decision: Use one success condition for testing, nullable conversion and saturation to an integer destination.
  - Scope: L1
  - Disposition: New ADR
  - ADR: `l1/docs/decisions/`
  - Rationale: The treatment of fractions, NaN and overflow and the distinction from nullable casts are lasting API
    choices.
- Decision: Resolve the three intrinsics through the virtual prelude with normal shadowing and qualified access.
  - Scope: L1
  - Disposition: Covered by ADR
  - ADR: `l1/docs/decisions/0002-dea-virtual-prelude-module.md`
  - Rationale: Existing compiler-owned symbols already support these lookup rules.

## Accepted language contract

Apply checked `as T` to both `float` and `double` for every destination below (16 pairs). The three intrinsics also
accept any of the eight integer sources, including identity, widening, narrowing and changes of signedness. This gives
80 source and destination pairs per intrinsic. Resolve visible transparent aliases to their underlying types.

| Width | Signed destination | Unsigned destination |
| ----- | ------------------ | -------------------- |
| 8     | `tiny`             | `byte`               |
| 16    | `short`            | `ushort`             |
| 32    | `int`              | `uint`               |
| 64    | `long`             | `ulong`              |

For a finite real, let `n` be its mathematical value truncated toward zero at the source's actual precision. For an
integer, `n` is the original integer. Conversion succeeds exactly when `n` exists and lies in the inclusive range
`[min(T), max(T)]`. A discarded fractional part is allowed. Both signs of zero convert to zero.

| Expression            | Result type | Success     | Below range or negative infinity | Above range or positive infinity | NaN     |
| --------------------- | ----------- | ----------- | -------------------------------- | -------------------------------- | ------- |
| `x as T`              | `T`         | `n`         | panic                            | panic                            | panic   |
| `dea::fits(x, T)`     | `bool`      | `true`      | `false`                          | `false`                          | `false` |
| `dea::try_cast(x, T)` | `T?`        | present `n` | `null`                           | `null`                           | `null`  |
| `dea::saturate(x, T)` | `T`         | `n`         | `min(T)`                         | `max(T)`                         | `0`     |

For a fixed value `x`, `dea::fits(x, T)` must equal `dea::try_cast(x, T) != null`. Saturate directly to the chosen
width. Preserve existing integer `as` diagnostics for invalid constants and checked runtime behavior for dynamic values.

```l1
let ok: bool = dea::fits(-0.75, byte);          // true
let zero: byte? = dea::try_cast(-0.75, byte);   // present 0
let missing: byte? = dea::try_cast(-1.0, byte); // null
let cap: byte = dea::saturate(300, byte);       // 255
let last: int = 2147483647.75 as int;           // 2147483647 after truncation
```

### Rounding to a real type

Round to the nearest value at each declared real precision, breaking ties toward the even significand. Widening `float`
to `double` is exact. Explicit `double` to `float` narrowing rounds the already evaluated binary64 value to binary32.
**Overflow produces positive or negative infinity with the source sign and never panics.** Preserve signed zeros, the
sign of a result rounded to zero, infinities and NaN classification. A subsequent checked integer cast of either
infinity panics.

An integer literal eligible in a typed `float` or `double` context is valid even when it cannot be represented exactly.
Round the exact integer once, directly to the expected type, using the same nearest, ties-to-even rule. This applies to
annotated initializers, arguments, returns and constructor fields, including parenthesized and negated literals. Keep
existing literal eligibility and bigint rules. Integer variables and mixed integer/real arithmetic still require
explicit conversion.

```l1
let high: float = 1.0e39 as float;   // positive infinity
let low: float = (-1.0e39) as float; // negative infinity
let a: float = 16777217;             // 16777216, tie rounds down
let b: float = 16777219;             // 16777220, tie rounds up
let c: double = 16777217;            // 16777217, exact
```

Real-to-integer conversions truncate the resulting source value toward zero. For example, `a as int` yields `16777216`,
while `c as int` yields `16777217`.

### Source precision at the upper limit of `int`

For the same real value `x`, `dea::fits(x, int)` is true exactly when `x as int` succeeds. The `f` suffix changes the
value before either operation runs. The unsuffixed `double` represents `2147483647` exactly. The nearest `float` values
are `2147483520` and `2147483648`, so the suffixed literal rounds up to `2147483648`, one above the maximum `int`.

```l1
let fits_double: bool = dea::fits(2147483647.0, int); // true
let from_double: int = 2147483647.0 as int;           // 2147483647

let fits_float: bool = dea::fits(2147483647.0f, int); // false
let from_float: int = 2147483647.0f as int;           // panic
```

Widening the rounded `float` to `double` preserves `2147483648.0`. Today L1 folds the following declaration to
`2147483647.0` by removing the suffix. A local expression keeps the rounding step.

```l1
const d: double = 2147483647.0f as double;
```

After the repair, `dea::fits(d, int)` returns `false`, `dea::try_cast(d, int)` returns `null`, `dea::saturate(d, int)`
returns `2147483647` and `d as int` panics. The same results apply to a folded module `let`, a local value and a
constant imported from a compiled interface.

### Compatibility and evaluation

- Keep `x as T?` invalid for real sources and integer targets (`TYP-0230`). For a `double` named `dbl`, use
  `dea::try_cast(dbl, int)` for a fallible conversion. Both `(dbl as int) as int?` and `let n: int? = dbl as int` check
  before wrapping. Preserve existing integer-to-nullable casts and nullable propagation. Require explicit unwrapping of
  optional intrinsic inputs.
- Preserve the existing call grammar. In a nullable-returning function, use `dea::fits((v?), byte)` or
  `dea::fits(get()?, byte)` to propagate an absent input before conversion. In `dea::fits(v?, byte)` the parser reads
  `v?` as a type at the comma. Reject that form and keep `dea::try_cast(x, byte)?` available for propagating conversion
  failure.
- Require exactly two positional arguments with no spread. The first is a non-nullable numeric expression. The second
  names a non-nullable integer type and has no runtime evaluation. Exclude booleans, enums, pointers and real
  destinations. Add no implicit conversions, generic syntax, floating classification functions or exactness predicate.
- Infer the source independently of the destination. `dea::fits(300, byte)` returns `false` without a narrowing error.
  Keep ordinary default literal typing and require a source type for oversized literals such as
  `dea::fits(4294967296 as long, uint)`.
- Evaluate the source once in normal expression order, even when the answer is statically known. Preserve short
  circuiting, cleanup and `?` propagation. A failure while evaluating the source still propagates. Only an evaluated
  checked conversion can panic for its own invalid value, including a real literal outside the target range.
- Keep explicit integer/real cross-casts and the new calls outside the `const` initializer subset. Contextual literal
  typing is distinct from an explicit cast. Preserve integer constant evaluation and repair folding of supported
  real-to-real conversions without adding compile-time floating arithmetic.

## Implementation phases

Use the accepted contract above to set test expectations. Phases 1 to 3 repair existing behavior. Phase 4 adds the
intrinsics separately from the stabilization requirements.

### 1. Guard all existing real-to-integer casts

Use one classification for all four operations. Distinguish success, below range, above range and NaN **before** any C
real-to-integer cast. Retain the distinction between infinities and finite overflow for panic reporting. Materialize the
source at its declared precision, then widen a `float` exactly to `double` for comparisons. Retain the backend's
binary32, binary64 and floating-mode guards.

For a finite input the mathematical test is `min(T) - 1 < x < max(T) + 1`. Implement it with exact binary64 bounds.

- For width `w`, use an exclusive upper bound of `2^(w-1)` for signed and `2^w` for unsigned destinations.
- For unsigned types use `x > -1`. For signed widths through 32 use `x > -2^(w-1) - 1`.
- For `long` use `x >= -2^63`. No binary64 value lies strictly between `-2^63 - 1` and `-2^63`. Never form a bound by
  overflowing the destination type or rounding `max(long)` or `max(ulong)` to `double`.

Route every real-to-integer `EX_CAST` through guarded runtime helpers, including module initializers and nested casts.
Convert only on success and preserve the entire upper half of `ulong`. Use the existing arithmetic panic path with
`non-finite real to <T> cast` for NaN and infinities and `real to <T> cast overflow` for finite failures. Apply it in
default, `--check-basic` and `--unchecked` modes. Audit panic ordering in `expr_has_side_effects`, `be_order_boundary`
and `be_capture_left`. Replace the raw-cast expectation in `l1c_lib_test.l0` and keep the other floating-point
assertions.

Guard the runtime translation unit containing the classifier. The checks in `cem_emit_float_contract_guard` protect
generated C only. The runtime can be compiled independently with `L1_RUNTIME_CC` and `RUNTIME_CFLAGS`. Enforce the same
binary formats, NaN and infinity support and floating-mode restrictions in the helper's own compilation, including
fast-math, finite-only and `/fp:fast` detection. Keep the existing TinyCC handling of `__FINITE_MATH_ONLY__` and verify
its actual behavior. Apply the guard to all runtime variants and preparation paths.

### 2. Apply real rounding at runtime, during folding and across interfaces

Handle both signs of overflow before emitting a C narrowing cast. The largest finite binary32 magnitude is
`2^128 - 2^104`. Magnitudes above that maximum but below the midpoint `2^128 - 2^103` round back to the signed finite
maximum. At or above the midpoint return signed infinity. Classify infinities and NaNs separately. Evaluate the operand
once and use a native cast only where the backend guarantees the required rounding.

Keep the contextual literal path in `etc_check_assign_expr`. Convert an eligible integer to the expected real precision
before widening or further conversion. Carry that value through local and static initializers, argument and return
lowering and constant references. Avoid a new exactness diagnostic.

Replace suffix editing in `tr_real_text_for_target` with a shared, precision-aware conversion used by
`tr_const_eval_cast`, `tr_const_value_for_type` and `tr_const_value_for_decl`. Resolve the literal at its source
precision first. Apply each explicit cast and implicit widening in order, including across named constants. Widen
binary32 exactly. For a narrowing cast, round the already evaluated binary64 value to binary32. Preserve signed zero,
subnormals and any overflow to infinity through subsequent widening. Round finite values to nearest, breaking ties
toward the even significand. Verify agreement with local L1 expressions. Implement the conversion in the L1 compiler
using L0 integer operations on significand digits and exponents, independently of host floating precision and locale.
Bound the work for extreme exponents and retain enough information about discarded digits to distinguish exact ties.

Use the rounded value for static `let` initializers, emitted `const` values and `mi_format_const_value`. Emit finite
values as target-typed decimal literals that round-trip through C and the existing `.l1m` grammar. For folded infinities
emit signed infinity constants in C. Use a canonical decimal overflow spelling with the correct sign and final real type
in `.l1m`. Recover the same infinity on import, even after widening. Keep the interface grammar and fingerprint
algorithm unchanged. Regenerate affected interfaces and fingerprints from the corrected values.

### 3. Preserve integer source width

L1 gives `-b` the type of `b`, but C promotes a `byte` or `ushort` operand to `int`. For `let b: byte = 1`, the current
backend produces `-1` for `(-b) as int` and `255` after storing `-b` in a `byte`. Restore the result type at unary
lowering, as for `~`, so both forms yield `255`. Keep checked signed negation intact.

Evaluate each integer operand once at its declared L1 width before any widening, range test or conversion. Share this
rule between `as` and the intrinsics. Compare in signed or unsigned domains, checking the sign before changing domains.
Preserve all 64 bits of `ulong`. Avoid intermediate floating-point conversions and any premature narrowing to the
destination.

### 4. Resolve and lower the three intrinsics

Register the names in `dea_prelude.l0`. In `etc_infer_call`, check visible locals and parameters before dispatching an
unqualified name to the prelude. A local callback wins and a non-callable local gets an ordinary call error. Honor
module and import shadowing. Keep `dea::` access available. Carry the resolved binding through startup analysis and
`be_emit_call` so all three phases agree.

Check labels, spread and arity before returning from intrinsic dispatch. Reuse the type lookup used by `sizeof` for the
second argument, without its value fallback. Support qualified aliases, enforce visibility and record the resolved type
in `intrinsic_targets`. Visit only the first argument for startup dependencies and runtime effects.

Reuse the real classifier, the normalized integer value and L1 nullable representations for `try_cast`. Cover
single-unit and per-module emission without introducing a `std.real` import, a `sys.real` dependency or additional host
math linkage.

### 5. Diagnostics and documentation

Provisionally reserve `TYP-0860` to `TYP-0879` for numeric conversion intrinsics. Use `TYP-0860` for wrong arity,
`TYP-0861` for an invalid source and `TYP-0862` for a value or unsupported type in the destination position. Point to
the offending argument when possible. Leave the other numbers unassigned. Recheck the live
[docs/specs/compiler/diagnostic-code-catalog.md][catalog], compiler sources and pending reservations at implementation
time. Move the block if occupied and register only the codes used by L1.

Reuse existing lookup and visibility errors, `TYP-0244` for intrinsic references outside calls, `TYP-0760` for labels,
`TYP-0742` for spread such as `dea::fits(1, byte...)` and `TYP-0290` for a type expression in the value position. Retain
`TYP-0700` for invalid constant integer casts, `TYP-0702` for uncontextualized large literals and `SIG-0200` for
nonconstant initializers where applicable. Avoid cascading diagnostics and new parser codes.

Track the standalone plan in [l1/docs/roadmap.md][roadmap] when opened for implementation. Update
[l1/docs/reference/design-decisions.md][design], [l1/docs/reference/grammar.md][grammar] and
[l1/docs/reference/c-backend-design.md][backend] with the contract, examples, rounding rules and runtime build guards.
Document folded real literals in [l1/docs/specs/compiler/module-interface-format.md][interfaces]. Replace the
implementation gaps in [work/plans/features/2026-12-17-shared-language-safety-model-noref.md][safety] with verified
coverage as repairs land. At closure update the ADRs, index, plan links and roadmap.

## Verification and acceptance

1. Generate tests for all 16 checked real casts and all 80 pairs per intrinsic. Use an independent oracle that
   normalizes the source precision, checks finiteness, truncates with Python's arbitrary-precision `int` and compares
   against exact integer limits. Cross-check all four results on success and every failure policy separately.
2. Supply runtime values through the boundary fixture. Cover both zeros, subnormals, fractions on both sides of zero,
   `-2147483648.75`, both infinities, NaNs, largest finite magnitudes and each source format's neighbors around every
   cutoff. Include `2^31`, `2^32`, `-2^63`, `2^63`, `2^64`, `max(ulong)` as an integer and negative-to-unsigned cases.
3. Run the paired `fits` and `as int` examples for `2147483647.0` and `2147483647.0f` as L1 literals. Compare all four
   operations on the widened `float` across local, folded `let`, `const`, source-import and interface-only paths.
   Inspect retained C and the exported `double` literal. Require stable interface replay and a changed fingerprint when
   the public value changes. Cover implicit widening, named constants and chained casts. Compare the real values before
   truncation, including the sign of zero, subnormals and values that underflow to zero or overflow to infinity before
   widening. The halfway cases `16777217.0 as float` and `16777219.0 as float` must produce `16777216` and `16777220`
   respectively. Also check `16777217.0000000001 as float`, which rounds first to binary64 `16777217` and then to
   binary32 `16777216`.
   - Check both signs at the binary32 finite maximum and immediately below, at and above the overflow midpoint using
     binary64 neighbors. Verify the infinity sign after narrowing and widening, including folded and imported constants.
     A narrowing overflow alone must succeed in every mode. A subsequent `as int` must report a non-finite operand.
   - Test contextual `16777217`, `16777219` and their negatives against the expected `float` and `double` values in each
     eligible context. Include `let f: float = 2147483647`, which rounds to `2147483648` so `dea::fits(f, int)` is
     false. Retain rejection tests for uncast integer variables and mixed arithmetic.
4. Compare direct `-b` and a typed temporary for `byte` and `ushort` with inputs zero, one and the type maximum. For
   one, `fits` must succeed at the original width and `as int`, `try_cast` to `int` and `saturate` to `int` must yield
   `255` or `65535` as appropriate. Include a side-effecting operand and verify a single evaluation.
5. Test each name as a local callback, parameter, non-callable local, module function and import alongside its `dea::`
   form. Check qualified aliases, invalid arguments, diagnostic locations, labels, spread, `v?`, `(v?)`, `get()?` and
   `try_cast` result propagation. Exercise present and absent inputs, nullable wrapping, startup reads, cleanup and
   skipped branches.
6. Run panic cases in child processes in all three check modes. Assert arithmetic failure text, termination and panic
   order. Keep the native fixture inventory and expected failures synchronized.
7. Build generated C with normal flags and compile the runtime separately. With a supporting compiler, pass
   `-ffast-math` and `-ffinite-math-only` separately through `RUNTIME_CFLAGS` in isolated builds. Require each to fail
   at the runtime guard. Rebuild with normal flags and run NaN and infinity cases. Verify a program using only the
   conversions links through the normal driver without extra math linkage.
8. Exercise generated C and the runtime at `-O0` and `-O2` with supported Clang and GCC builds. Where available, compile
   and link with `-fsanitize=float-cast-overflow -fno-sanitize-recover=all`. Verify detection with a separate
   deliberately invalid C control and require no sanitizer report on L1 paths. Run the same semantic cases on supported
   TinyCC builds.
9. From `l1/`, run the focused checks below, then `make test-ci`. Record compiler paths, versions, results and any
   unavailable coverage for Linux x86_64, macOS Intel and ARM, and Windows UCRT64. From the repository root run
   `python3 scripts/check_c_docs.py` for the runtime contracts and the required ADR checks.

```sh
make test-compiler TESTS="type_resolve_test signatures_test"
make test-compiler TESTS="interface_test interface_replay_test interface_fingerprint_test"
make test-compiler TESTS="parser_test name_resolver_test expr_types_test backend_test l1c_lib_test"
make test-compiler TESTS="l1c_compile_only_test l1c_toplet_test integer_boundary_runtime_test"
make test-compiler TESTS="l1c_build_run_multi_cu_test runtime_build_config_test"
make test-native-fixtures FIXTURE=runtime_checks
make test-compiler-trace TESTS="type_resolve_test interface_test expr_types_test analysis_trace_test"
```

[backend]: ../../../docs/reference/c-backend-design.md
[catalog]: ../../../../docs/specs/compiler/diagnostic-code-catalog.md
[design]: ../../../docs/reference/design-decisions.md
[grammar]: ../../../docs/reference/grammar.md
[interfaces]: ../../../docs/specs/compiler/module-interface-format.md
[roadmap]: ../../../docs/roadmap.md
[safety]: ../../../../work/plans/features/2026-12-17-shared-language-safety-model-noref.md
[stabilization]: ../../initiatives/0011-l1-stabilization.md
