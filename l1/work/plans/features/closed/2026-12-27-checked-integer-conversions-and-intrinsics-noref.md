# Feature Plan

## Checked floating-point casts and integer conversion intrinsics

- Date: 2026-12-27
- Status: Completed
- Language contract: Accepted on 2026-12-27.
- Title: Check L1 `float` and `double` casts to every integer type and add `dea::fits`, `dea::try_cast` and
  `dea::saturate`
- Kind: Feature
- Priority: High
- Subsystem: Numeric conversions, constant evaluation, module interfaces, virtual prelude, C backend and runtime
- Modules:
  - `l1/compiler/src/ast.l0`, `l1/compiler/src/types.l0`, `l1/compiler/src/dea_prelude.l0`,
    `l1/compiler/src/expr_types/` and `l1/compiler/src/backend/`
  - `l1/compiler/src/util/real.l0`, `l1/compiler/src/type_resolve/` and `l1/compiler/src/interface_projection.l0`
  - `l1/compiler/src/c_emitter/` and `l1/compiler/shared/runtime/`
- Related:
  - [work/plans/features/2026-12-17-shared-language-safety-model-noref.md][safety]
  - [l1/work/initiatives/0011-l1-stabilization.md][stabilization]
  - [l1/docs/reference/design-decisions.md][design]
  - [l1/docs/specs/compiler/module-interface-format.md][interfaces]
  - [docs/specs/compiler/diagnostic-code-catalog.md][catalog]

## Summary

L1 now checks real-to-integer casts before converting in C. Three virtual prelude intrinsics let callers test
representability, request a nullable result or clamp to an integer range. The compiler preserves real precision through
constant evaluation and module interfaces and restores narrow unsigned widths after C promotions. The intrinsics remain
outside the L1 stabilization gate. L0 and L2 are unchanged.

## Review follow-up

- Array and slice accesses check the full integer value before narrowing. Reads and writes use a single captured index,
  even if the right-hand side changes the variable that supplied it. Slice ranges check start and count before pointer
  arithmetic. Raw pointer offsets must fit the runtime's signed `int` in every mode.
- Integer `case` arms use their exact value for reachability and duplicate detection. An out-of-range named `ulong`
  produces `TYP-0111` against `long` and cannot become an overflowing C literal. Equivalent decimal, binary, octal and
  hexadecimal arms produce `TYP-0108`.
- Signed negation and complement retain the operand width. Negating the minimum `tiny` or `short` prevents folding even
  inside a wider comparison. A `const` reports `SIG-0200` and a module `let` retains the runtime overflow check.
- Folded real initializers construct a present optional with the correct payload precision, including when no widening
  is required.
- The conversion intrinsics and `sizeof` reject nested symbol paths with `TYP-0158`. A struct name or transparent alias
  can construct a value. Calling a struct value produces `TYP-0180` even when it shadows a prelude name.
- Mixed-precision `case` comparisons preserve a named arm's precision. With a `float` scrutinee of `16777216.0f`, the
  `double` value `16777217.0` misses whether supplied directly or through a constant.
- Static struct and variant constructors use the type checker's label mapping for startup classification, field
  conversions and interface projection. Dynamic calls still evaluate the original argument list in written order.
- Equality and ordering use exact values for compatible typed integers, including wide unsigned unary results. Checked
  unsigned addition and subtraction retain the high bit and reject overflow or underflow.
- Type checking, constant folding and C lowering share integer promotions. For `uint` operands `1` and `0`, negating
  their sum yields `4294967295` and complementing it yields `4294967294` before widening to `long`.

## ADR Impact

- Decision: Check array indexes at their resolved integer width and use the same value for the access.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0011-fixed-size-array-policy.md`
  - Rationale: Capturing an index must preserve the bounds check and the original diagnostic value.
- Decision: Check slice indexes, starts and counts before narrowing to the descriptor's integer type.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0015-slice-types-and-intrinsics.md`
  - Rationale: Slice ranges and single-element accesses share the same width requirement with different endpoints.
- Decision: Check that a raw pointer offset fits the runtime's signed index parameter in every mode.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0010-unsafe-marker-and-raw-pointer-indexing.md`
  - Rationale: Disabling pointer validation does not change integer conversion rules.
- Decision: Compare integer arms by exact value for reachability and duplicate detection.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0023-case-value-comparability-and-unreachable-arm-policy.md`
  - Rationale: C literal promotions and interface normalization must preserve source dispatch and diagnostics.
- Decision: Preserve the optional tag and payload precision when folding numeric module initializers.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0016-compile-time-constant-value-contexts.md`
  - Rationale: A static initializer and its deferred equivalent must agree on both presence and the stored number.
- Decision: Preserve signed unary widths through constant evaluation, including before widening.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0016-compile-time-constant-value-contexts.md`
  - Rationale: The bootstrap integer range would otherwise hide overflow of narrow signed minima.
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
- Decision: Apply mixed-precision real equality to literal and named `case` arms.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0005-floating-point-semantics.md`
  - Rationale: A comparison against a `float` must preserve the additional precision of a `double` arm.
- Decision: Retain the promoted integer type and compare typed values across the full supported range during folding.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0016-compile-time-constant-value-contexts.md`
  - Rationale: Payload storage in L0 must preserve L1 widths through subsequent operations and interface export.
- Decision: Bind static struct fields and enum payloads by label and export constructor arguments in declaration order.
  - Scope: L1
  - Disposition: Covered by ADR
  - ADR: `l1/docs/decisions/0024-named-call-syntax-completeness-and-evaluation-order.md`
  - Rationale: Each value must receive its own field's conversion regardless of argument order or startup timing.
- Decision: Restore the declared integer width after C promotions and before further conversions.
  - Scope: L1
  - Disposition: Covered by ADR
  - ADR: `l1/docs/decisions/0004-wide-integer-types.md`
  - Rationale: Direct expressions and typed temporaries must observe the same fixed-width integer value.
- Decision: Use one success condition for testing, nullable conversion and saturation to an integer destination.
  - Scope: L1
  - Disposition: New ADR
  - ADR: `l1/docs/decisions/0071-integer-conversion-intrinsics.md`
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

Widening the rounded `float` to `double` preserves `2147483648.0`. This declaration retains the intermediate rounding
step, just like a local expression.

```l1
const d: double = 2147483647.0f as double;
```

For this value, `dea::fits(d, int)` returns `false`, `dea::try_cast(d, int)` returns `null`, `dea::saturate(d, int)`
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

## Implementation

- `_rt_convert_real` classifies NaN and compares against exact binary64 cutoffs. The upper bound is exclusive and equals
  the first power of two outside the range. The lower bound is exclusive at `min(T) - 1`, except for `long` where the
  comparison includes `-2^63`. No representable binary64 value lies between `-2^63 - 1` and `-2^63`. Splitting the upper
  half of the `ulong` range at `2^63` keeps each signed C conversion in range.
- `_rt_convert_signed` and `_rt_convert_unsigned` compare in the original integer domain. Unary negation restores the
  widths of `byte` and `ushort` before widening. Folding also retains the declared width of unsigned negation and
  complement across named constants, including `uint` and `ulong` values beyond the bootstrap compiler's `int` range.
  The backend captures nonliteral indexes once without copying array storage borrowed by a slice.
- `_rt_narrow_float` returns the signed finite maximum below the overflow midpoint and signed infinity from
  `2^128 - 2^103` onward. Generated C and runtime objects independently reject unsupported floating-point modes. The
  helpers need no import or extra math linkage.
- `util.real` uses decimal digits and integer scaling to round at each precision. It retains 800 significant digits and
  a sticky bit, enough to resolve every binary64 halfway case. C and interfaces share the rounded value. Interfaces use
  signed, typed overflow literals for infinities. The grammar and fingerprint algorithm are unchanged.
- Type checking respects shadowing and records a resolved integer target. Only the first operand contributes startup
  dependencies and runtime effects. The compiler registers `TYP-0860` for arity, `TYP-0861` for source type and
  `TYP-0862` for destination type in [docs/specs/compiler/diagnostic-code-catalog.md][catalog]. Existing lookup,
  argument, constant and propagation diagnostics retain their meanings.

The public rules and examples are in [l1/docs/reference/design-decisions.md][design],
[l1/docs/reference/grammar.md][grammar], [l1/docs/reference/c-backend-design.md][backend] and
[l1/docs/specs/compiler/module-interface-format.md][interfaces]. The [l1/docs/roadmap.md][roadmap] and
[work/plans/features/2026-12-17-shared-language-safety-model-noref.md][safety] record scope and evidence.

## Verification

On macOS Intel, `integer_boundary_runtime_test.py` used a Python arbitrary-precision oracle for all 80 pairs per
intrinsic and the 16 checked real casts, with 170 failing cast cases in child processes per mode. It covered both zeros,
subnormals, fractions, NaNs, infinities, finite extrema, neighboring cutoff values and all 64 bits of `ulong`. Default,
basic and unchecked modes passed with the following toolchains.

- `/usr/bin/clang`, Apple Clang 17.0.0, and `/opt/local/bin/gcc-mp-15`, GCC 15.3.0, passed at `-O0` and `-O2`, both
  natively and with undefined behavior and float-cast-overflow sanitizers. Invalid C controls confirmed detection.
- `/usr/local/bin/tcc`, TinyCC 0.9.28rc dated 2026-02-07, passed natively, including non-finite inputs despite the
  compiler's default finite-only macro. Sanitizers were unavailable with TinyCC.
- All three compilers passed the conversion-specific multi-unit checks for source and interface-only imports, replay,
  changed fingerprints, intermediate rounding, signed overflow and underflow, contextual literals and shadowing.
  Separate Clang runtime builds rejected `-ffast-math` and `-ffinite-math-only`.
- Independent interface probes checked 324 exact halfway and adjacent decimal inputs across both real formats, including
  subnormals, and 192 unsigned negation, double negation and complement cases across all four widths. The expected
  values used Python decimal and integer arithmetic. A further 112 checks covered negation and complement of sums across
  all 56 compatible ordered integer type pairs. Another 644 probes verified comparisons, sums and differences on decimal
  and hexadecimal `uint` and `ulong` values. Signed unary checks covered all `tiny` inputs and selected `short`
  boundaries, with 1,054 valid results and six rejected overflows.
- Linux x86_64, macOS ARM and Windows UCRT64 were unavailable locally.

The typing fixtures cover stable assignment indexes, nullable real initialization, callable shadowing and constructor
aliases. The multi-unit tests check signed overflow, integer arm diagnostics and nested type paths through source and
interface-only imports. Clang, GCC and TinyCC each passed 136 executions of the runtime failure fixture. An additional
Clang probe changed an index during evaluation for all eight integer types in all three modes. Array, slice, nested
array and raw pointer stores and slice ranges kept the original index. A second probe verified optional real fields,
array elements, nested tags and negative zero in each mode. Focused backend, expression typing, type resolution and
interface replay tests passed.

From the repository root, `python3 scripts/check_c_docs.py` and `python3 scripts/check_adr_impact.py --all-active`
passed.

L1 `make test-ci` passed on macOS Intel with Apple Clang. All 113 compiler tests passed. All 206 native fixtures matched
expectations, with 78 compilations, 128 expected rejections and 154 executions. The 53 compiler traces and 15 child
trace fixtures reported zero leaked object and string pointers. The four examples, documentation, tooling and
environment checks passed. Productization had 289 passes and 14 native Windows command-shell cases skipped on macOS.

Reproduce the focused and exhaustive validation on the Intel Mac from `l1/` with the following commands.

```sh
export L0_CC=/usr/bin/clang L1_CC=/usr/bin/clang L1_RUNTIME_CC=/usr/bin/clang
export DEA_TEST_MAKE=/opt/local/bin/gmake
make test-compiler TESTS="type_resolve_test signatures_test"
make test-compiler TESTS="interface_test interface_replay_test interface_fingerprint_test"
make test-compiler TESTS="parser_test name_resolver_test expr_types_test backend_test l1c_lib_test"
make test-compiler TESTS="l1c_compile_only_test l1c_toplet_test integer_boundary_runtime_test"
make test-compiler TESTS="l1c_build_run_multi_cu_test runtime_build_config_test"
make test-native-fixtures FIXTURE=typing_conversions_ok
make test-native-fixtures FIXTURE=runtime_checks
make test-compiler-trace TESTS="type_resolve_test interface_test expr_types_test analysis_trace_test"
L0_CFLAGS=-O0 L1_TEST_JOBS=6 L1_TRACE_TEST_JOBS=5 make test-ci
```

For the additional native checks, set `L1_CC` and `L1_RUNTIME_CC` to the same compiler path and repeat the two fixture
commands. Run `L1_CFLAGS=-O0 ../.venv/bin/python compiler/tests/integer_boundary_runtime_test.py` and repeat with `-O2`
for Clang and GCC. Use the native run with TinyCC. The test probes sanitizer capability before running instrumented
cases.

[backend]: ../../../../docs/reference/c-backend-design.md
[catalog]: ../../../../../docs/specs/compiler/diagnostic-code-catalog.md
[design]: ../../../../docs/reference/design-decisions.md
[grammar]: ../../../../docs/reference/grammar.md
[interfaces]: ../../../../docs/specs/compiler/module-interface-format.md
[roadmap]: ../../../../docs/roadmap.md
[safety]: ../../../../../work/plans/features/2026-12-17-shared-language-safety-model-noref.md
[stabilization]: ../../../initiatives/0011-l1-stabilization.md
