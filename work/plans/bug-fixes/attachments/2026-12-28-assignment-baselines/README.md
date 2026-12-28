# Shared Assignment Investigation

- Date: 2026-12-28
- Status: Baseline collected, repairs pending
- Scope: L0 Python Stage 1, L0 Stage 2, canonical L1
- Source plans:
  - [work/plans/bug-fixes/2026-12-27-shared-assignment-targets-and-borrowed-arc-noref.md][targets]
  - [work/plans/bug-fixes/2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md][evaluation]

## Method and coverage

The subjects were rebuilt from the working tree. The host was Intel macOS with Darwin 24.6.0. Generated programs used
Clang 20.1.8 (`/opt/local/bin/clang-mp-20`) and GCC 15.3.0 (`/opt/local/bin/gcc-mp-15`). Clang accepted
`--no-default-config`. The L1 runtime archives were rebuilt with Clang 20.1.8 at `-O2` and held constant while varying
the compiler and optimization of generated programs. L0's header-only runtime was compiled with each generated program.

Each probe records semantic analysis, emitted C, native compilation, exit status, stdout, stderr and, where selected,
generated-program ARC/memory traces and the owning level's trace-checker result. Every native run uses an isolated
process. Integer observation markers flush stdout before a possible panic. Successful compilation is insufficient
evidence for ownership or lifetime safety.

| Configuration                                     | L0 Stage 1                | L0 Stage 2                | L1                         |
| ------------------------------------------------- | ------------------------- | ------------------------- | -------------------------- |
| Clang `-O0`, full checks and traces               | All 26 common probes      | All 26 common probes      | 26 common and 40 L1 probes |
| Clang `-O2`, full checks and traces               | 20 selected common probes | 20 selected common probes | 20 common and 15 L1 probes |
| GCC `-O0` and `-O2`, full checks and traces, each | 20 selected common probes | 20 selected common probes | 20 common and 15 L1 probes |
| Clang `-O0` and `-O2`, basic and unchecked, each  | 7 valid common probes     | 7 valid common probes     | 7 common and 9 L1 probes   |

The full inventory contains 118 target/probe combinations. The complete matrix contains 463 observations, including
repeated target/probe combinations under different configurations. Mode probes cover valid storage, value selection, ARC
replacement and L1 bounds failures. They exclude stale backing, broken borrowed ownership and constant-storage writes.
L1's prebuilt traced archive uses full checks, so basic and unchecked observations run without trace flags.

## Common baseline

Within each C configuration, the three subjects agree except for shadowing warnings. Stages 2 and L1 can issue
`TYP-0025` alongside the substantive results below. A native abort during broken ARC cleanup can leave additional
allocations live because execution stops. Do not treat every allocation remaining after an abort as an independent leak
defect.

| Probe names                                        | Observed baseline on all three subjects                                                                                                                                   | Interpretation                                                                                                                             |
| -------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| `param_bare`, `param_readonly`                     | Caller prints `old`, normal exit and balanced traces. Bare reassignment gets defensive entry ownership.                                                                   | Positive controls.                                                                                                                         |
| `param_paren`, `param_field`, `param_nested`       | No defensive entry retain. Replacing the slot releases the caller's original string. Caller cleanup aborts with invalid string refcount state.                            | Confirmed ownership defects. The replacement also lacks owned parameter cleanup.                                                           |
| `aliased_argument`, `aliased_argument_first`       | Original string is freed inside the callee before its borrowed argument is printed. The replacement survives in the caller's slot. Trace checker reports no error.        | Call-duration ownership is missing for both argument positions. A balanced allocation count cannot detect the dangling read.               |
| `pattern_assign`                                   | Reassignment releases the source enum's original payload. Source cleanup aborts with invalid string refcount state.                                                       | The binder needs independent ownership and arm cleanup.                                                                                    |
| `pattern_source`                                   | Replacing the enum frees its payload before the binder is printed. Trace checker reports no error.                                                                        | An unchanged binder also needs protection from mutations of its source.                                                                    |
| `qualified_dropped_control`, `qualified_revive`    | The dropped read is rejected with `TYP-0150` in the control. Adding `other::p = ...` makes it pass analysis, then the read aborts on a null pointer.                      | Qualified assignment incorrectly revives the same-named local.                                                                             |
| `paren_revival_success`                            | `(p) = new int(8)` after `drop p` is rejected with dropped-use diagnostics.                                                                                               | Parenthesized whole-binding revival is also missing.                                                                                       |
| `cleanup_revival_bare`, `cleanup_revival_paren`    | Bare revival with absent `?` passes analysis, then cleanup reads the null dropped pointer and aborts. Parenthesized revival is rejected, including a dropped target read. | Cleanup needs the state on the propagation edge. Parenthesized rejection does not establish correct revival handling.                      |
| `writable_literal`, `writable_call`                | Semantic analysis and C generation succeed. Native compilation rejects the destination.                                                                                   | Writable-target checking is missing before C emission.                                                                                     |
| `writable_temporary_field`, `writable_valid_field` | A write to a returned struct is accepted and changes only a temporary. A parenthesized mutable local is correctly updated to 4.                                           | Reject temporary value destinations while preserving real embedded storage.                                                                |
| `arc_current_occupant`                             | Inner replacement installs `middle`, outer replacement releases it and installs `final`. Self-assignment also succeeds. Traces are balanced.                              | Preserve RHS stabilization and cleanup of the current occupant.                                                                            |
| `drop_target_rhs`                                  | Clang runs getter marker 1 and RHS marker 2, then fails on stale access. GCC runs markers 1, 2 and 3 and completes the stale store.                                       | The C compiler can schedule the inline target check before the RHS drop. Capturing a pointer does not sequence its access-time validation. |
| `drop_target_rhs_present`                          | Both C compilers run markers 1 and 2, then fail before marker 3.                                                                                                          | RHS propagation preparation forces the final inline check after the drop. Preserve this detection when making plain RHS behavior explicit. |
| `invalid_target_present`, `invalid_target_absent`  | Both run getter marker 1 and RHS marker 2. Present RHS then fails on stale access. Absent RHS returns normally without a final target check.                              | Current final-access checking permits RHS effects and propagation before the pointer failure.                                              |

Output from a dangling string read is allocator-dependent. The evidence is the free before the read and the missing
retain in emitted C. Empty or damaged output is an observation, never a regression expectation to preserve.

## Destination selection and C compiler dependence

The redirection probes start with A.value = 1, B.value = 2 and holder.child = A. The RHS redirects holder.child to B and
returns 42. A getter returns the same child pointer and increments a counter once.

| RHS and target                       | Clang `-O0` / `-O2` | GCC `-O0` / `-O2` |
| ------------------------------------ | ------------------- | ----------------- |
| Plain RHS, `holder.child.value`      | B receives 42       | A receives 42     |
| Plain RHS, `get(holder).value`       | A receives 42       | A receives 42     |
| Successful `?`, `holder.child.value` | B receives 42       | B receives 42     |
| Successful `?`, `get(holder).value`  | A receives 42       | A receives 42     |
| Absent `?`, either target            | No outer store      | No outer store    |

All three Dea subjects show this matrix. The getter runs once when reached, including before an absent RHS. Basic and
unchecked Clang controls preserve the same destination choices.

For the plain direct target, the nested field read remains inline in the final C assignment alongside the RHS call. C
does not establish the needed order between these operands. The getter path explicitly saves the child pointer before
the RHS. Propagation also emits RHS statements before the inline direct target is used. This confirms that source
spelling, RHS lowering and C compiler choice all affect destination identity.

## Additional L1 baseline

| Probe names                                                | Observed baseline                                                                                                                                                 | Interpretation                                                                                                             |
| ---------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| `array_param`, `array_param_view`                          | Direct or slice-mediated replacement in a by-value `string[2]` parameter releases the caller's element and causes later invalid-refcount cleanup.                 | Defensive parameter ownership must follow value storage and derived views.                                                 |
| `slice_param_ownership`                                    | Caller array changes to `new`, with balanced ARC.                                                                                                                 | A real slice parameter borrows separate writable storage.                                                                  |
| `aliased_slice_argument`                                   | Callee replaces the backing element and frees the unchanged borrowed string argument before reading it.                                                           | Call-duration protection also applies to indexed arguments.                                                                |
| `const_store`, `qualified_const`                           | Analysis passes. Native C rejects assignment into const storage. Removing the same-named local in `qualified_const_control` restores `TYP-0360`.                  | Both indexed const resolution and qualified-name resolution need repair.                                                   |
| `const_implicit`, `const_explicit`, `const_call`           | Mutable views of a const array pass analysis and C compilation. The write ends in native `SIGBUS` on this host.                                                   | Reject mutable views at creation, including read-only consumers. Do not rely on a native signal.                           |
| `const_copy`                                               | Source remains 1, mutable copy changes to 9, normal exit.                                                                                                         | Explicit independent copies are valid.                                                                                     |
| `returned_array`, `writable_function_declaration`          | Returned array element write changes only a temporary. Function declaration assignment reaches C and fails there.                                                 | Extend writable-target classification.                                                                                     |
| `writable_function_variable`                               | Mutable function-valued variable updates and prints 2.                                                                                                            | Preserve this valid destination.                                                                                           |
| `array_view_explicit_plain`, `array_view_implicit_plain`   | Row 0 changes to 9, neighboring row stays 3.                                                                                                                      | Positive backing-origin controls.                                                                                          |
| `array_view_explicit_effect`, `array_view_implicit_effect` | `next()` runs once, but row 0 stays 1 and its neighbor stays 3. Generated C copies the array into backing temporary storage.                                      | Side effects incorrectly change a location into an array value.                                                            |
| `view_escape_plain`, `view_escape_effect`                  | Reassigning an outer view to a live heap object's array passes through a plain pointer projection. Wrapping that pointer in an identity getter causes `TYP-0818`. | Lifetime analysis makes the same incorrect temporary-origin distinction.                                                   |
| `view_escape_local_control`                                | Moving genuinely short-lived inner stack backing to the outer view is rejected with `TYP-0818`.                                                                   | Preserve the actual escape rejection.                                                                                      |
| `index_snapshot`                                           | A call replaces an indexed slice descriptor through an alias and changes the index. The store still updates original A[0], with output `9, 2, 3, 1`.              | Descriptor and index capture already work for this legal nested descriptor-array case.                                     |
| `index_order_present`, `bounds_before_absence`             | Base, index and RHS markers are `1, 2, 3` on both success and absence. Out-of-bounds index fails after its marker and before the absent RHS marker.               | Preserve the specified L1 indexed order and early bounds failure.                                                          |
| `heap_array_write_index`, `heap_array_write_rhs`           | Index or RHS drops the heap object. The outer write completes without a named failure, using an address captured before the drop.                                 | Saved fixed-array addresses bypass access-time pointer validation. The payload is still in quarantine during these probes. |
| `heap_array_read_index`, `heap_array_read_rhs`             | A read whose index drops the object fails with use after free. A scalar read completed before a later RHS drop remains a valid snapshot.                          | Separate delayed access from an already completed read.                                                                    |
| `foreign_missing_*`                                        | Exact and interior slice bases remain writable after the index or RHS unregisters their backing. Buffer bytes stay allocated throughout.                          | A formerly tracked slice silently takes the untracked path after its record disappears. Address reuse is unnecessary.      |
| `foreign_renewed_*`, `foreign_live_*`                      | A new registration at the same address and the still-live controls both allow the store.                                                                          | Current checks establish current accessibility, without preserving registration identity across evaluation.                |

L1 forbids slice returns, slice fields and pointers to slice-containing storage. The descriptor mutation probe uses a
slice of a local array of descriptors, which is legal. The lifetime comparison uses an outer local view and a nested
block, avoiding unsupported return signatures.

## Recommendations and handoff

1. Resolve writable storage during semantic analysis by declaration and binding identity. Record whether a store
   replaces a whole local, an embedded value or separate pointer/slice backing. Share those facts with liveness,
   parameter ownership and array-to-slice conversion. Keep each level's eventual tests in its own subtree.
2. Implement the confirmed classification, qualification, successful revival and cleanup-edge repairs first. Keep
   `TYP-0317` provisionally available for unwritable destinations and extend L1 `TYP-0360` to mutable view creation. The
   live catalog still leaves `TYP-0317` unused. Recheck it when implementation starts.
3. Protect borrowed ARC arguments for the entire invocation, including later argument evaluation and callee cleanup.
   Prefer caller-owned protection through the call, reusing an existing owner only when it demonstrably covers the
   interval. Separately promote parameter value storage that can be changed directly or through a mutable view. Give
   pattern binders their own retained values and cleanup. Read-only independent arguments remain optimization controls.
4. Adopt target-first, left-to-right selection as the sequencing proposal. It preserves L1's indexed contract, selects A
   in every successful redirection case and avoids a special rule for mixed field/index paths. Define checks during
   selection and revalidate before access after intervening effects. Read the current ARC occupant only after the RHS is
   secured, and use one selected slot for release and store.
5. Prototype local tracking evidence for each active evaluation when its backing is known to be tracked. Preserve the
   allocation record, generation and offset before the next effectful operand. A disappeared or replaced record must not
   silently become untracked. Keep valid backing that was untracked at selection on its existing permitted path. Prefer
   detection at use over changing `drop` into deferred reclamation. Existing static site caches can refresh or be
   overwritten by reentrant evaluation and cannot supply this contract by themselves.
6. Measure that prototype before adopting a continuous-identity promise. Full mode can capture interior owners. Basic
   mode can reliably preserve an exact hit but has weaker information on interior misses. Unchecked mode retains
   explicit lifetime obligations. Bound the promise to backing observed during this evaluation, and resolve generation
   exhaustion. Do not claim general temporal safety for arbitrary escaped pointers.

These are implementation recommendations. The evaluation plan's ADR questions remain pending. Target-first selection
changes Clang's current plain-field result and all three compilers' direct-field `?` result. Early validation of the
final target would also make an already-invalid target fail before RHS effects or absence, changing the baseline above.
These compatibility changes require explicit specification and regression expectations when the contract lands.

The targets plan owns declaration/binding identity, writable paths, original array origin, call-duration protection,
parameter promotion, binder ownership and flow states. The evaluation plan consumes those facts to capture reached
operands once, carry tracking evidence, secure the incoming value, validate at access and replace the selected slot.
Treat an effectful projection of an existing array as a location on both sides of this handoff. Keep the two baseline
families together when changing a shared lowering path.

Caller protection can add one retain/release pair for each borrowed ARC argument that lacks a covering owner. Defensive
writable parameter ownership can add another pair for its value storage. The existing controls show zero entry promotion
for independent read-only parameters and promotion for bare reassignment. No alternative protection implementation or
tracking guard was built or benchmarked, so no runtime-cost or code-size claim is established.

## Reproduction and limits

The attached collector generates the corpus and records observations. It returns successfully when collection finishes,
including cases that reveal compiler defects. It is an investigation tool, with no assertions freezing incorrect
behavior. It loads the L1-only corpus only for the L1 subject. Outputs, generated C, binaries and raw logs stay in the
selected output directory.

The source files are [work/plans/bug-fixes/attachments/2026-12-28-assignment-baselines/common_probes.py][common],
[work/plans/bug-fixes/attachments/2026-12-28-assignment-baselines/l1_probes.py][l1-probes] and
[work/plans/bug-fixes/attachments/2026-12-28-assignment-baselines/reproduce.py][collector].

Prepare subjects with the owning level's normal build commands, selecting `L0_CC`, `L1_CC` and `L1_RUNTIME_CC`
explicitly. L0 uses `make install-dev-stage2`. L1 uses `make build runtime` with the supported L0 bootstrap selected.
The baseline collection command for L0 Stage 1, run from `l0/`, is below. Change `--target` to `l0-stage2` for Stage 2.
Run the same command from `l1/` with `--target l1` for the canonical compiler. Choose separate output directories for
configurations to retain their evidence.

```sh
baseline_script=../work/plans/bug-fixes/attachments/2026-12-28-assignment-baselines/reproduce.py
../.venv/bin/python "$baseline_script" --target l0-stage1 \
    --cc /opt/local/bin/clang-mp-20 --trace --optimization=-O0 \
    --output /tmp/assignment-baseline-clang-stage1
```

Use `--selection focused` for the smaller full-check compiler/optimization matrix and `--selection controls` for the
mode matrix. The collector records these exact case lists in each manifest. Repeat `--case` to select individual probes.
For example, `--case redirect_plain --case redirect_present` isolates the C-compiler-dependent selection issue. Use
`--mode basic` or `--mode unchecked` without `--trace` and select only the valid-storage controls listed in the mode
matrix. Use `--optimization=-O2` to vary generated-program optimization. Manifests record the actual selected C
executable and version. Per-command argument files preserve the exact invocation.

Native validation covers this Intel Mac. Linux, Windows and ARM hosts remain untested. GCC-generated L1 programs use the
Clang-built runtime archives. The matrix does not cover every loop/cleanup/indirect-call variant in the plans,
ARC-bearing effectful array views, raw reallocation, quarantine eviction, record exhaustion, reentrancy, protected
allocation alternatives or their performance. It also does not establish a final source-span assertion for competing
failures. Those remain implementation and contract-acceptance work. Compiler implementations, normative specifications
and ADRs were unchanged by this investigation.

[collector]: reproduce.py
[common]: common_probes.py
[evaluation]: ../../2026-12-27-shared-assignment-evaluation-and-storage-lifetime-noref.md
[l1-probes]: l1_probes.py
[targets]: ../../2026-12-27-shared-assignment-targets-and-borrowed-arc-noref.md
