# Dea/L1 Roadmap

Version: 2026-12-31

This is the live direction document for the Dea/L1 subtree. It records the current L1 position, the assumptions that
constrain future work, completed milestones that shape the baseline, active work, and backlog items that have not yet
been promoted to initiatives or plans.

L1 has one canonical L0-implemented compiler, published as the L1 0.1.0 development toolchain. See
[l1/docs/releases/0.1.0.md](releases/0.1.0.md) for its baseline and compatibility limitations. The former L1 Stage 2 is
now the L1-implemented L2 compiler. L0 remains the stable release line. The canonical split, fresh four-platform
artifact acceptance, hosted release-workflow acceptance, and L1 0.1.0 publication are complete for that release
baseline. Current source development follows the finite stabilization target below. New capabilities require an explicit
scope amendment; the deferred successor feature plans belong to L2.

## Current position

- `std.bytes` provides opaque owned dynamic byte buffers with checked growth, logical bounds, zeroing resize, copying
  slice/buffer append, and byte-exact string conversion. Unsafe synchronous range callbacks borrow storage under an
  explicit no-escape contract; the buffer module remains independent of I/O. Cleanup is explicit, and no operation
  returns a storage view. See [l1/work/plans/features/closed/2026-08-30-dynamic-byte-buffers-noref.md][plan-buffers].

- `std.file` implements opaque result-owned handles with repeatable close outcomes, direct bounded transfers, wide
  positioning, positional I/O, native append, opened-object metadata, and synchronization. Native CI passed on all four
  supported platforms, and the implementation plan is complete. See
  [l1/work/plans/features/closed/2026-08-30-file-handles-and-random-access-noref.md][plan-files].

- `std.temp` creates private files and directories and reports explicit cleanup outcomes. Native CI passed on all four
  supported platforms. ADR-0065 records the contract. See
  [l1/work/plans/features/closed/2026-08-30-secure-temporary-files-and-directories-noref.md][plan-temp].

- `std.entropy` implements secure host bytes, partial-failure progress, and owned random-byte results through the
  synchronous buffer range API. Native CI passed on all four supported platforms, and ADR-0064 records the completed
  feature. See [l1/work/plans/features/closed/2026-08-30-secure-os-entropy-noref.md][plan-entropy].

- The canonical `.l0` implementation lives under `compiler/src/`; its support and tests are level-owned.

- Canonical references describe that compiler and L1 stdlib/runtime, with stage-free verified offline HTML/full PDF.
  Direct installs may include docs; distribution archives require matching docs. Fresh four-platform exact-artifact
  acceptance passed for the canonical product, including checkout-free verification.

- The current L1 runtime and stdlib inputs live under `compiler/shared/runtime/` and `compiler/shared/l1/stdlib/`.

- The I/O error foundation adds `std.os` / `sys.os` and standard-stream result helpers. Captured domain/code data,
  normalized categories, explicit EOF/timeouts, and successful partial transfers are independent of later file-handle
  ownership and stream adapters. See [l1/docs/decisions/0045-direct-os-errors-and-io-results.md][os-results].

- Compiler and child-fixture trace validation remain part of exhaustive compiler CI. Intra-L1 stage parity and triple
  bootstrap no longer apply. Artifact acceptance remains a separate gate.

- `--gen` emits one source-backed module through the shared per-module backend; ordinary `--build` and `--run` compile
  one translation unit per source-backed graph node and reuse the verified common linker.

- Internal resolution-aware APIs expose canonical artifact associations, a deterministic source/interface module graph,
  verified whole-module `.l1m` fingerprints, and target-aware per-module C generation with external `I4init` / `I4fini`
  plus conditional `I5entry`. Per-module output carries no embedded Dea metadata or retention anchors. `--gen` resolves
  imports interface-first with source fallback and emits one exact output without native siblings or host tools.
  Compile-only publishes one module's `.o` and `.l1m` artifacts against verified interfaces with endpoint rollback and
  adds generated C byte-identical to `--gen` only with `--keep-c`; its host compiler sees stable module-relative paths.
  It does not bind or inspect native object bytes, and its sequential renames are not a concurrent-reader snapshot.
  Standalone `--link` derives and verifies one sibling `.l1m` per positional `.o`, uses interface
  entry/import/dependency manifests for graph, lifecycle, and provenance checks, emits a deterministic wrapper, and
  passes original opaque Dea and caller-asserted foreign native paths through a bounded output-local transaction without
  snapshots. Normal compiler families receive an exact regular runtime archive path; TinyCC managed profiles supply the
  complete variant-matched raw-object set. Explicit runtime-library overrides retain exact-archive priority. Multi-CU
  build/run selects the source target entry, mixes source and authoritative interface/object providers, accepts foreign
  objects, retains exact mirrored generated-C trees, and launches run executables directly. Module C is byte-identical
  across generation, compile-only retention, build retention, and run retention for identical inputs and settings; the
  legacy whole-program generator and backend-owned process wrapper are removed. Build, standalone link, and run accept
  ordered external libraries, library search paths, supported-family rpaths, and raw host-driver words while preserving
  typed object roles and exact driver-selected runtime inputs.

- Bootstrap supplies public runtime headers and the complete bundled semantic interface set independently of native
  program-runtime construction. Source modes retain system-before-project precedence; standalone link discovers missing
  providers through ordered `-I` roots and bundled interfaces after explicit objects. Build/run/link obtain matching
  native stdlib/runtime support on demand using one local cache, with conservative reuse and fresh private preparation
  when persistent reuse is unavailable. See [l1/docs/reference/stdlib-preparation.md][preparation-contract].

- L1 local development defaults to the repo-local upstream L0 Stage 2 compiler at `../l0/build/dea/bin/l0c-stage2`, or
  an explicit `L1_BOOTSTRAP_L0C` override.

- `make test-compiler` and focused trace targets exercise the canonical compiler; `make test-ci` is exhaustive.

## Compiler-lineage split

The former self-hosted port and source review are completed historical milestones. Their compiler now belongs to L2; the
closed plans and evidence remain unchanged. The completed shared split and fresh compiler/artifact acceptance are
recorded in
[work/plans/refactors/closed/2026-10-10-shared-l1-l2-canonical-compiler-split-noref.md](../../work/plans/refactors/closed/2026-10-10-shared-l1-l2-canonical-compiler-split-noref.md).
Explicit profiles/composable builds remain intended for canonical L1 first and subsequent L2 porting, without adding a
split dependency or implementing that work now.

## Roadmap assumptions

- L1 should preserve the current bootstrap compiler and documented semantics unless a targeted bug fix, planned feature,
  or accepted initiative changes them.
- L1 work stays in `l1/` unless it is genuinely Dea-wide or shared with L0; shared work belongs under root `work/`.
- Closed plans document shipped L1 baseline decisions. Draft plans and active initiatives describe intended work, not
  implemented behavior.
- The canonical compiler preserves L1 language/runtime decisions in [design-decisions] unless deliberately updated.
- L1-defined source symbols use the unified recursive LBI grammar from
  [2026-05-11-unified-lbi-mangling-noref][unified-lbi-mangling]: value symbols use `N` terminals with trailing function
  type components where needed, nominal types use `S` / `E`, and compiler-generated module lifecycle helpers use `I`.
  Runtime/public helper families retain their documented `dea_*`, `DEA_*`, `rt_*`, and `_rt_*` roles. Historical `l0_*`
  names are not part of the current L1 ABI.
- L1 packages remain development toolchains. Validated local delivery does not activate a hosted release line or
  establish stable language/toolchain maturity.

## Completed milestones

<details>
<summary>These are the major completed milestones that shape the current L1 baseline (click to expand).
</summary>

- Tool [2026-10-25-full-reference-ci-noref][reference-ci] added full routine reference generation and informational
  undocumented-function report printing, with retained diagnostic and bundle artifacts.

- Feature [2026-04-03-dea-virtual-module-noref][virtual-module] introduced the compiler-synthesized `dea` prelude module
  that contains `sizeof` and `ord` intrinsics.

- Feature [2026-04-04-l1-dea-c-abi-prefix-migration-noref][abi-prefix] moved L1 public generated/runtime C ABI names to
  `dea_*` / `DEA_*`.

- Feature [2026-04-04-l1-prefixed-int-literals-noref][prefixed-literals] added hexadecimal, binary, and octal integer
  literals for L1.

- Feature [2026-04-04-l1-small-int-builtins-on-dea-abi-noref][small-int] added `tiny`, `short`, and `ushort` builtin
  integer types.

- Feature [2026-04-10-l1-numeric-literal-lexer-groundwork-noref][numeric-lexer] established the broader numeric-literal
  lexer/token groundwork.

- Feature [2026-04-04-l1-float-double-literals-noref][float-literals] added builtin `float` and `double` types plus real
  literals.

- Feature [2026-04-13-l1-float-backend-contract-followup-noref][float-backend] defined the L1 floating-point semantic
  and C backend contract.

- Feature [2026-04-14-l1-std-real-module-noref][real-module] added the `std.real` / `sys.real` floating-point library
  surface, scoped runtime helper inclusion, and math-library linkage gating.

- Feature [2026-04-13-l1-uint-long-ulong-bigint-builtins-noref][wide-int] added `uint`, `long`, and `ulong` through
  contextual bigint literals.

- Feature [2026-04-14-l1-std-math-wide-integer-followup-noref][wide-math] added L1-only `std.integer` helper families
  for `uint`, `long`, and `ulong`.

- Feature [2026-04-18-l1-bitwise-operators-noref][bitwise-operators] added `&`, `|`, `^`, `~`, `<<`, and `>>` with
  parser precedence, integer typing, and direct C lowering.

- Feature [2026-04-18-string-equality-operators-noref][string-equality] wired `==` and `!=` over `string` operands
  through typing and the C backend via `rt_string_equals`.

- Feature [2026-04-18-string-relational-operators-noref][string-relational] wired `<`, `<=`, `>`, and `>=` over `string`
  operands through typing and the C backend via `rt_string_compare`.

- Feature [2026-04-22-string-concatenation-operator-noref][string-concat] wired `string + string` through
  `rt_string_concat`, yielding a fresh owned result with ordinary ARC behavior.

- Feature [2026-04-23-single-statement-loop-and-match-bodies-noref][single-statements] relaxed `while`, `for`, and
  `match` arm bodies from `Block` to `Stmt` while preserving body-local scope and cleanup.

- Feature [2026-04-18-l1-const-declarations-noref][const-declarations] added top-level `const` declarations with
  explicit types, compile-time-constant initializers, and `static const` C emission.

- Feature [2026-04-17-l1-let-non-constant-initializers-noref][let-initializers] added deferred module-init lowering for
  non-constant top-level `let` initializers and restored `std.real` NaN/infinity constants.

- Feature [2026-04-19-nullable-identity-equality-noref][nullable-equality] added strict `T? == T?` equality with
  same-inner-type payload comparison and explicit-cast requirement for cross-form `T? vs T` compares.

- Feature [2026-04-19-pointer-identity-equality-noref][pointer-equality] added `==` and `!=` over same-type non-nullable
  `T*` operands using reference identity.

- Feature [2026-04-20-is-intrinsic-noref][is-intrinsic] introduced the `is(x, Variant)` intrinsic for payload-ignoring
  enum tag comparison, including qualified variant references and enum-returning call expressions in first position.

- Feature [2026-04-18-l1-function-pointer-types-noref][function-pointers] added first-class `func(...) -> T` function
  pointer types, indirect calls, nullable function pointers, and same-signature identity comparisons.

- Feature [2026-05-19-stage1-slices-len-slice-intrinsics-noref][stage1-slices] added Stage 1 slice types `T[]`,
  `dea::len`, and `dea::slice` as non-owning local/parameter/call descriptors over fixed arrays and slices.

- Feature [2026-04-22-variadic-functions-noref][variadic-functions] added L1-defined trailing `T...` parameters and
  function pointer types, slice-backed callee packs, zero-or-more positional trailing arguments, and explicit final
  `pack...` forwarding. C variadic FFI remains separate under Initiative [0003-c-ffi][c-ffi].

- Refactor [2026-04-24-runtime-static-library-split-noref][runtime-split] moved the copied L1 runtime from header-only
  inclusion to public headers plus normal/traced runtime archives and completed Initiative
  [0002-runtime-static-library][runtime-library].

- Refactor [2026-04-27-runtime-cu-resplit-noref][runtime-resplit] moved OS/process helpers and RNG into dedicated
  `dea_rt_sys.c` and `dea_rt_rand.c` runtime translation units.

- Feature [2026-06-30-runtime-pointer-access-validation-noref][runtime-pointer-validation] added checked raw-pointer
  access, allocation provenance, foreign-storage registration, full/basic/unchecked runtime modes, bounded quarantine,
  and content-sensitive runtime-variant builds.

- Feature [2026-04-24-export-manifests-and-aliased-imports-noref][export-imports] added module-level export manifests
  plus alias and selective import resolution for the separate-compilation initiative.

- Feature [2026-04-24-lbi-symbol-mangling-and-linkage-noref][symbol-linkage] adopted tagged-section LBI names for source
  symbols and module lifecycle helpers plus export-driven backend linkage.

- Feature [2026-04-24-module-interface-emission-noref][interface-emission] added deterministic textual `.l1m` interface
  emission, constrained parser round-trip support, and the internal `--emit-interface` mode.

- Refactor [2026-05-11-unified-lbi-mangling-noref][unified-lbi-mangling] collapsed the two-layer LBI scheme into a
  single recursive grammar, replacing the broad-`S` link-name layer with `N` / `S` / `E` / `I` terminals plus trailing
  type components for function signatures.

- Feature [2026-06-13-opaque-type-exports-and-layout-hiding-noref][opaque-exports] added `export opaque { T }`,
  exported-surface visibility checks, and opaque `.l1m` nominal declarations.

- Feature [2026-06-18-stage1-const-scalar-casts-noref][const-scalar-casts] added statically checked integer-family,
  `float`/`double`, and scalar identity casts to Stage 1 `const` initializers.

- Feature [2026-06-24-stage1-scalar-const-expression-flow-noref][scalar-const-flow] extended Stage 1 `const` evaluation
  with checked 32-bit `int` operators, short-circuit booleans, folded interfaces/static initializers, const-valued
  array/case contexts, and const-guided boolean liveness flow.

- Closed Feature [2026-04-24-separate-compilation-driver-surface-noref][compile-foundation] added dependency-free
  supplied-provider replay through semantic analysis and C generation, canonical metadata round-tripping,
  source/interface enum export parity, indexed active-provider state, and signed and aggregate literals. Its CLI tranche
  reserved shared `-c` / `--compile` and ordered `-I` / `--interface-path` syntax while keeping compile dispatch
  explicitly NYI.

- Feature [2026-07-17-separate-compilation-artifact-layout-and-module-graph-noref][artifact-graph] added canonical
  module-to-artifact association, interface-first discovery with caller-selected source fallback, recursive `.l1m`
  closure, deterministic graph enumeration, ordered direct-import edges, and populated `require` / `link` manifests. It
  left compile-only, standalone linking, and multi-CU build/run non-operational.

- Feature [2026-07-17-interface-fingerprint-canonicalization-and-verification-noref][interface-fingerprints] replaced
  per-declaration placeholders with canonical SipHash-1-3 whole-module fingerprints, populated provider expectations,
  and verified filesystem and registry interfaces before graph registration or replay.

- Feature [2026-07-17-per-module-backend-and-lifecycle-entrypoints-noref][lifecycle-entrypoints] added target-aware
  per-module C generation with external `I4init` / `I4fini`, conditional `I5entry`, imported declarations, and no
  process-wrapper or dependency-lifecycle emission.

- Feature [2026-07-17-object-metadata-emission-and-readers-noref][object-metadata] added portable module identity and
  ordered-import records plus bounded ELF, Mach-O, and PE/COFF relocatable readers with valid, absent, and malformed Dea
  metadata classification, exact Darwin TinyCC ELF and ARM64EC aliases, aligned Mach-O command and symbol validation,
  byte-bounded iterative LBI parsing, and standard ARMNT/ARM64EC COFF support. That historical subsystem is now retired
  from the current implementation in favor of authoritative sibling interfaces.

- Feature [2026-08-20-l1m-authoritative-standalone-linking-noref][l1m-authoritative-linking] made verified sibling
  `.l1m` files authoritative for standalone semantics and lifecycle planning, removed native-object readers and input
  snapshots, and made paired Dea objects plus explicit foreign objects opaque caller-asserted host inputs.

- Feature [2026-07-17-compile-only-artifact-production-noref][compile-only] made `-c` resolve one source module against
  verified interfaces and publish sibling `.o + .l1m` with endpoint rollback; `--keep-c` adds the exact generated `.c`.
  Successful return leaves the complete new selected set, recoverable failure restores the prior set, failed rollback
  retains recovery files, and concurrent readers or same-stem writers require external serialization. Current
  publication validates a regular opaque object plus the interface without proving a byte binding.

- Feature [2026-08-21-per-module-generated-c-foundation-noref][generated-c-foundation] moved `--gen` to the shared
  one-module backend with interface-first/source-fallback resolution, established `--gen` versus compile-retention
  C-byte identity, and gave compile-only stable module-relative host-compiler paths plus recognized GCC/Clang debug-path
  neutralization without promising byte-identical native objects.

- Feature [2026-07-17-link-set-driver-and-wrapper-noref][link-set] added verified Dea-object linking, explicit foreign
  objects, complete graph and entry validation, deterministic lifecycle wrapper generation, compiler-family runtime
  inputs, and bounded output-local scratch. The wrapper/lifecycle and scratch foundations remain, while the current
  authority and foreign-input boundaries come from verified interfaces and caller assertions.

- Feature [2026-07-17-build-run-multi-cu-orchestration-noref][build-run] moved build/run to graph-expanded per-module
  compilation, authoritative interface/object providers, the common verified linker, mirrored retained-C trees, and
  exact direct run-process execution.

- Feature [2026-07-24-per-module-generated-c-mode-noref][per-module-generated-c] proved byte identity across all four
  generated-C producer modes for source-only and mixed graphs, verified exact compiler-input retention, and removed the
  legacy whole-closure backend and process wrapper.

- Feature [2026-04-24-external-library-linking-cli-noref][library-linking] added ordered `-l`, `-L`, `-Rr` / `--rpath`,
  and `-Cl` / `--link-arg` inputs to build, standalone link, and run while retaining typed object roles and exact
  runtime selection.

- Feature [l1/work/plans/features/closed/2026-09-07-stdlib-runtime-preparation-and-cache-noref.md][stdlib-preparation]
  added bootstrap-owned semantic interfaces, standalone-link provider discovery, and locally cached native
  stdlib/runtime preparation with conservative reuse and command-private recovery.

- Refactor [l1/work/plans/refactors/closed/2026-09-12-native-preparation-economy-noref.md][preparation-economy] removed
  obsolete preparation state, restored identity regressions, and reused application analysis, bundled validation and
  option parsing within each command while preserving semantic authority and persistent reuse.

- Refactor
  [l1/work/plans/refactors/closed/2026-09-15-native-identity-environment-text-reassessment-noref.md][env-text-reassessment]
  moved raw environment text from native identity to observation-memo selection while preserving effective toolchain,
  runtime-target and macOS platform evidence. Local, Docker and Windows GCC/Clang validation passed.

- Tool [l1/work/plans/tools/closed/2026-09-13-preparation-test-cost-noref.md][preparation-test-cost] isolated unrelated
  tests from automatic preparation, retained dedicated integration coverage and avoided unnecessary preparation support
  compilation. Trace measurements did not justify retaining a driver-harness split.

- Feature
  [l1/work/plans/features/closed/2026-09-13-warm-preparation-validation-reuse-noref.md][warm-preparation-validation]
  adopted completion-manifest interpretation as the settled evidence representation, so valid warm native profile hits
  skip the repeated complete bundled validation while any input change re-enables the full pass; probes, thresholds and
  implementation are recorded in ADR-0040.

- Feature [2026-09-24-preparation-observability-noref][preparation-observability] added schema-versioned `-vvv`
  decisions, timings, probe labels, hash accounting and provider selection, plus paired local reuse scenarios for cwd
  changes, copied caches, removed memos and explicit system roots.

- Refactor
  [l1/work/plans/refactors/closed/2026-09-25-preparation-sha256-cost-investigation-noref.md][preparation-sha256-cost]
  measured two portable SHA-256 candidates. Neither met the prepared-request adoption thresholds; the completed
  investigation retained its evidence and concluded "separately investigate", with production unchanged.

- Tool [l1/work/plans/tools/closed/2026-09-13-native-reuse-capability-report-noref.md][reuse-report] added explicit CI
  capability reports with exact compiler attribution, cold/warm counters, guarded reuse, header invalidation and
  retained failure evidence.

- Bug Fix
  [l1/work/plans/bug-fixes/closed/2026-09-13-native-preparation-ci-portability-noref.md][preparation-portability]
  repaired dependency decoding, compiler probes, Windows import observation and fixture ownership; the repaired
  implementation passed hosted validation on Linux, Windows and both macOS architectures.

- Bug Fix [2026-07-20-stage1-module-interface-resolution-hardening-noref][module-interface-hardening] hardened qualified
  type lookup, cross-provider transparent aliases, and semantic `require`-closure enforcement for module interfaces.

- Bug Fix [2026-07-20-stage1-module-graph-invariant-hardening-noref][module-graph-invariant-hardening] centralized
  pre-node failure caching, kept header-mismatched units out of name lookup, and added isolated link-only provider
  coverage.

- Bug Fix [2026-07-26-stage1-cross-platform-ci-regressions-noref][cross-platform-ci] made the public runtime header
  strict-GCC clean, repaired Windows native compiler commands and dangling compile-only parent aliases, and aligned
  auditable CI/Docker compiler selection.

- Bug Fix [2026-06-08-stage1-case-builtin-literal-support-noref][case-builtin-literals] made Stage 1 `case` arm literals
  follow equality comparability rules with warning-only always-false integer arms.

- Bug Fix [2026-06-17-stage1-contextual-array-literals-noref][contextual-array-literals] made Stage 1 check array
  literals against expected fixed-size array contexts before standalone inference.

- Bug Fix [2026-06-18-stage1-toplet-initializer-typing-noref][toplet-initializer-typing] made Stage 1 type-check
  top-level `let` initializer expressions before backend lowering records runtime initializer metadata.

- Bug Fix [2026-06-19-stage1-toplet-diagnostic-recovery-noref][toplet-diagnostic-recovery] preserved resolved top-level
  initializer diagnostics when signature resolution had already reported an error.

- Bug Fix [2026-08-21-shared-parenthesized-casted-place-arc-classification-noref][parenthesized-casted-place-arc]
  preserved borrowed identity and unwrap casts through repeated parentheses across all three backends while retaining
  non-niche ARC `T -> T?` place payloads exactly once at their owner-producing cast boundary.

- Bug Fix [2026-08-25-stage1-case-stray-else-recovery-boundary-noref][case-else-recovery] preserved each rejected
  case-arm `else` as a synchronization boundary so L1 Stage 1 retains its dedicated `PAR-0123` diagnostic after an
  earlier invalid arm.

- Refactor [2026-07-08-stage1-source-decomposition-noref][stage1-source-decomposition] organized Stage 1 into 116
  modules with explicit state ownership and an acyclic import graph. Full normal and trace validation passed. The
  filename-only `.l1` semantic checks pass.

- Bug Fix
  [l1/work/plans/bug-fixes/closed/2026-09-07-stage2-fingerprint-bridge-declaration-conflict-noref.md][fingerprint-blocker]
  repairs the compiler-private fingerprint declaration and splits Stage 1 fingerprint support from common filesystem and
  process support. The filename-only port now builds and runs with Clang. This work preceded Stage 2 delivery and the
  strict self-hosting fixed point completed by the subsequent self-hosting plan.

- Bug Fix [2026-09-07-fingerprint-adapter-gcc-array-parameter-noref][fingerprint-gcc] aligns the fingerprint adapter
  output declaration with generated C to repair strict GCC compilation on Linux and Windows.

- Bug Fix
  [l1/work/plans/bug-fixes/closed/2026-09-14-stage1-interface-fingerprint-stack-overflow-noref.md][fingerprint-stack]
  replaced recursive interface fingerprint measurement, planned emission, and owned `Type` cleanup with explicit
  heap-backed traversal so the documented unbounded-depth contract is portable. The 768-wrapper regression and pinned
  digests are unchanged, and hosted Windows UCRT64/Clang verification passed.

- Feature [l1/work/plans/features/closed/2026-08-30-os-error-and-io-results-noref.md][os-error-plan] adds shared
  normalized/native OS errors and concrete read, write, and flush results, consumed by additive standard-stream helpers.

</details>

## L1 stabilization boundary

[l1/work/initiatives/0011-l1-stabilization.md][stabilization] defines the finite completion target: safe borrowed
slices, dynamic byte buffers, files, secure entropy, temporary objects, shell-free processes and pipes, typed string
formatting, semantic dependency discovery, acceptance programs, capability audit, documentation, and fresh artifact
validation. New capabilities require an explicit scope amendment. Correctness defects in the selected contracts remain
stabilization work. L1 remains implemented in L0; its completion has no deadline driven by starting L2.

The [2026-10-29-stabilization-acceptance-programs-noref][acceptance] plan is complete. The source indexer, build driver
and binary copier passed native CI on Linux x86_64, macOS Intel, macOS ARM and Windows UCRT64. The capability audit,
documentation review and fresh artifact acceptance remain open.

## Standard-library tiers

Tiers guide sequencing within the selected scope, independently of priority. L1 retains Tier 1 binary/file foundations,
Tier 2 host services and typed string formatting, and the completed Tier 3 time facilities. Streams, networking, JSON,
file-watch design, and concurrency now belong to L2.

## Active initiatives

- [l1/work/initiatives/0003-c-ffi.md][c-ffi] remains on hold. Broader first-class C interoperability is deferred to L2;
  the existing L1 history is preserved.
- [l1/work/initiatives/0011-l1-stabilization.md][stabilization] coordinates the capability target and acceptance without
  duplicating existing feature ownership.

## Completed initiatives

- Initiative [l1/work/initiatives/closed/0001-separate-compilation-and-linking.md][separate-compilation] added separate
  compilation, authoritative module interfaces, graph-aware build/run and standalone linking, and ordered
  external-library inputs.
- Initiative [l1/work/initiatives/closed/0002-runtime-static-library.md][runtime-library] split the L1 runtime from
  header-only inclusion into public headers plus normal and traced static archives.
- Initiative [l1/work/initiatives/closed/0004-array-primitives-and-unsafe-marker.md][arrays-unsafe] added the
  function-level `unsafe` marker for raw-memory contracts, pointer-indexing, and fixed-size arrays.
- Initiative [l1/work/initiatives/closed/0005-filesystem-and-stream-io.md][filesystem-io] completed OS errors, wide
  metadata, path operations, owned directory traversal, dynamic byte buffers, and file handles. Native CI passed on all
  four platforms, and the architectural decisions are recorded. Streams and file watching belong to L2.
- [l1/work/initiatives/closed/0006-process-and-host-services.md][host-services] completed secure entropy, private
  temporary objects, time and deadlines, and shell-free process spawning with anonymous pipes. All four supported
  platforms passed the runtime suite and both child traces recorded in
  [l1/work/plans/features/closed/2026-08-30-process-spawning-and-anonymous-pipes-noref.md][plan-process].
- [l1/work/initiatives/closed/0010-explicit-profiles-and-composable-builds.md][explicit-profiles] completed caller-owned
  profiles, shared managed preparation, and external builds using the P1689R5 report and GNU Make adapter. Both the
  manual composition and dependency-discovery fixtures passed native L1 CI on all four platforms. The adapter is
  documented in [l1/work/plans/features/closed/2026-10-21-semantic-dependency-discovery-noref.md][dependency-discovery].

## Completed standalone plans

- Shared Bug Fix [work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md][pointer-fixes]
  repairs raw range contracts, optional construction and generated C representation across L0 and L1. Native Unified CI
  passed on Linux, macOS Intel, macOS ARM and Windows UCRT64. ADR-0037 records raw map storage and alignment.

- Feature [l1/work/plans/features/closed/2026-12-27-checked-integer-conversions-and-intrinsics-noref.md][conversions]
  checks real-to-integer casts, preserves numeric source precision and adds `dea::fits`, `dea::try_cast` and
  `dea::saturate` outside the stabilization gate.

- Feature [l1/work/plans/features/closed/2026-08-30-typed-formatting-noref.md][typed-formatting] adds `std.format` with
  explicit `Value...` arguments, a bounded sequential-field grammar, structured errors, and locale-independent
  integer/real output in ordinary ARC strings. Existing print helpers remain available; generic writers belong to L2.

- Bug Fix [l1/work/plans/bug-fixes/closed/2026-10-29-borrowed-slice-escape-noref.md][slice-safety] enforces
  backing-lifetime and containment rules before C emission. Native `make test-ci` passed on Linux, macOS Intel, macOS
  ARM, and Windows UCRT64, including canonical and child trace checks.

- Tool [l1/work/plans/tools/closed/2026-10-25-compiler-function-contracts-noref.md][compiler-contracts] documented the
  remaining 73 compiler helpers and native bindings, with verified full references and zero undocumented findings; CI
  reporting remains informational.

- Bug Fix
  [l1/work/plans/bug-fixes/closed/2026-09-27-legacy-clang-preparation-compatibility-noref.md][legacy-clang-preparation]
  enables persistent preparation with validated Debian Clang 14/15 through verified configuration isolation and fresh
  selection evidence. Configuration invalidation, detached construction, warm reuse, and supported-host regression
  coverage passed; ADR-0039 records the extended boundary.

- Tool [l1/work/plans/tools/closed/2026-04-02-l1-bootstrap-productization-noref.md][bootstrap-productization] completed
  canonical L1 installation/distribution, stage-free schema-2 provenance, and strict HTML/full PDF. Fresh artifact
  builds and checkout-free verification passed on all four hosted platforms. ADR-0043 records the delivery contract;
  hosted publication uses separate release workflows.

- Tool [work/plans/tools/closed/2026-05-12-l1-gha-release-snapshot-workflows-noref.md][release-workflows] completed
  snapshot, versioned-release, and reusable documentation workflows. Hosted acceptance passed; curated notes followed by
  generated history have focused local validation. [docs/decisions/0023-l1-release-workflow-policy.md][release-policy]
  records the release policy. Publication remains separately gated.

- Feature [work/plans/features/closed/2026-07-11-shared-l1-stage2-self-hosting-port-noref.md][stage2-self-hosting]
  ported the settled Stage 1 compiler to `.l1`, added the Stage 2 build and test workflow, and established strict
  triple-bootstrap validation.

- Refactor [l1/work/plans/refactors/closed/2026-09-28-stage2-native-source-review-noref.md][stage2-native-review]
  completed the review of all 119 current Stage 2 production modules and 1,749 function bodies. Native L1 idioms,
  retained-helper rationale, focused regressions, and performance evidence are recorded in its ledger. The consolidated
  `make test-ci` gate passed with Stage 1 behavioral/diagnostic parity and the strict self-hosting fixed point
  preserved.

- Feature [l1/work/plans/features/closed/2026-09-24-preparation-reuse-efficiency-noref.md][preparation-reuse-efficiency]
  completed equivalent bundled-root recognition, cwd-independent digest evidence with directory-sensitive discovery,
  scoped Apple Clang discovery batching on macOS, and debug warm-build attribution. Container reuse remained research;
  SHA-256 candidates did not meet the consumer/integration gates, so the portable backend remains unchanged.

- Refactor [l1/work/plans/refactors/closed/2026-11-10-byte-buffer-range-actions-noref.md][buffer-range-actions]
  implements synchronous unsafe range callbacks and file-owned adapters with by-value context/results. Focused checks,
  allocation traces, and CI passed. ADR-0063 records the protocol, with buffer and file-transfer decisions in
  ADR-0052/0059. Entropy adoption is complete in
  [l1/work/plans/features/closed/2026-08-30-secure-os-entropy-noref.md][plan-entropy].

- Bug Fix [2026-11-11-readme-implemented-library-status-noref][readme-library-status] corrects the README to list typed
  formatting and file handles as implemented while preserving pending stabilization work and release distinctions.

- Bug Fix [l1/work/plans/bug-fixes/closed/2026-11-21-explicit-entry-file-identity-noref.md][entry-file] preserves the
  selected entry file through inspection, dependency discovery and per-module native compilation.

- Bug Fix [l1/work/plans/bug-fixes/closed/2026-11-21-contextual-null-lowering-noref.md][contextual-null] preserves the
  destination type of grouped null literals in calls, expressions and allocated slots.

- Bug Fix [l1/work/plans/bug-fixes/closed/2026-11-21-drop-optional-payload-cleanup-noref.md][optional-drop] releases
  owned payloads before freeing allocated optional slots.

- Shared bug fix [work/plans/bug-fixes/closed/2026-11-26-shared-compound-dereference-grouping-noref.md][deref-grouping]
  groups compound pointer operands before dereferencing them in L0 Stage 1, L0 Stage 2 and L1.

- Shared bug fix [work/plans/bug-fixes/closed/2026-11-27-shared-wildcard-fallbacks-noref.md][shared-fallbacks]
  implemented position-independent wildcard fallbacks for enum `match` and scalar `case` in L0 and L1 and updated
  Tree-sitter.
  [l1/work/plans/bug-fixes/closed/2026-11-21-match-wildcard-dispatch-and-return-flow-noref.md][match-wildcard] records
  the L1 results.

- Shared bug fix [work/plans/bug-fixes/closed/2026-11-26-shared-c-field-name-emission-noref.md][field-names] escapes C
  member names in struct fields, enum payloads and variant union members in both L0 stages and L1.

- L0 fixed qualified C type names in
  [l0/work/plans/bug-fixes/closed/2026-11-21-qualified-c-type-name-mangling-noref.md][l0-type-names]. The separate Stage
  1 investigation confirmed that discarded string literals could cause C compiler diagnostics. Stage 1 now omits their
  text, as recorded in
  [l0/work/plans/bug-fixes/closed/2026-11-26-stage1-discarded-string-comment-investigation-noref.md][l0-comment].

- Bug Fix [l1/work/plans/bug-fixes/closed/2026-12-15-bigint-c-literal-emission-noref.md][bigint-emission] preserves wide
  integer values in generated C99, including padded decimal literals, octal literals and signed minima in initializers
  and `case` comparisons.

- Bug Fix [l1/work/plans/bug-fixes/closed/2026-12-15-composite-type-declaration-ordering-noref.md][composite-order]
  orders C declarations for callable fields, enum payloads, slices, arrays and optionals. Recursive pointers can name a
  wrapper before its storage is complete. The original slice lifetime fixture now compiles and runs.

- Bug Fix [l1/work/plans/bug-fixes/closed/2026-12-16-interface-function-type-grouping-noref.md][interface-grouping]
  preserves arrays, pointers and slices of callbacks in `.l1m` files so separately compiled modules agree on public
  types.

- Bug Fix [l1/work/plans/bug-fixes/closed/2026-12-17-premature-module-binding-reads-noref.md][binding-reads] rejects
  premature module binding reads and unresolved indirect calls during initialization with `TYP-0055`. The analysis adds
  no runtime guards.

- Bug Fix
  [l1/work/plans/bug-fixes/closed/2026-12-30-row-access-sequencing-and-contextual-c-dependencies-noref.md][row-dependencies]
  preserves intermediate row selection and const storage, separates C name and layout requirements, registers variadic
  packs during lowering, and gives deferred initializers ordinary temporary ownership scopes.

## Active standalone plans

- Shared Bug Fix
  [work/plans/bug-fixes/2026-12-31-shared-wrapper-declarations-and-callable-identities-noref.md][wrapper-identities]
  declares L0 optional wrapper names before recursive pointer uses and distinguishes nested L1 callable signatures and
  their enclosing C types.
- Feature [2026-12-22-startup-analysis-precision-noref][startup-precision] proposes to reduce false positives in
  `TYP-0055` by inspecting visible aggregate layouts, propagating constant arguments and tracking indirect call targets,
  with zero runtime overhead.
- Feature [l1/work/plans/features/2026-08-30-standard-library-capability-coverage-noref.md][stdlib-coverage] is the
  Stdlib Tier 2 audit that records portable systems capability and C99-family coverage without promising literal C99 API
  parity. It is meant to run after the main stdlib additions land and to be completed before declaring L1 stable;
  affected entries will need to be maintained alongside later stdlib changes.
- Feature [l1/work/plans/features/2026-12-31-checked-byte-slice-apis-noref.md][checked-byte-slices] drafts ordinary byte
  slice companions for string construction and data hashing. The shared pointer safety prerequisite is closed; API names
  and the copying/runtime ABI tradeoff remain subject to design review.

## Open plan readiness

Readiness is independent of lifecycle status. `ready` means implementation can begin; `almost-ready` means a bounded
immediate prerequisite remains; `not-ready` means required foundations have not landed; `speculative` means unresolved
design investigation. `implemented` means implementation is present but the plan still has validation or closure work.

| Readiness    | Plan                                                                                                               | Remaining gate                                                         |
| ------------ | ------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------- |
| implemented  | [work/plans/bug-fixes/2026-12-31-shared-wrapper-declarations-and-callable-identities-noref.md][wrapper-identities] | Linux, macOS ARM and Windows UCRT64 validation, then ADR updates.      |
| ready        | [2026-12-22-startup-analysis-precision-noref][startup-precision]                                                   | The startup checker and regression cases are available.                |
| ready        | [l1/work/plans/features/2026-08-30-standard-library-capability-coverage-noref.md][stdlib-coverage]                 | The required library APIs are available for the audit.                 |
| almost-ready | [l1/work/plans/features/2026-12-31-checked-byte-slice-apis-noref.md][checked-byte-slices]                          | Shared fixes are closed; API and implementation design review remains. |

The [work/plans/features/closed/2026-10-29-l1-stabilization-boundary-noref.md][boundary-plan] coordinates plan ownership
and roadmap changes.

## Deferred L2 work

L0 and L1 development can proceed even when a change breaks the current L2 build. Record known incompatibilities in
[l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md][l2-catch-up]. Defer L2 implementation and validation
until the project maintainer declares L1 stable, selects a named release or dated baseline and explicitly starts L2
development. L0 and L1 plans can close without L2 migration or test results.

Both L0 stages and the canonical L1 compiler require explicit pointer recovery under
[work/plans/features/closed/2026-12-19-shared-explicit-raw-pointer-recovery-noref.md][shared-recovery]. L1 also enforces
unsafe contexts. Catch-up will migrate the L2 compiler's `.l1` sources and implementation tests. The L2 language change
follows catch-up under [l2/work/plans/features/2026-12-27-explicit-raw-pointer-recovery-noref.md][l2-recovery].

The [l2/docs/roadmap.md][l2-roadmap] owns streams/buffering, file watching, networking, JSON, and concurrency. Owned
slices and escaping buffer views, closures, generics, broader first-class C interoperability, and direct formatting
through generic writers are also deferred. No owned-slice syntax or mutation policy is selected here.

Optional [l2/work/plans/features/2026-06-21-cheap-string-slices-noref.md][cheap-string-slices] and
[l2/work/plans/features/2026-08-30-iff-scope-and-format-selection-noref.md][iff-scope] remain L2 drafts.

## Backlog

These items are future directions. Promoted work links to its active plans or initiatives; unpromoted items still need
that lifecycle owner before implementation. Items with partial current coverage call out the implemented baseline so the
backlog does not imply missing work where L1 already has a narrower surface.

### Language core

- Separate compilation, interface verification, and external-library linking were completed under Initiative
  [0001-separate-compilation-and-linking][separate-compilation].
- Full C FFI, including C boundary string design and C variadic FFI, is tracked by Initiative [0003-c-ffi][c-ffi]. The
  proposed scoped conversion design is recorded in [cstr-and-c-string-guards][cstr-proposal].
- C variadic FFI remains a sibling tranche under Initiative [0003-c-ffi][c-ffi]; implemented L1-defined variadics do not
  use or expose the C varargs ABI.
- Lambdas/closures, including capture, ownership, and lowering rules, are deferred to L2.
- Generics and generic modules are deferred to L2.
- Fixed-size typed arrays `T[N]`, raw-pointer indexing `ptr[i]` and the function-level `unsafe` marker shipped under
  Initiative [0004-array-primitives-and-unsafe-marker][arrays-unsafe]. First-class, escape-restricted slice types `T[]`,
  `len`, and `slice` shipped through Feature [2026-05-19-stage1-slices-len-slice-intrinsics-noref][stage1-slices].
  Dynamic buffers, shared buffers, address-of (`&`), and broader pointer arithmetic were separate backlog items. Opaque
  dynamic byte buffers are implemented in `std.bytes` under Initiative [0005-filesystem-and-stream-io][filesystem-io];
  shared buffers, address-of, and broader pointer arithmetic remain unpromoted. `std.bytes`, `std.array`, and
  `std.vector` remain library-level containers, separate from `T[N]` and `T[]`.
- Anonymous embedded struct members remain unresolved design work tracked by Proposal
  [anonymous-embedded-struct-members][embedded-members]. `_ : StructType` is a candidate syntax, but construction,
  access, type conversion, ownership, layout, ABI, and interface semantics are not accepted. This proposal does not
  block the initial L1 Stage 2 fixed point.
- Named arguments for function calls and struct/enum constructor calls are implemented by Feature
  [2026-04-22-named-arguments-noref][named-arguments]. Literal struct/enum syntax using `{}` and named fields remains
  future work; constructor-call syntax exists today.
- Compiler-generated `hash(T)` for struct and enum values, including its relationship to `sys.hash`, `std.hashmap`, and
  ABI stability.
- Diagnostic UX improvements: fuller messages, fix-it hints, parse recovery, and dedicated diagnostics for common
  unexpected-token cases such as `else` without `if`, `cleanup` without `with`, and stray semicolons.

### Standard library

- Filesystem, directory, byte-buffer, and file-handle work is tracked by Initiative
  [0005-filesystem-and-stream-io][filesystem-io]. Whole-file `std.fs::read_file` / `std.fs::write_file` and stdin/stdout
  byte helpers, structured standard-stream results, complete path operations, owned streaming directory traversal, and
  opaque dynamic byte buffers form the implemented baseline. Stateful file handles passed native CI on all four
  platforms and their plan is complete. Atomic no-replace rename is deferred; streams and file watching are L2-owned.
- Secure entropy, temporary objects, process spawning, anonymous pipes, and scheduling-time helpers were delivered by
  [l1/work/initiatives/closed/0006-process-and-host-services.md][host-services].
- L2 blocking TCP, UDP, and DNS are tracked by Initiative
  [l2/work/initiatives/0001-blocking-networking.md][blocking-networking].
- L2 JSON is tracked by Initiative [l2/work/initiatives/0002-data-format-modules.md][data-formats]. IFF scope selection
  is deferred to L2 under [2026-08-30-iff-scope-and-format-selection-noref][iff-scope].
- L2 safe concurrency design is tracked by Initiative [l2/work/initiatives/0003-safe-concurrency.md][safe-concurrency].
- Typed formatting is complete in
  [l1/work/plans/features/closed/2026-08-30-typed-formatting-noref.md][typed-formatting]. The portable
  capability/C99-family matrix remains tracked by Feature
  [l1/work/plans/features/2026-08-30-standard-library-capability-coverage-noref.md][stdlib-coverage].

### Runtime

- Runtime profiling hooks and reporting.
- Full call-stack tracing for runtime/compiler failure paths, separate from the current ARC and memory trace toggles.
- Custom allocators and arenas as a language/runtime facility, including their interaction with `new`, `drop`, ARC, and
  stdlib containers.

### Tooling and delivery

- Hosted documentation publication and broader delivery tooling beyond the existing four-platform CI and isolated
  artifact acceptance gates.

## Deferred direction

These items are known explicit deferrals: these are not currently planned for L1 and would require a future roadmap
update to be promoted to an initiative or plan:

- Advanced floating-point modules and intrinsics beyond the `std.real` / `sys.real` surface.
- General RTTI/reflection.
- Traits, interfaces, or mixins.
- Macros.
- Alternate non-C backends such as LLVM, WASM/JS, JVM, or Go.
- Package management, manifests, and dependency resolution.

[abi-prefix]: ../work/plans/features/closed/2026-04-04-l1-dea-c-abi-prefix-migration-noref.md
[acceptance]: ../work/plans/features/closed/2026-10-29-stabilization-acceptance-programs-noref.md
[arrays-unsafe]: ../work/initiatives/closed/0004-array-primitives-and-unsafe-marker.md
[artifact-graph]: ../work/plans/features/closed/2026-07-17-separate-compilation-artifact-layout-and-module-graph-noref.md
[bigint-emission]: ../work/plans/bug-fixes/closed/2026-12-15-bigint-c-literal-emission-noref.md
[binding-reads]: ../work/plans/bug-fixes/closed/2026-12-17-premature-module-binding-reads-noref.md
[bitwise-operators]: ../work/plans/features/closed/2026-04-18-l1-bitwise-operators-noref.md
[blocking-networking]: ../../l2/work/initiatives/0001-blocking-networking.md
[bootstrap-productization]: ../work/plans/tools/closed/2026-04-02-l1-bootstrap-productization-noref.md
[boundary-plan]: ../../work/plans/features/closed/2026-10-29-l1-stabilization-boundary-noref.md
[buffer-range-actions]: ../work/plans/refactors/closed/2026-11-10-byte-buffer-range-actions-noref.md
[build-run]: ../work/plans/features/closed/2026-07-17-build-run-multi-cu-orchestration-noref.md
[c-ffi]: ../work/initiatives/0003-c-ffi.md
[case-builtin-literals]: ../work/plans/bug-fixes/closed/2026-06-08-stage1-case-builtin-literal-support-noref.md
[case-else-recovery]: ../work/plans/bug-fixes/closed/2026-08-25-stage1-case-stray-else-recovery-boundary-noref.md
[cheap-string-slices]: ../../l2/work/plans/features/2026-06-21-cheap-string-slices-noref.md
[checked-byte-slices]: ../work/plans/features/2026-12-31-checked-byte-slice-apis-noref.md
[compile-foundation]: ../work/plans/features/closed/2026-04-24-separate-compilation-driver-surface-noref.md
[compile-only]: ../work/plans/features/closed/2026-07-17-compile-only-artifact-production-noref.md
[compiler-contracts]: ../work/plans/tools/closed/2026-10-25-compiler-function-contracts-noref.md
[composite-order]: ../work/plans/bug-fixes/closed/2026-12-15-composite-type-declaration-ordering-noref.md
[const-declarations]: ../work/plans/features/closed/2026-04-18-l1-const-declarations-noref.md
[const-scalar-casts]: ../work/plans/features/closed/2026-06-18-stage1-const-scalar-casts-noref.md
[contextual-array-literals]: ../work/plans/bug-fixes/closed/2026-06-17-stage1-contextual-array-literals-noref.md
[contextual-null]: ../work/plans/bug-fixes/closed/2026-11-21-contextual-null-lowering-noref.md
[conversions]: ../work/plans/features/closed/2026-12-27-checked-integer-conversions-and-intrinsics-noref.md
[cross-platform-ci]: ../work/plans/bug-fixes/closed/2026-07-26-stage1-cross-platform-ci-regressions-noref.md
[cstr-proposal]: ../work/proposals/cstr-and-c-string-guards.md
[data-formats]: ../../l2/work/initiatives/0002-data-format-modules.md
[dependency-discovery]: ../work/plans/features/closed/2026-10-21-semantic-dependency-discovery-noref.md
[deref-grouping]: ../../work/plans/bug-fixes/closed/2026-11-26-shared-compound-dereference-grouping-noref.md
[design-decisions]: reference/design-decisions.md
[embedded-members]: ../work/proposals/anonymous-embedded-struct-members.md
[entry-file]: ../work/plans/bug-fixes/closed/2026-11-21-explicit-entry-file-identity-noref.md
[env-text-reassessment]: ../work/plans/refactors/closed/2026-09-15-native-identity-environment-text-reassessment-noref.md
[explicit-profiles]: ../work/initiatives/closed/0010-explicit-profiles-and-composable-builds.md
[export-imports]: ../work/plans/features/closed/2026-04-24-export-manifests-and-aliased-imports-noref.md
[field-names]: ../../work/plans/bug-fixes/closed/2026-11-26-shared-c-field-name-emission-noref.md
[filesystem-io]: ../work/initiatives/closed/0005-filesystem-and-stream-io.md
[fingerprint-blocker]: ../work/plans/bug-fixes/closed/2026-09-07-stage2-fingerprint-bridge-declaration-conflict-noref.md
[fingerprint-gcc]: ../work/plans/bug-fixes/closed/2026-09-07-fingerprint-adapter-gcc-array-parameter-noref.md
[fingerprint-stack]: ../work/plans/bug-fixes/closed/2026-09-14-stage1-interface-fingerprint-stack-overflow-noref.md
[float-backend]: ../work/plans/features/closed/2026-04-13-l1-float-backend-contract-followup-noref.md
[float-literals]: ../work/plans/features/closed/2026-04-04-l1-float-double-literals-noref.md
[function-pointers]: ../work/plans/features/closed/2026-04-18-l1-function-pointer-types-noref.md
[generated-c-foundation]: ../work/plans/features/closed/2026-08-21-per-module-generated-c-foundation-noref.md
[host-services]: ../work/initiatives/closed/0006-process-and-host-services.md
[iff-scope]: ../../l2/work/plans/features/2026-08-30-iff-scope-and-format-selection-noref.md
[interface-emission]: ../work/plans/features/closed/2026-04-24-module-interface-emission-noref.md
[interface-fingerprints]: ../work/plans/features/closed/2026-07-17-interface-fingerprint-canonicalization-and-verification-noref.md
[interface-grouping]: ../work/plans/bug-fixes/closed/2026-12-16-interface-function-type-grouping-noref.md
[is-intrinsic]: ../work/plans/features/closed/2026-04-20-is-intrinsic-noref.md
[l0-comment]: ../../l0/work/plans/bug-fixes/closed/2026-11-26-stage1-discarded-string-comment-investigation-noref.md
[l0-type-names]: ../../l0/work/plans/bug-fixes/closed/2026-11-21-qualified-c-type-name-mangling-noref.md
[l1m-authoritative-linking]: ../work/plans/features/closed/2026-08-20-l1m-authoritative-standalone-linking-noref.md
[l2-catch-up]: ../../l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md
[l2-recovery]: ../../l2/work/plans/features/2026-12-27-explicit-raw-pointer-recovery-noref.md
[l2-roadmap]: ../../l2/docs/roadmap.md
[legacy-clang-preparation]: ../work/plans/bug-fixes/closed/2026-09-27-legacy-clang-preparation-compatibility-noref.md
[let-initializers]: ../work/plans/features/closed/2026-04-17-l1-let-non-constant-initializers-noref.md
[library-linking]: ../work/plans/features/closed/2026-04-24-external-library-linking-cli-noref.md
[lifecycle-entrypoints]: ../work/plans/features/closed/2026-07-17-per-module-backend-and-lifecycle-entrypoints-noref.md
[link-set]: ../work/plans/features/closed/2026-07-17-link-set-driver-and-wrapper-noref.md
[match-wildcard]: ../work/plans/bug-fixes/closed/2026-11-21-match-wildcard-dispatch-and-return-flow-noref.md
[module-graph-invariant-hardening]: ../work/plans/bug-fixes/closed/2026-07-20-stage1-module-graph-invariant-hardening-noref.md
[module-interface-hardening]: ../work/plans/bug-fixes/closed/2026-07-20-stage1-module-interface-resolution-hardening-noref.md
[named-arguments]: ../work/plans/features/closed/2026-04-22-named-arguments-noref.md
[nullable-equality]: ../work/plans/features/closed/2026-04-19-nullable-identity-equality-noref.md
[numeric-lexer]: ../work/plans/features/closed/2026-04-10-l1-numeric-literal-lexer-groundwork-noref.md
[object-metadata]: ../work/plans/features/closed/2026-07-17-object-metadata-emission-and-readers-noref.md
[opaque-exports]: ../work/plans/features/closed/2026-06-13-opaque-type-exports-and-layout-hiding-noref.md
[optional-drop]: ../work/plans/bug-fixes/closed/2026-11-21-drop-optional-payload-cleanup-noref.md
[os-error-plan]: ../work/plans/features/closed/2026-08-30-os-error-and-io-results-noref.md
[os-results]: decisions/0045-direct-os-errors-and-io-results.md
[parenthesized-casted-place-arc]: ../../work/plans/bug-fixes/closed/2026-08-21-shared-parenthesized-casted-place-arc-classification-noref.md
[per-module-generated-c]: ../work/plans/features/closed/2026-07-24-per-module-generated-c-mode-noref.md
[plan-buffers]: ../work/plans/features/closed/2026-08-30-dynamic-byte-buffers-noref.md
[plan-entropy]: ../work/plans/features/closed/2026-08-30-secure-os-entropy-noref.md
[plan-files]: ../work/plans/features/closed/2026-08-30-file-handles-and-random-access-noref.md
[plan-process]: ../work/plans/features/closed/2026-08-30-process-spawning-and-anonymous-pipes-noref.md
[plan-temp]: ../work/plans/features/closed/2026-08-30-secure-temporary-files-and-directories-noref.md
[pointer-equality]: ../work/plans/features/closed/2026-04-19-pointer-identity-equality-noref.md
[pointer-fixes]: ../../work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md
[prefixed-literals]: ../work/plans/features/closed/2026-04-04-l1-prefixed-int-literals-noref.md
[preparation-contract]: reference/stdlib-preparation.md
[preparation-economy]: ../work/plans/refactors/closed/2026-09-12-native-preparation-economy-noref.md
[preparation-observability]: ../work/plans/features/closed/2026-09-24-preparation-observability-noref.md
[preparation-portability]: ../work/plans/bug-fixes/closed/2026-09-13-native-preparation-ci-portability-noref.md
[preparation-reuse-efficiency]: ../work/plans/features/closed/2026-09-24-preparation-reuse-efficiency-noref.md
[preparation-sha256-cost]: ../work/plans/refactors/closed/2026-09-25-preparation-sha256-cost-investigation-noref.md
[preparation-test-cost]: ../work/plans/tools/closed/2026-09-13-preparation-test-cost-noref.md
[readme-library-status]: ../work/plans/bug-fixes/closed/2026-11-11-readme-implemented-library-status-noref.md
[real-module]: ../work/plans/features/closed/2026-04-14-l1-std-real-module-noref.md
[reference-ci]: ../work/plans/tools/closed/2026-10-25-full-reference-ci-noref.md
[release-policy]: ../../docs/decisions/0023-l1-release-workflow-policy.md
[release-workflows]: ../../work/plans/tools/closed/2026-05-12-l1-gha-release-snapshot-workflows-noref.md
[reuse-report]: ../work/plans/tools/closed/2026-09-13-native-reuse-capability-report-noref.md
[row-dependencies]: ../work/plans/bug-fixes/closed/2026-12-30-row-access-sequencing-and-contextual-c-dependencies-noref.md
[runtime-library]: ../work/initiatives/closed/0002-runtime-static-library.md
[runtime-pointer-validation]: ../work/plans/features/closed/2026-06-30-runtime-pointer-access-validation-noref.md
[runtime-resplit]: ../work/plans/refactors/closed/2026-04-27-runtime-cu-resplit-noref.md
[runtime-split]: ../work/plans/refactors/closed/2026-04-24-runtime-static-library-split-noref.md
[safe-concurrency]: ../../l2/work/initiatives/0003-safe-concurrency.md
[scalar-const-flow]: ../work/plans/features/closed/2026-06-24-stage1-scalar-const-expression-flow-noref.md
[separate-compilation]: ../work/initiatives/closed/0001-separate-compilation-and-linking.md
[shared-fallbacks]: ../../work/plans/bug-fixes/closed/2026-11-27-shared-wildcard-fallbacks-noref.md
[shared-recovery]: ../../work/plans/features/closed/2026-12-19-shared-explicit-raw-pointer-recovery-noref.md
[single-statements]: ../work/plans/features/closed/2026-04-23-single-statement-loop-and-match-bodies-noref.md
[slice-safety]: ../work/plans/bug-fixes/closed/2026-10-29-borrowed-slice-escape-noref.md
[small-int]: ../work/plans/features/closed/2026-04-04-l1-small-int-builtins-on-dea-abi-noref.md
[stabilization]: ../work/initiatives/0011-l1-stabilization.md
[stage1-slices]: ../work/plans/features/closed/2026-05-19-stage1-slices-len-slice-intrinsics-noref.md
[stage1-source-decomposition]: ../work/plans/refactors/closed/2026-07-08-stage1-source-decomposition-noref.md
[stage2-native-review]: ../work/plans/refactors/closed/2026-09-28-stage2-native-source-review-noref.md
[stage2-self-hosting]: ../../work/plans/features/closed/2026-07-11-shared-l1-stage2-self-hosting-port-noref.md
[startup-precision]: ../work/plans/features/2026-12-22-startup-analysis-precision-noref.md
[stdlib-coverage]: ../work/plans/features/2026-08-30-standard-library-capability-coverage-noref.md
[stdlib-preparation]: ../work/plans/features/closed/2026-09-07-stdlib-runtime-preparation-and-cache-noref.md
[string-concat]: ../work/plans/features/closed/2026-04-22-string-concatenation-operator-noref.md
[string-equality]: ../work/plans/features/closed/2026-04-18-string-equality-operators-noref.md
[string-relational]: ../work/plans/features/closed/2026-04-18-string-relational-operators-noref.md
[symbol-linkage]: ../work/plans/features/closed/2026-04-24-lbi-symbol-mangling-and-linkage-noref.md
[toplet-diagnostic-recovery]: ../work/plans/bug-fixes/closed/2026-06-19-stage1-toplet-diagnostic-recovery-noref.md
[toplet-initializer-typing]: ../work/plans/bug-fixes/closed/2026-06-18-stage1-toplet-initializer-typing-noref.md
[typed-formatting]: ../work/plans/features/closed/2026-08-30-typed-formatting-noref.md
[unified-lbi-mangling]: ../work/plans/refactors/closed/2026-05-11-unified-lbi-mangling-noref.md
[variadic-functions]: ../work/plans/features/closed/2026-04-22-variadic-functions-noref.md
[virtual-module]: ../work/plans/features/closed/2026-04-03-dea-virtual-module-noref.md
[warm-preparation-validation]: ../work/plans/features/closed/2026-09-13-warm-preparation-validation-reuse-noref.md
[wide-int]: ../work/plans/features/closed/2026-04-13-l1-uint-long-ulong-bigint-builtins-noref.md
[wide-math]: ../work/plans/features/closed/2026-04-14-l1-std-math-wide-integer-followup-noref.md
[wrapper-identities]: ../../work/plans/bug-fixes/2026-12-31-shared-wrapper-declarations-and-callable-identities-noref.md
