# Bug Fix Plan

## Emit value-preserving C99 integer literals

- Date: 2026-12-15
- Status: Draft
- Title: Preserve L1 bigint values and destination types in generated C99 expressions and case labels
- Kind: Bug Fix
- Severity: Critical
- Subsystem: Integer literal rendering, contextual typing and case lowering
- Modules:
  - `l1/compiler/src/util/numbers.l0`, `l1/compiler/src/c_emitter/expr.l0`
  - `l1/compiler/src/backend/expr.l0`, `l1/compiler/src/backend/lower.l0`
- Test modules:
  - `l1/compiler/tests/fixtures/typing/typing_large_int_ok.l1`
  - `l1/compiler/tests/fixtures/typing/typing_large_int_literal_overflow.l1`
  - `l1/compiler/tests/expr_types_test.l0`, `l1/compiler/tests/c_emitter_test.l0`
  - `l1/compiler/tests/integer_boundary_runtime_test.py`, `l1/compiler/tests/l1c_compile_only_test.py`
- Related:
  - [l1/docs/decisions/0004-wide-integer-types.md][wide-integers]
  - [l1/docs/reference/design-decisions.md][design]
  - [l1/work/plans/features/closed/2026-04-13-l1-uint-long-ulong-bigint-builtins-noref.md][bigints]
- Repro: Generate C for `typing_large_int_ok` and compile the translation unit as C99.

## Summary

The severity is Critical because C can silently interpret an accepted decimal integer as a different value when the
emitted digits also form an octal constant. Other spellings already prevent native compilation. A check-only regression
cannot detect either problem.

## ADR Impact

- Decision: Render each contextual wide integer as an equivalent typed C literal or limit macro.
  - Scope: L1
  - Disposition: Covered by ADR
  - ADR: `l1/docs/decisions/0004-wide-integer-types.md`
  - Rationale: The existing decision requires faithful reconstruction from the stored digits and base. Correcting C
    spelling preserves the integer model and representation.

## Review evidence and reproduction

The local review used a preexisting development `l1c` and Apple Clang 17. The positive fixture passed `--check`. Clang
rejected `0004294967295U`, which contains invalid octal digits, and `0o1777777777777777777777ULL`, including the octal
`case` occurrence. L1's `0o` prefix is invalid in C99.

Separately, Apple Clang interpreted the C token `03000000000U` as `402653184` instead of decimal `3000000000`. Only that
C interpretation was verified. Whether a complete L1 program silently produces the wrong value for this example remains
to be demonstrated.

From `l1/` rebuild with `L1_BOOTSTRAP_L0C` set to the absolute path of a fresh L0 Stage 2 compiler. Record the selected
GCC or capability-verified Clang path and version. With `L1_CC` set to that executable, use a fresh temporary directory
and the same required host flags as the compile-only suite.

```sh
out=$(mktemp -d)
fixtures=compiler/tests/fixtures/typing
./build/dea/bin/l1c --check -Rp "$fixtures" typing_large_int_ok
./build/dea/bin/l1c --gen -Rp "$fixtures" -o "$out/literals.c" typing_large_int_ok
"$L1_CC" -std=c99 -I compiler/shared/runtime/include -c "$out/literals.c" -o "$out/literals.o"
```

## Scope and approach

1. Trace `be_emit_typed_bigint_expr`, static initializers, folded constants and `be_emit_case_literal` through the typed
   and fallback renderers. `cem_emit_bigint_literal` converts binary to hex but otherwise uses `bigint_to_string`, a
   display helper that preserves leading zeros and restores source prefixes. Check whether each fallback has the
   contextual type it needs.
2. Keep source spelling for diagnostics. Normalize decimal digits with `bigint_to_canonical_decimal` and use a C99-safe
   representation for octal, such as a single C octal prefix on significant digits. Preserve valid hex and binary-to-hex
   emission. Check conversion failure explicitly. Never parse the magnitude through the bootstrap compiler's `int`.
3. Apply sign and destination suffixes (`U`, `LL`, `ULL`) once. `cem_is_long_min_bigint` currently matches exact digit
   strings. Recognize the signed minimum by value even with padding and emit `INT64_MIN` without forming an out-of-range
   positive signed literal. Preserve `INT32_MIN` handling. Check negative, parenthesized and nullable contexts.
4. Clarify the role of display versus C rendering in the numeric reference during implementation. Preserve literal
   syntax, range rules, semantic payloads, interface serialization and ABI. Keep `TYP-0700` for out-of-range constants.
   No new diagnostic code is needed.

## Verification criteria

- Make the complete positive fixture pass direct C99 compilation and `--compile --keep-c`. Compare retained and
  standalone C for matching options. The fixture lacks `main`, so use a separate executable probe for runtime values.
- Check `let n: uint = 03000000000;` against an independently spelled `0xb2d05e00` and verify a matching `case` branch.
  Exercise all four bases with redundant zeros, decimal spellings containing 8 or 9 after a leading zero, signed minima
  and neighboring values, and `uint`, `long` and `ulong` maxima. Check both numeric results and branch selection.
- Cover locals, top-level constants, optionals, argument and payload conversions and `case` labels. Verify the negative
  fixtures still reject overflow before C emission. Run the listed suites and compile and execute the probes with
  supported GCC and Clang, recording actual toolchains and results.

[bigints]: ../features/closed/2026-04-13-l1-uint-long-ulong-bigint-builtins-noref.md
[design]: ../../../docs/reference/design-decisions.md
[wide-integers]: ../../../docs/decisions/0004-wide-integer-types.md
