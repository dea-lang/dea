# Assignment experiments, 28 December 2026

**Finding.** On this Intel Mac the optimized prototype kept the paired median cost of basic mode below 3% on both Stage
2 workloads while preserving the tested assignment behavior. Individual runs exceeded 3%. Changing slice owners and
untracked backing still cost appreciably more per store. The timings cover assignment lowering and runtime checks only.
They exclude the companion fixes for borrowed arguments, pattern bindings and array origins.

The accepted contract and implementation work live in
[work/plans/bug-fixes/closed/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md][evaluation] and
[work/plans/bug-fixes/closed/2026-12-27-shared-assignment-targets-and-borrowed-arc-noref.md][targets]. The original
failures and shared inputs are in
[work/plans/bug-fixes/attachments/2026-12-28-assignment-baselines/README.md][baseline].

## What changed in the prototypes

- **Initial.** L0 Stage 1, L0 Stage 2 and L1 select the target once and validate it before the RHS. Save a stable
  allocation record, generation and checked byte offset for recognized backing (24 bytes here). Capture backing before
  an effectful index. On resumption check identity before the final index checks. After a successful RHS, secure the
  incoming ARC value, confirm live identity, extent and permissions before access, reconstruct the slot and replace its
  current occupant. Propagation skips the remaining evaluation and store. There is no pinning, deferred free or change
  to the public slice descriptor.
- **Optimized.** Keep the checked slot directly when the intervening expressions cannot invalidate it. The conservative
  proof recurses through selected reads and scalar operations. Unknown forms, calls and possible propagation keep
  protection. L1 also keeps guards for indexed targets. Of 423 nontrivial assignments in the Stage 2 workload, 338 used
  the direct slot and 85 kept the guard. Both paths preserve early failures.
- **L1 lookup reuse.** A positive hit for a slice base still requires a live matching generation. Each active evaluation
  takes its own copy before an index call, so recursion cannot overwrite its evidence. A 16-entry miss cache (256 bytes
  here) keys on address and the next generation. A new registration invalidates misses. Removal alone cannot turn a miss
  into a hit. This relies on a single-threaded tracker, no growth of live records in place and no generation reuse. A
  miss never excuses validation of a known owner. Neither cache is required by the contract.

## Behavior

[work/plans/bug-fixes/attachments/2026-12-28-assignment-experiments/cases.csv](cases.csv) groups outcomes by case and
level. L0 combines the two stages. Sum `full`, `basic`, `unchecked` and `trace` for observation counts.
`zero_quarantine` and `line_checks` are subsets. Output markers are whitespace-normalized. Failure rows require the
expected effects followed by an abort with the given diagnostic fragment. Diagnostic wording was provisional.

| Check                        | Result                                                                                                                     |
| ---------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| Main matrix, each prototype  | 886 matching observations, 198 per L0 stage (16 cases each) and 490 in L1 (43 cases)                                       |
| Subsets of the main matrix   | 404 intended panics, 368 source-line checks, 112 zero-quarantine runs, 38 clean trace runs                                 |
| Fixture and counter controls | 157 passed per prototype, including native L1 runtime checks, wide conversions and four forced generation-exhaustion tests |
| Additional optimized checks  | 88 passed across nested calls, short-circuiting, reentrancy, failure order, registration changes and permissions           |

Each observation ran in its own process. Generated C used Clang 20.1.8 and GCC 15.3.0 at `-O0` and `-O2` on x86-64 macOS
15.8.3. Trace checks used Clang `-O2`. Unchecked runs required valid lifetimes. Zero quarantine was selected at compile
time in L0 and startup in L1. The main L1 tests used the prototype allocation object built by Clang at `-O2` with the
remaining runtime archive components for both C compilers. Native L1 fixtures used the prototype header with the normal
archives. These are targeted checks on one platform.

- Redirecting the holder during a plain RHS had selected different objects under Clang and GCC. Both prototypes wrote
  the originally selected object once. In `index_snapshot` the output `9 2 3 4 1` confirms both arrays and the final
  index. Reentrant ARC replacement released the current occupant exactly once.
- A failing target suppressed even an absent RHS. In `dropped_absent` the valid target was dropped during the RHS,
  absence propagated and cleanup ran (`1 2 4`) without a final access. Existing wide-index controls detected overflow
  before a failing or absent RHS in every mode. They did not exercise simultaneous backing loss and a bad index. The
  plan gives backing loss precedence.
- Recognized backing lost during the index or RHS failed before access, including re-registration of the same
  still-allocated C array. Idempotent live registration succeeded. A new read-only registration after a cached miss
  stopped the write. Full mode recognized interior addresses. In a separate comparison, all eight basic observations of
  initially unknown interior foreign addresses completed (four changes, two compilers). Basic still protected a known
  enclosing allocation. No test establishes safety for an already stale pointer, arbitrary escaped views or concurrent
  mutation.
- **Separate L1 failure.** Both implicit and explicit views of an effectfully selected array printed `1 3 1` instead of
  `9 3 1` in stock and experimental builds. Plain controls passed. The view selected a copy before assignment began.
  Keep these probes outside the passing matrix and repair array origin in the companion plan.

## Stage 2 generating C

Stock and experimental L0 Stage 1 generated C from the same Stage 2 sources. Clang compiled both at `-O2` with a
quarantine limit of 256. Runs used randomized order, reversed in the following pair when available. Time includes
startup and writing C. All builds emitted byte-identical C per input, verified outside the timed interval. Compare each
candidate with its own matched stock build. Entries are medians of `100 * (candidate / stock - 1)` per pair. The middle
half of the sample is descriptive. The initial and optimized sessions were separate. Negative changes mean less elapsed
time.

| Input    | Mode  | Initial pairs | Initial median | Optimized block | Pairs | Optimized median |       Middle 50% |
| -------- | ----- | ------------: | -------------: | --------------- | ----: | ---------------: | ---------------: |
| Hamurabi | basic |            10 |         +5.16% | first           |    20 |           +2.62% | +0.10% to +3.68% |
| Hamurabi | basic |               |                | repeat          |    20 |           +1.93% | +0.56% to +3.35% |
| Hamurabi | basic |               |                | fresh           |    20 |           +2.13% | +1.11% to +3.33% |
| Stage 2  | basic |             3 |         +5.69% | first           |     8 |           +0.38% | -0.37% to +2.18% |
| Hamurabi | full  |            10 |         +0.43% | first           |    12 |           +0.58% | -2.82% to +1.77% |
| Hamurabi | full  |               |                | fresh           |    12 |           -0.16% | -0.81% to +1.11% |
| Stage 2  | full  |             3 |         +3.02% | first           |     4 |           -1.81% | -2.86% to +0.06% |

**Inlining matters.** With default Clang heuristics the initial prototype ran about 22% faster while text grew 31.6%.
Direct calls to the existing pointer checker fell from 7,929 to 613. Sharing only the new helpers still grew text 25.9%.
The table holds the ordinary checker out of line on both sides and shares the new helpers. Stage 2 machine code
(`__text`) grew 2.19% initially in both modes and 0.225% basic or 0.228% full after optimization. Generated C growth
fell from 2.17% to 0.83%. Basic text for the smaller L1 store program grew 8.9% to 9.8%. Recheck default builds and
representative L1 applications before drawing general conclusions.

The exploratory thresholds were 3% basic and 5% full median time, and 5% machine code growth. Six of eight optimized
basic self-generation pairs, 13 of 20 repeat and 14 of 20 fresh basic Hamurabi pairs came in below 3%. The repeat
overwrote the first optimized raw CSV. First-block summaries survived in the log along with rounded self-generation
times. Fresh basic and full Hamurabi runs used distinct output files. No blocks were pooled.

## Store costs

[work/plans/bug-fixes/attachments/2026-12-28-assignment-experiments/stores.csv](stores.csv) preserves both sessions for
`s1`, `s2` and `l1`. Each `control_ns` column gives that session's stock median. Delta and quartile columns come from
within-pair differences. The `selection_ns` columns keep early checking alone on valid storage. The paired
`minus_selection_ns` columns include the extra cost of identity and revalidation together. Blank cells indicate an
unmeasured comparison.

The last column isolates the RHS interval in a separate 12-pair test. It compares initial identity checking with an
ordinary late address recheck on valid inputs. Both variants keep the pre-index protection. L1 full exact slices cost
0.73 to 2.19 ns/store less with saved identity in that comparison. An address check alone cannot detect replacement at
the same address.

Generated loops warmed 16,384 stores and timed 1,048,576 at `-O2` with an external translation unit, a monotonic clock
and output checks. Twelve balanced shuffled rounds per C compiler gave these ranges of paired median changes against
stock in ns/store. The extra rotating-owner and local proof trials used 12 alternating pairs.

| L1 store              |    Initial basic |  Optimized basic |     Initial full | Optimized full |
| --------------------- | ---------------: | ---------------: | ---------------: | -------------: |
| Exact slice           |   +1.69 to +2.24 |   +4.63 to +4.82 |   +2.00 to +2.99 | +3.49 to +5.59 |
| Interior slice        | +14.93 to +16.69 | +16.14 to +16.37 |   +1.56 to +1.88 | +3.28 to +5.60 |
| Stack slice           | +14.84 to +15.71 | +14.19 to +19.06 | +17.43 to +19.19 | +7.60 to +8.76 |
| Slice with index call | +11.18 to +13.35 |   +5.45 to +8.97 | +11.63 to +14.34 | +6.23 to +7.37 |

In an isolated L1 trial, caching positive lookups on stable backing for the effectful index saved 7.3 to 9.0 ns per
basic store and 10.7 to 11.7 ns per full store over the initial prototype. All 196 repeated checks matched the uncached
variant. The combined optimization above includes additional changes.

Separate instrumentation counted table lookups including the final observation read. Basic stack and interior loops fell
from 2,097,153 to eight and the slice with an index call from 1,048,578 to three. Exact slices stayed at two. The
general helper still costs time on a miss. Alternating owners every store added 17.48 to 25.59 ns over stock in basic
mode. A separate hand proof in generated C for one nonescaping local saved 13.24 to 17.97 ns over the optimized basic
path. It bypassed only the late lookup after an early miss. Recognized owners still used the guard. The compiler does
not implement that escape analysis.

## Reproduction

The matched benchmark uses the repository Python environment, Git and MacPorts Clang 20. The checkout must include
history back through the addition of `initial.patch` and its parent. The replay exports the L0 compiler, runtime,
standard library, native support and examples from that parent into temporary storage. Those inputs were unchanged when
the prototypes were recorded. Both builds use that snapshot, keeping production changes out of the stock measurement.
Run from the repository root with an idle host. Use a fresh file for each sample block.

```sh
cd l0
replay=../work/plans/bug-fixes/attachments/2026-12-28-assignment-experiments/replay.py
py="$(cd .. && pwd)/.venv/bin/python"
out="$(mktemp -d)"
"$py" "$replay" --cc /opt/local/bin/clang-mp-20 --variant initial --generate-only
"$py" "$replay" --cc /opt/local/bin/clang-mp-20 --mode basic --seed 3107 > "$out/basic.csv"
```

[work/plans/bug-fixes/attachments/2026-12-28-assignment-experiments/replay.py](replay.py) checks for 0 stock, 423
initial or 85 optimized guards. Timed runs also compare the emitted bytes. Use `--workload self`, `--mode full` or
`--variant initial` to select other rows, and `--generate-only` to verify source compatibility. Optimized seeds were
3107, 7613 and 12592. The original driver shared a random stream across workloads. Replay starts a stream per
invocation. Optimized Hamurabi warmed twice and all other blocks once. The harness writes fresh pairs to stdout and
diagnostics to stderr. It covers the whole-program comparison only.

For the other probes, use a clean scratch copy of the same parent tree. From its root, apply
[work/plans/bug-fixes/attachments/2026-12-28-assignment-experiments/initial.patch](initial.patch) from the current
checkout with `git apply --no-index`. For the optimized variant apply
[work/plans/bug-fixes/attachments/2026-12-28-assignment-experiments/optimize.patch](optimize.patch) next. These are
experimental source snapshots. Rebuild the relevant stages and matching runtime objects in isolation.

[work/plans/bug-fixes/attachments/2026-12-28-assignment-experiments/inputs.json](inputs.json) stores source lines. Join
each array with newlines. For `common` and `l1` wrap the body with `common_probes.source` from the baseline directory,
adding `imports=("sys.memory",)` for L1. For remaining cases use the corresponding baseline `PROBES[name]["main.l0"]`
entry from `common_probes.py` or `l1_probes.py`. Use the level's file extension for `main`. Link
`l1_probes.FOREIGN_SUPPORT` for the foreign fixtures. Supply a separate C definition of `int32_t fixture_pick(void)`
returning zero where needed. The original driver grouped cases with a selector. Adjust line expectations when running
individual modules. The `loops` entries are complete sources including separate C support. The archive preserves the
cases, outcomes and measurement summaries without build products or raw timing logs.

[baseline]: ../2026-12-28-assignment-baselines/README.md
[evaluation]: ../../closed/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md
[targets]: ../../closed/2026-12-27-shared-assignment-targets-and-borrowed-arc-noref.md
