# Refactor Plan

## Portable checked arithmetic

- Date: 2026-12-28
- Status: Completed
- Closed: 2026-12-28
- Title: Measure inline arithmetic and portable overflow detection in L0 and L1
- Kind: Refactor
- Priority: Medium
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: Compare checked arithmetic in optimized programs with pointer tracking disabled.
- Porting rule: Preserve each runtime's existing failures, linkage and type selection.
- Target status:
  - L0 Stage 1: Implemented (isolated experiments only)
  - L0 Stage 2: Implemented (isolated experiments only)
  - L1 canonical compiler: Implemented (isolated experiments only)
- Subsystem: Generated C and runtime integer arithmetic
- Modules:
  - `l0/compiler/shared/runtime/l0_runtime.h`
  - `l1/compiler/shared/runtime/include/dea_rt.h`, `l1/compiler/shared/runtime/src/dea_rt_math.c`
- Test modules:
  - `l1/compiler/tests/integer_boundary_runtime_test.py`, `l1/compiler/tests/runtime_symbol_manifest_test.py`
  - `l1/compiler/tests/fixtures/native/runtime_checks.l1`, `l1/compiler/tests/fixtures/typing/typing_conversions_ok.l1`
- Related:
  - `l1/docs/decisions/0027-runtime-archive-and-trace-selection-boundary.md`
  - `l1/docs/decisions/0071-integer-conversion-intrinsics.md`

## Findings

Keep the existing arithmetic guarantees. The measurements support portable builtins in L0 and a combination of visible
helpers and portable builtins in L1. Neither compiler showed a reliable improvement in its own generation time. No
production code, command-line options or defaults changed.

The table gives the percentage reduction in elapsed time relative to the existing implementation on one x86-64 Mac. Each
cell uses the median of 30 paired ratios after two warmup rounds. Generated programs used `--unchecked` and `-O2`. The
two native compiler executables used basic checking and a quarantine of 256 records.

| Workload                  | Variant | Apple Clang 17 | GCC 15.3 |
| ------------------------- | ------- | -------------- | -------- |
| L0 Stage 1 integer parser | Builtin | 45.4%          | 14.9%    |
| L0 Stage 2 integer parser | Builtin | 46.6%          | 14.9%    |
| L1 signed 32-bit parser   | Both    | 39.4%          | 30.1%    |
| L1 unsigned 32-bit parser | Both    | 27.6%          | 27.5%    |
| L1 signed 64-bit parser   | Both    | 36.4%          | 36.1%    |
| L1 unsigned 64-bit parser | Both    | 28.5%          | 22.6%    |
| L1 slice sum              | Both    | 92.5%          | 94.2%    |

Both compilers are written in L0. Their `--gen` results measure the L0 variants. Every 95% interval for compiler elapsed
time included parity. Each build emitted byte-identical C for its level's `hamurabi` example.

All 15 isolated loops improved with both changes. Inlining alone sometimes cost time. For example, Clang's L1 `int`
addition loop took 7.8% longer with the visible C99 body. The combined L1 application's code size fell by 1.8% with
Clang and 0.1% with GCC. Compiling generated L1 `std.text` took about 5% and 18% longer respectively. Those build
estimates use only three samples per variant.

The
[work/plans/refactors/attachments/2026-12-28-shared-checked-arithmetic-measurements.md](../attachments/2026-12-28-shared-checked-arithmetic-measurements.md)
tables include all 15 operations, baselines, intervals, separate effects, input definitions and build measurements.

## Recommendations

- **L0.** Keep the header implementation and use feature detection for each operation. The builtins reduced time for all
  three isolated operations and through both parsers. Adding `inline` to the builtin versions gave no further code
  generation benefit in these tests.
- **L1.** Prefer making the twelve small checked helpers visible together with the builtin path. Adding builtins to
  visible C99 guards cut signed parser time by another 10% to 21%. For both unsigned parsers the incremental intervals
  included parity. Visibility accounted for most of their gains. Retain the C99 path for every operation.
- **Adoption.** Evaluate a private header for generated C with archive wrappers sharing the same definitions. Review
  ADR-0027 and verify installation, cache invalidation, mixed objects, tracing and non-Darwin builds before rollout. The
  local header experiment establishes feasibility. It does not validate an installed profile upgrade.
- **Checking modes.** The slice loop is particularly favorable because the optimizer can prove the increment safe. No
  unchecked arithmetic was timed. The results provide no estimate of the additional benefit of `--unchecked-all`.
  Revisit narrower range proofs if representative workloads still spend material time in checks.

## ADR Impact

- Decision: Measure potential optimizations without adopting a runtime or language change.
  - Scope: N/A
  - Disposition: ADR not warranted
  - ADR: None
  - Rationale: Local experiments leave public headers, runtime guarantees and compiler defaults unchanged.

## Experiment

The local prototypes changed addition, subtraction and multiplication for L0 `int` and L1 `int`, `uint`, `long` and
`ulong`. All four variants kept the same operand types, results, failure messages and pointer modes.

| Variant | L0                                   | L1                                  | Overflow detection          |
| ------- | ------------------------------------ | ----------------------------------- | --------------------------- |
| Base    | Existing static functions            | Separate archive                    | Existing C99 guards         |
| Inline  | Add `inline` to the static functions | Expose typed helpers to generated C | Existing C99 guards         |
| Builtin | Existing static linkage              | Separate archive                    | Available compiler builtins |
| Both    | Static inline                        | Expose typed helpers to generated C | Available compiler builtins |

Each operation tested for `__has_builtin` and then for its own `__builtin_add_overflow`, `__builtin_sub_overflow` or
`__builtin_mul_overflow`. An unknown capability selected the original C99 body. The builtin wrote to a local of the
exact promoted type. Overflow took the original panic path before the result could be used.

In the L1 inline variants an opt-in macro redirected generated calls to distinct `static inline` definitions. Exported
archive functions wrapped those definitions. All other math, including conversions, stayed separately compiled. Each
variant rebuilt the generated library modules and the runtime with matching options. L0 already included its helpers in
the program's translation unit.

## Correctness

- All 96 direct test configurations passed. Python computed the mathematical result for boundary pairs and seeded random
  inputs. A test panic handler captured the failure message. Every operand had a counter. The tests covered both operand
  orders, signed minima, unsigned high bits, underflow, the first overflowing products and negation.
- Default, basic and unchecked builds agreed on Clang, GCC and TinyCC. Preprocessed output confirmed all three builtins
  on Clang and GCC and the generic path on TinyCC. Both optimizing compilers also passed with the generic branch forced.
  Clang and GCC ran the direct tests with undefined behavior instrumentation on the automatic path.
- Both L0 stages generated the expected left-to-right evaluation and panic order in all modes. The L1 conversion
  fixture, 142 runtime probes and integer boundary suite passed for each timed variant and the two TinyCC fallback
  configurations. Clang also passed the full instrumented boundary suite.
- L1 `uint + uint` used `_rt_uadd` and `uint + int` used `_rt_ladd`. For runtime `int` operands, `try_cast(a + b, byte)`
  returned `null` for 255 plus 1. Adding 1 to the maximum `int` panicked before conversion. Corresponding checks covered
  `fits`, `saturate`, `as` and narrow signed negation.
- All 32 Clang and GCC archives matched their normal or traced manifests, including the four conversion exports. C
  callers exercised direct calls and function pointers, with and without opt-in, against all four runtime modes and
  TinyCC raw objects. The fallback header had the current conversions and no inline extension.

## What changed in optimized code

- With both C compilers, the signed multiplication guards in the L1 archive included integer division. The builtin
  variants used multiply and an overflow branch. In the L0 parser the builtins also removed calls to `_rt_imul`. With
  builtins enabled, adding `inline` produced identical L0 arithmetic loop and parser assembly with each compiler.
- In the L1 slice sum, both archive variants kept two calls to `_rt_iadd` and a negative-index guard per iteration.
  Exposing just the arithmetic bodies removed the calls and guard. With both changes the running sum used an `addl` and
  `jno`. Overflow still triggered a panic. A counter below the slice length can safely increment, while adding the
  second element of `[INT_MAX, 1, -1]` must fail.
- The generated L1 parsers used all twelve arithmetic helpers. The unsigned parsers still called the narrowing routines
  after inlining. Exposing every function in the math source would have changed more than arithmetic.
