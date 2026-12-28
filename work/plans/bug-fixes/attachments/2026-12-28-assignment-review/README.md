# Assignment decisions and final review

Both shared assignment plans closed on 28 December 2026. L0 Stage 1, L0 Stage 2 and the canonical L1 compiler implement
the agreed rules. Unified CI covered all four supported platforms.

## Decisions

[docs/decisions/0035-writable-storage.md][storage] defines which expressions designate writable storage.
[l1/docs/decisions/0072-indexed-access-failure-order.md][failure-order] defines which failure takes precedence when an
index expression invalidates the backing. Both records link to the closed plans and current references.

| Plan                                                                                                            | New record                                           | Amend                                        | Link from existing coverage |
| --------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------- | -------------------------------------------- | --------------------------- |
| [work/plans/bug-fixes/closed/2026-12-27-shared-assignment-targets-and-borrowed-arc-noref.md][targets]           | Shared 0035, writable storage and assignment targets | Shared 0002, L0 0008, L1 0015                | Shared 0012, L1 0006        |
| [work/plans/bug-fixes/closed/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md][evaluation] | L1 0072, failure order for indexed access            | Shared 0002, 0010 and 0031, L0 0008, L1 0015 | L1 0010 and 0011            |

- **Writable storage and ARC.** Follow the resolved binding through embedded projections. A whole local revives only on
  a completed store. A mutable view must preserve the original array and respect constants. Protect a borrow from
  evaluation through callee cleanup. Give writable parameter copies and ARC payload binders independent ownership.
- **Selection and replacement.** Select and check the target before the RHS. Secure the incoming value, revalidate after
  possible invalidation and release the current occupant once. Both ARC records previously specified release first. An
  absent result skips the outer replacement and leaves completed inner writes intact.
- **Indexed access.** An index can fail or propagate before returning. Once it returns, loss of a known allocation takes
  precedence over conversion and bounds errors. This holds for reads and writes. Basic mode preserves a known enclosing
  owner even where a fresh interior lookup would miss. Unchecked mode still enforces language checks.

## Unified CI validation

Repository checks, `make -C l0 test-extended` and `make -C l1 test-ci` passed on every platform below. Each host used
the same C compiler for L0, L1 and the L1 runtime. The L1 gate included `test-extended`, CI-only normal cases,
environment and bootstrap checks, compiler traces and child fixtures. The ADR impact check and both levels'
documentation checks also passed on the implementation.

| Platform              | Selected compiler | Reported version   | L0 extended | L1 CI  |
| --------------------- | ----------------- | ------------------ | ----------- | ------ |
| Linux x86_64          | `/usr/bin/gcc`    | GCC 15.2.0         | Passed      | Passed |
| macOS Intel           | `/usr/bin/clang`  | Apple Clang 17.0.0 | Passed      | Passed |
| macOS ARM64           | `/usr/bin/clang`  | Apple Clang 21.0.0 | Passed      | Passed |
| Windows x86_64 UCRT64 | `/ucrt64/bin/gcc` | GCC 16.2.0         | Passed      | Passed |

Each platform passed 60 L0 Stage 2 compiler tests and 34 trace checks. Each L0 stage ran 82 native fixtures, including
50 expected rejections and 69 executions. L1 passed 113 compiler tests, 53 trace checks and 15 child trace fixtures. Its
208 native fixtures included 129 expected rejections and 182 executions.

Repository checks reported 713 passes and one skip on each Linux and macOS host, and 512 passes and 202 skips on
Windows. L0 Stage 1 reported 1,791 passes on each Linux and macOS host. On Windows, both the native Python Stage 1 suite
and the separate `make -C l0 test-stage1-msys2` run reported 1,743 passes and 48 skips. The separate optimization
matrix, experimental replay and performance measurements cover Intel macOS only.

## Local review evidence

Reviewed the semantic and lowering paths, native failures and ownership fixtures against both plans and the shared
safety inventory. The plans distinguish baseline failures, prototype replay and production measurements. L0 extended
validation and focused L1 compiler, runtime, native fixture and trace results are recorded in the plans.

On Intel macOS with Clang 20.1.8, the review repeated `assignment_ownership` and `evaluation_order` with generated
program ARC and memory traces on all three compilers. A third program on each compiler combined redirection with a
borrow of the original string. The RHS wrote `"inner"` to the selected slot, redirected its parent and either returned
the borrowed `"old"` plus `"!"` or propagated absence. The original slot ended with `"old!"` or `"inner"` respectively.
The other object remained unchanged. All nine executions passed with no trace errors, warnings or leaked objects or
strings.

Recomputing the ordinary paired medians in
[work/plans/bug-fixes/attachments/2026-12-28-assignment-experiments/production-pairs.csv][pairs] gave +1.55% for
Hamurabi and +1.72% for Stage 2 self-generation in basic mode. Eight of 20 Hamurabi pairs and three of eight
self-generation pairs exceeded 3%. The two L1 store loops added 4.54 and 5.16 ns per store in basic mode. The 3% budget
applies to the measured compiler workload medians on this host. It is not a general performance guarantee.

## Separate L1 finding

A nested array literal built from row values fails native compilation. A minimal body is

```dea
let a: int[2][2] = [[1, 2], [3, 4]];
a = [a[1], a[0]];
```

Replacing the assignment with `let m: int[2][2] = [a[1], a[0]];` also fails in full, basic and unchecked modes. The
earlier compiler reproduced the assignment failure.
[l1/compiler/src/backend/lower.l0](../../../../../l1/compiler/src/backend/lower.l0) recursively emits braces for a
nested literal, but `be_emit_array_literal_data_initializer` passes a computed row wrapper to a raw C array initializer.
Clang rejects the wrapper where it expects a scalar. Direct row swaps via a temporary, identity casts, slice updates and
row fills worked in all three modes. A string row swap and self-assignment also passed tracing.

Track computed rows in nested literal construction separately. The failure occurs without a destination assignment and
does not require changing either assignment decision.

## Closure checks

The two plans resolve 19 ADR impact records across 11 decisions. The shared and L1 indexes include the new records. The
closure check covers 14 distinct links from the plans to their decisions and the corresponding backlinks. To verify a
staged closure, run `python3 scripts/check_adr_impact.py --staged` at the repository root.

[evaluation]: ../../closed/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md
[failure-order]: ../../../../../l1/docs/decisions/0072-indexed-access-failure-order.md
[pairs]: ../2026-12-28-assignment-experiments/production-pairs.csv
[storage]: ../../../../../docs/decisions/0035-writable-storage.md
[targets]: ../../closed/2026-12-27-shared-assignment-targets-and-borrowed-arc-noref.md
