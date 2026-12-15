# Bug Fix Plan

## Emit value-preserving C99 integer literals

- Date: 2026-12-15
- Status: Completed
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
  - `l1/compiler/tests/fixtures/integer_boundary/wide_literals.l1`
  - `l1/compiler/tests/backend_test.l0`, `l1/compiler/tests/integer_boundary_runtime_test.py`,
    `l1/compiler/tests/l1c_compile_only_test.py`
- Related:
  - [l1/docs/decisions/0004-wide-integer-types.md][wide-integers]
  - [l1/docs/reference/design-decisions.md][design]
  - [l1/work/plans/features/closed/2026-04-13-l1-uint-long-ulong-bigint-builtins-noref.md][bigints]
- Repro: Generate C for `typing_large_int_ok` and compile the translation unit as C99.

## Summary

The severity is Critical because C could silently interpret an accepted decimal integer as a different value when the
emitted digits also form an octal constant. Other spellings prevented native compilation. A check-only regression cannot
detect either problem.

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

Separately, Apple Clang interpreted the C token `03000000000U` as `402653184` instead of decimal `3000000000`. A fresh
pre-fix compiler emitted this token for both a local and a `case` comparison. A complete L1 program built with either
Apple Clang 17 or GCC 15 returned 1 because `let n: uint = 03000000000;` compared unequal to `0xb2d05e00`. Both
compilers also rejected the positive fixture's padded decimal. Clang rejected the octal prefix.

To reproduce from `l1/`, use a fresh compiler, set `L1_CC` to the host C compiler and supply any required host flags.

```sh
out=$(mktemp -d)
fixtures=compiler/tests/fixtures/typing
./build/dea/bin/l1c --check -Rp "$fixtures" typing_large_int_ok
./build/dea/bin/l1c --gen -Rp "$fixtures" -o "$out/literals.c" typing_large_int_ok
"$L1_CC" -std=c99 -I compiler/shared/runtime/include -c "$out/literals.c" -o "$out/literals.o"
```

## Implementation

- `bigint_to_string` preserves Dea spelling for diagnostics. The C emitter uses `bigint_to_canonical_decimal` for
  decimal payloads and checks for conversion failure. It uses significant digits for octal and hexadecimal and groups
  binary digits into hexadecimal nibbles. No path converts a wide magnitude through the bootstrap compiler's `int`.
- For negative values the emitter compares the significant digits with the destination's lower bound in the original
  base. This selects `INT32_MIN` or `INT64_MIN` even with padding. Other literals retain their sign and receive the
  destination suffix once.
- `case` lowering supplies the scrutinee type as a fallback. Static initializers now inject integer values into optional
  wrappers even when the payload already has the destination type. Previously a literal or a copied constant could
  initialize a C wrapper with a bare scalar. Dynamic injection, range checks, interface serialization and ABI remain
  unchanged.

## Verification

On Intel macOS, `gmake install-dev-stage2` in `l0/` built the bootstrap compiler. In `l1/`, `gmake build runtime` with
`L1_BOOTSTRAP_L0C` set to the absolute Stage 2 path rebuilt L1 and verified 37 bundled interfaces. The selected compiler
for bootstrap and runtime checks was Apple Clang 17.0.0 at
`/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin/clang`, verified with
`--no-default-config`. Target checks also used MacPorts GCC 15.3.0 at `/opt/local/bin/gcc-mp-15`.

- `gmake test-compiler TESTS="c_emitter_test expr_types_test backend_test"` passed all three suites.
- `gmake test-compiler TESTS="l1c_compile_only_test.py"` verified direct C99 compilation and byte-identical `--gen` and
  `--compile --keep-c` output for `typing_large_int_ok` and `wide_literals` with both host compilers. The latter also
  linked and ran.
- Both C compilers passed the original decimal comparison and the executable fixture at `-O0` and `-O2`. A separate
  native caller checked 44 padded literals across four bases, including the signed 64-bit minimum and its neighbor,
  against independently specified values. Each check covered storage, a matching arm and a nonmatching control.
- `--check` and `--gen` both rejected the overflow fixture with eight `TYP-0700` errors and no C output. Four padded
  out-of-range values retained their source spellings in diagnostics. The missing-context and invalid-context
  diagnostics were unchanged.
- `gmake test-compiler TESTS="integer_boundary_runtime_test.py interface_test nullable_numeric_widening_test.py"`
  passed. `gmake check-examples` passed all four examples.
  `gmake test-compiler-trace TESTS="c_emitter_test backend_test"` found no object or string leaks.

[bigints]: ../../features/closed/2026-04-13-l1-uint-long-ulong-bigint-builtins-noref.md
[design]: ../../../../docs/reference/design-decisions.md
[wide-integers]: ../../../../docs/decisions/0004-wide-integer-types.md
