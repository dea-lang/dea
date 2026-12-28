# Checked arithmetic measurements

The
[work/plans/refactors/closed/2026-12-28-shared-checked-arithmetic-investigation-noref.md](../closed/2026-12-28-shared-checked-arithmetic-investigation-noref.md)
investigation compared four private builds on a single x86-64 Mac running Darwin 24.6.0. All numbers describe this
machine and input set.

## Reading the tables

Base ms is the median time per batch in the unmodified build. Each other cell gives the median of 30 paired elapsed-time
ratios with a 95% bootstrap interval in brackets. A ratio of 0.75 means 25% less elapsed time. An interval that includes
1 leaves the direction uncertain. Intervals describe individual comparisons without a multiple-comparison correction.
Treat small isolated differences as exploratory.

## Reproduction conditions

- Use the L0 and L1 sources with checked L1 conversions and ADR-0071. Select Apple Clang 17.0.0
  (`/usr/bin/clang --no-default-config`) or MacPorts GCC 15.3.0 (`/opt/local/bin/gcc-mp-15`), C99 and `-O2`. Disable LTO
  and fast math. Use TinyCC 0.9.28rc (`/usr/local/bin/tcc`) for correctness only.
- Generate L0 Stage 2 and L1 compiler C with the development L0 Stage 2 compiler, `--gen --check-basic` and
  `-Rp compiler/stage2_l0/src l0c` or `-Rp compiler/src l1c` from the corresponding level. Compile each with its normal
  C support files, L0 header variant and `-D_RT_QUARANTINE_MAX_COUNT=256`. Keep source paths fixed.
- Generate L0 `std.text` through each stage with `--gen --unchecked`. The two outputs were identical. For L1 use
  `--gen --unchecked --no-managed-stdlib -Rp compiler/shared/l1/stdlib` on `examples/slices.l1` and its transitive
  modules including `std.text`. Compile each C unit separately. Rebuild the runtime archives with the matching variant
  and link `libdea_rt_unchecked.a`. Enable redirection in every generated translation unit for the two inline variants.
  Keep calls to the remaining runtime functions external.
- Run two complete warmup rounds and 30 measured rounds. For each round shuffle the pairs of compiler and workload
  driver, then shuffle the four variants independently for each pair with Python `Random(20261228)`. Run one executable
  at a time. Use monotonic wall time and keep every measured round. Resample paired ratios with replacement 10,000 times
  using seed 606 and take the 2.5th and 97.5th percentiles of the medians.

## Inputs and controls

- Each arithmetic loop consumes 1,048,576 pairs by cycling over 4,096 runtime values. Seed an unsigned 64-bit state at
  42 per driver. Advance it by multiplying by 6364136223846793005 and adding 1 modulo 2^64. Use the high 32 bits for
  each draw. Signed operands range from -30,000 to 30,000. Unsigned left operands range from 30,000 to 59,999 and right
  operands from 0 to 29,999. Multiply the left operand by 10,000,003 for 64-bit types. Check a 64-bit unsigned sum of
  results against Python. Time the entire loop, including loads and checksum addition.
- Each parser consumes 32,768 strings from a repeating 16-item corpus. For each type use decimal maximum, maximum plus
  one, minimum, minimum minus one, `00000129`, `-1`, `3159876` and `97826z`. Repeat the first four in hexadecimal, then
  use `00ffE1`, `deadbEEf`, `0` and an empty string. Check every optional result before timing and accumulate the
  returned value or 101 for `null` during timing. Check the final sum.
- The L1 slice batch invokes the generated `sum` 64 times on 65,536 integers in [-200, 200]. Draw values from the same
  generator starting at 42, reduce modulo 401 and subtract 200. Compare with a separately accumulated 64-bit sum. Keep
  initialization, verification and I/O outside the kernels.
- Time the prebuilt compilers from process launch through exit, writing `--gen examples/hamurabi.l0` or
  `--gen --no-managed-stdlib -I <fixed-interface-directory> examples/hamurabi.l1` to a fixed output file. Compare all
  output bytes after each invocation. These measurements cover an L0-written compiler process, including startup and
  output. They say nothing about L1 runtime speed.

## Generated programs and native compilers

### Apple Clang

| Workload         | Base ms | Inline               | Builtin              | Both                 |
| ---------------- | ------- | -------------------- | -------------------- | -------------------- |
| L0 Stage 1 parse | 4.516   | 1.012 [0.999, 1.026] | 0.546 [0.540, 0.553] | 0.558 [0.550, 0.579] |
| L0 Stage 2 parse | 4.603   | 0.990 [0.970, 1.009] | 0.534 [0.527, 0.548] | 0.544 [0.528, 0.552] |
| L1 parse int     | 11.844  | 0.671 [0.642, 0.679] | 0.797 [0.779, 0.808] | 0.606 [0.594, 0.618] |
| L1 parse uint    | 7.853   | 0.721 [0.707, 0.742] | 0.911 [0.885, 0.941] | 0.724 [0.711, 0.738] |
| L1 parse long    | 23.556  | 0.727 [0.713, 0.735] | 0.784 [0.765, 0.810] | 0.636 [0.624, 0.651] |
| L1 parse ulong   | 12.094  | 0.706 [0.697, 0.724] | 0.869 [0.856, 0.886] | 0.715 [0.705, 0.721] |
| L1 slice sum     | 24.968  | 0.306 [0.302, 0.315] | 0.687 [0.669, 0.696] | 0.075 [0.074, 0.077] |
| Stage 2 l0c      | 539.857 | 1.011 [0.985, 1.030] | 1.025 [0.983, 1.055] | 0.996 [0.978, 1.019] |
| Canonical l1c    | 300.624 | 0.996 [0.972, 1.029] | 1.034 [0.979, 1.067] | 1.005 [0.979, 1.032] |

### GCC

| Workload         | Base ms | Inline               | Builtin              | Both                 |
| ---------------- | ------- | -------------------- | -------------------- | -------------------- |
| L0 Stage 1 parse | 6.630   | 0.902 [0.887, 0.916] | 0.851 [0.843, 0.869] | 0.854 [0.841, 0.865] |
| L0 Stage 2 parse | 6.628   | 0.901 [0.889, 0.918] | 0.851 [0.844, 0.866] | 0.857 [0.845, 0.863] |
| L1 parse int     | 9.104   | 0.773 [0.761, 0.780] | 0.910 [0.888, 0.919] | 0.699 [0.692, 0.708] |
| L1 parse uint    | 6.697   | 0.740 [0.725, 0.748] | 0.995 [0.974, 1.014] | 0.725 [0.713, 0.742] |
| L1 parse long    | 18.966  | 0.806 [0.789, 0.821] | 0.751 [0.730, 0.761] | 0.639 [0.633, 0.648] |
| L1 parse ulong   | 9.420   | 0.769 [0.761, 0.785] | 0.971 [0.955, 0.986] | 0.774 [0.764, 0.785] |
| L1 slice sum     | 32.984  | 0.613 [0.607, 0.620] | 0.435 [0.430, 0.441] | 0.058 [0.057, 0.060] |
| Stage 2 l0c      | 419.346 | 0.994 [0.931, 1.021] | 1.013 [0.967, 1.033] | 0.998 [0.974, 1.036] |
| Canonical l1c    | 233.775 | 1.001 [0.961, 1.011] | 1.002 [0.985, 1.024] | 1.008 [0.990, 1.034] |

## Individual operations

### Apple Clang

| Workload     | Base ms | Inline               | Builtin              | Both                 |
| ------------ | ------- | -------------------- | -------------------- | -------------------- |
| L0 int add   | 3.305   | 0.984 [0.962, 1.002] | 0.287 [0.279, 0.292] | 0.291 [0.279, 0.295] |
| L0 int sub   | 3.251   | 1.003 [0.972, 1.012] | 0.288 [0.281, 0.292] | 0.290 [0.286, 0.296] |
| L0 int mul   | 11.441  | 1.002 [0.942, 1.025] | 0.079 [0.078, 0.082] | 0.080 [0.078, 0.081] |
| L1 int add   | 3.668   | 1.078 [1.045, 1.100] | 0.624 [0.590, 0.635] | 0.253 [0.247, 0.257] |
| L1 int sub   | 3.458   | 0.748 [0.729, 0.769] | 0.653 [0.635, 0.668] | 0.267 [0.262, 0.272] |
| L1 int mul   | 14.270  | 0.809 [0.782, 0.828] | 0.177 [0.174, 0.179] | 0.064 [0.061, 0.066] |
| L1 uint add  | 2.159   | 0.339 [0.325, 0.345] | 1.029 [1.002, 1.049] | 0.372 [0.361, 0.377] |
| L1 uint sub  | 2.593   | 0.281 [0.274, 0.286] | 0.821 [0.806, 0.847] | 0.308 [0.301, 0.313] |
| L1 uint mul  | 2.496   | 0.773 [0.754, 0.785] | 0.723 [0.706, 0.737] | 0.497 [0.488, 0.501] |
| L1 long add  | 8.085   | 0.451 [0.442, 0.470] | 0.352 [0.344, 0.359] | 0.111 [0.110, 0.113] |
| L1 long sub  | 9.184   | 0.795 [0.781, 0.809] | 0.310 [0.306, 0.318] | 0.099 [0.096, 0.105] |
| L1 long mul  | 21.968  | 0.947 [0.936, 0.956] | 0.124 [0.121, 0.126] | 0.046 [0.045, 0.047] |
| L1 ulong add | 2.687   | 0.367 [0.355, 0.377] | 0.897 [0.868, 0.926] | 0.294 [0.284, 0.315] |
| L1 ulong sub | 2.416   | 0.373 [0.362, 0.386] | 1.062 [1.040, 1.082] | 0.326 [0.317, 0.341] |
| L1 ulong mul | 3.497   | 0.569 [0.550, 0.598] | 0.664 [0.637, 0.677] | 0.317 [0.311, 0.331] |

### GCC

| Workload     | Base ms | Inline               | Builtin              | Both                 |
| ------------ | ------- | -------------------- | -------------------- | -------------------- |
| L0 int add   | 3.454   | 0.966 [0.925, 1.005] | 0.251 [0.244, 0.262] | 0.249 [0.244, 0.262] |
| L0 int sub   | 5.111   | 0.992 [0.979, 1.005] | 0.165 [0.163, 0.168] | 0.165 [0.164, 0.166] |
| L0 int mul   | 12.466  | 0.993 [0.976, 1.009] | 0.077 [0.076, 0.078] | 0.076 [0.075, 0.078] |
| L1 int add   | 6.619   | 0.626 [0.611, 0.635] | 0.270 [0.267, 0.274] | 0.128 [0.127, 0.130] |
| L1 int sub   | 7.692   | 0.533 [0.518, 0.547] | 0.239 [0.234, 0.246] | 0.114 [0.111, 0.118] |
| L1 int mul   | 15.931  | 0.771 [0.763, 0.796] | 0.113 [0.111, 0.116] | 0.089 [0.088, 0.091] |
| L1 uint add  | 1.851   | 0.471 [0.458, 0.481] | 1.001 [0.971, 1.042] | 0.468 [0.458, 0.478] |
| L1 uint sub  | 1.765   | 0.801 [0.791, 0.817] | 1.013 [0.993, 1.032] | 0.482 [0.467, 0.497] |
| L1 uint mul  | 2.276   | 0.578 [0.568, 0.590] | 0.837 [0.803, 0.867] | 0.488 [0.482, 0.501] |
| L1 long add  | 7.202   | 0.686 [0.676, 0.708] | 0.252 [0.243, 0.259] | 0.107 [0.105, 0.115] |
| L1 long sub  | 7.331   | 0.653 [0.641, 0.667] | 0.251 [0.246, 0.256] | 0.109 [0.106, 0.113] |
| L1 long mul  | 23.739  | 0.929 [0.919, 0.940] | 0.076 [0.074, 0.078] | 0.045 [0.045, 0.046] |
| L1 ulong add | 1.827   | 0.397 [0.390, 0.404] | 1.008 [0.988, 1.057] | 0.399 [0.391, 0.404] |
| L1 ulong sub | 1.756   | 0.800 [0.792, 0.810] | 1.015 [0.992, 1.041] | 0.398 [0.394, 0.409] |
| L1 ulong mul | 2.105   | 1.005 [0.985, 1.031] | 0.860 [0.838, 0.886] | 0.502 [0.494, 0.523] |

## Does each change help on top of the other?

Ratios below one favor the combined variant. Each comparison uses the same paired rounds.

| C compiler | Workload         | Both / inline        | Both / builtin       |
| ---------- | ---------------- | -------------------- | -------------------- |
| Clang      | L0 Stage 1 parse | 0.553 [0.543, 0.571] | 1.029 [1.009, 1.050] |
| Clang      | L0 Stage 2 parse | 0.544 [0.538, 0.553] | 0.999 [0.988, 1.016] |
| Clang      | L1 parse int     | 0.903 [0.892, 0.917] | 0.763 [0.745, 0.767] |
| Clang      | L1 parse uint    | 1.005 [0.962, 1.017] | 0.796 [0.753, 0.806] |
| Clang      | L1 parse long    | 0.878 [0.865, 0.887] | 0.799 [0.789, 0.826] |
| Clang      | L1 parse ulong   | 1.009 [0.999, 1.027] | 0.815 [0.804, 0.831] |
| Clang      | L1 slice sum     | 0.248 [0.243, 0.255] | 0.109 [0.107, 0.112] |
| GCC        | L0 Stage 1 parse | 0.948 [0.936, 0.964] | 0.995 [0.983, 1.009] |
| GCC        | L0 Stage 2 parse | 0.941 [0.930, 0.958] | 0.996 [0.980, 1.011] |
| GCC        | L1 parse int     | 0.898 [0.889, 0.908] | 0.777 [0.766, 0.793] |
| GCC        | L1 parse uint    | 0.969 [0.959, 1.008] | 0.725 [0.711, 0.744] |
| GCC        | L1 parse long    | 0.789 [0.782, 0.801] | 0.848 [0.839, 0.857] |
| GCC        | L1 parse ulong   | 1.002 [0.991, 1.019] | 0.797 [0.781, 0.812] |
| GCC        | L1 slice sum     | 0.094 [0.093, 0.097] | 0.134 [0.132, 0.138] |

## Executable code size

Bytes in the Mach-O `__text` section, including the harness where present. The L1 application contains the four parsers,
slice example and generated dependencies.

| C compiler | Binary         | Base      | Inline    | Builtin   | Both      |
| ---------- | -------------- | --------- | --------- | --------- | --------- |
| Clang      | Stage 1 parser | 41,041    | 41,041    | 40,897    | 40,897    |
| Clang      | Stage 2 parser | 41,041    | 41,041    | 40,897    | 40,897    |
| Clang      | L1 application | 87,378    | 91,106    | 86,850    | 85,810    |
| Clang      | L0 operations  | 15,665    | 15,665    | 15,009    | 15,009    |
| Clang      | L1 operations  | 13,154    | 10,322    | 12,626    | 9,602     |
| Clang      | Stage 2 l0c    | 1,290,081 | 1,290,081 | 1,285,297 | 1,285,297 |
| Clang      | Canonical l1c  | 2,763,953 | 2,763,953 | 2,752,417 | 2,752,417 |
| GCC        | Stage 1 parser | 34,795    | 35,211    | 33,963    | 33,963    |
| GCC        | Stage 2 parser | 34,795    | 35,211    | 33,963    | 33,963    |
| GCC        | L1 application | 89,241    | 94,553    | 88,537    | 89,113    |
| GCC        | L0 operations  | 12,195    | 12,195    | 12,003    | 12,003    |
| GCC        | L1 operations  | 12,923    | 9,051     | 12,219    | 8,603     |
| GCC        | Stage 2 l0c    | 1,814,963 | 1,806,387 | 1,815,027 | 1,815,027 |
| GCC        | Canonical l1c  | 4,319,068 | 4,310,300 | 4,325,212 | 4,325,212 |

## Compilation cost

Median wall time in milliseconds to compile one C file to an object at `-O2`. One warmup and three shuffled sequential
rounds give a rough cost estimate. This excludes linking, profile creation and Dea source generation.

| C compiler | Translation unit | Base   | Inline | Builtin | Both   |
| ---------- | ---------------- | ------ | ------ | ------- | ------ |
| Clang      | L0 Stage 2 text  | 847.5  | 760.6  | 747.8   | 721.7  |
| Clang      | L1 text          | 234.5  | 273.3  | 231.8   | 246.0  |
| Clang      | L1 slices        | 125.3  | 132.0  | 135.3   | 129.4  |
| Clang      | L1 runtime math  | 149.1  | 165.2  | 137.3   | 145.3  |
| GCC        | L0 Stage 2 text  | 1800.4 | 1701.1 | 1704.2  | 1659.8 |
| GCC        | L1 text          | 575.9  | 788.8  | 580.9   | 679.5  |
| GCC        | L1 slices        | 334.1  | 355.7  | 306.5   | 311.8  |
| GCC        | L1 runtime math  | 436.8  | 430.6  | 400.8   | 400.5  |
