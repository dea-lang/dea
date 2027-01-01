# Bug Fix Plan

## Fix optional wrapper declarations and callable type identities

- Date: 2027-01-01
- Last edited: 2027-01-01
- Status: Completed
- Title: Fix optional wrapper declarations and callable type identities
- Kind: Bug Fix
- Severity: Medium
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: The review reproductions establish declaration-order failures in L0 and callable-name collisions in L1.
- Porting rule: Establish L0 declaration behavior in Stage 1 and port it to Stage 2. Repair callable naming in L1 only.
  Keep regressions level-owned.
- Target status:
  - L0 Stage 1: Implemented
  - L0 Stage 2: Implemented
  - L1 canonical compiler: Implemented
- Modules:
  - `l0/compiler/stage1_py/l0_c_types.py`, `l0/compiler/stage1_py/l0_backend_module.py`
  - `l0/compiler/stage2_l0/src/c_emitter/wrappers.l0`, `l0/compiler/stage2_l0/src/c_emitter/state.l0`,
    `l0/compiler/stage2_l0/src/backend.l0`
  - `l1/compiler/src/c_emitter/type_names.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/backend/test_codegen_type_ordering.py`,
    `l0/compiler/stage1_py/tests/backend/test_trace_arc.py`,
    `l0/compiler/stage1_py/tests/c_emitter/test_c_emitter_sessions.py`,
    `l0/compiler/stage1_py/tests/type_checker/test_type_checker_cycles.py`
  - `l0/compiler/stage2_l0/tests/c_emitter_test.l0`, `l0/compiler/stage2_l0/tests/backend_test.l0`,
    `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`,
    `l0/compiler/stage2_l0/tests/l0c_stage2_arc_trace_regression_test.py`
  - `l1/compiler/tests/c_emitter_test.l0`, `l1/compiler/tests/backend_test.l0`, `l1/compiler/tests/l1c_lib_test.l0`,
    `l1/compiler/tests/pointer_safety_runtime_test.py`, `l1/compiler/tests/l1c_arc_trace_regression_test.py`
- Related:
  - [work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md](2026-12-31-shared-pointer-safety-review-fixes-noref.md)
- Repro: In L0, declare `type Maybe = Node?; struct Node { next: Maybe*?; }`. In L1, use `func(int, int) -> int`
  alongside `func(func(int) -> int) -> int`. Before the fix both cases passed semantic checking and failed C
  compilation.

## Findings and implementation

Both failures affected specific type compositions with source-level workarounds. The fixes preserve language syntax,
runtime APIs, diagnostics and the existing L2 deferral.

### L0 optional wrapper declarations

Both stages previously used an anonymous typedef after the nominal definition, too late for pointers in that definition.
They now declare each non-early wrapper with `typedef struct <name> <name>;` in sorted order before nominal layouts.
Each emitter tracks forwarded names independently of completed definitions and clears both on the next collection. Stage
2 owns and releases both sets.

A forwarded wrapper completes as `struct <name> { ... };` and a standalone definition supplies the identical tag with
its typedef. By-value uses still require complete payloads. Builtin-only wrappers keep anonymous definitions and runtime
guards. Case-sensitive guards, typedef names, field layouts, pointer niches and nominal dependency ordering are
unchanged.

### L1 callable and enclosing wrapper identities

The old `dea_func_int_int_int` represented a binary operation, a higher-order consumer and a callback factory. The new
key is `fn_<arity>_<length>_<result-key>_<length>_<parameter-key>...`, applied recursively in declaration order. Safe
and unsafe callbacks share equivalent C prototypes, as do variadic and fixed-slice signatures with the same effective
parameters. Arrays and slices contribute their exact C identifiers, preserving distinctions in the containing C types.

The new spelling affects generated typedefs and enclosing wrappers. Rebuild consumers together without compatibility
aliases. Scalar, nominal, pointer and optional rules otherwise remain unchanged, as do LBI symbols, semantic equality,
interface serialization and fingerprints.

## Permanent regressions

- L0 `optional_unwrap_cast/nested_layout` allocates, accesses and drops optional nodes, recursive enum payloads, mutual
  pointers and nested pointer optionals. Aliases, repeated fields and heap strings exercise layout reuse and cleanup.
  The ordering tests and `types_and_toplet` golden require names before pointers and complete layouts before storage.
  Emitter tests check resets, standalone tags, builtin guards and pointer niches.
- L1 `callable_identities/main` invokes the three previously colliding signatures, a zero-argument function and a deeper
  factory. It exercises optional layers, a heap-backed aggregate, case-distinct nominal inputs, optional arrays and
  functions accepting borrowed slices of safe or unsafe callbacks. Emitter tests check exact keys, deduplication and
  retained C signature sharing.
- The L1 pointer safety runner requires `DRV-0074` when only provider source exists. It then compiles the provider,
  removes its source, compiles the client against the interface and links both objects. The provider returns a binary
  callback and invokes a client callback through a higher-order signature.
- Each level's native runner covers default, basic and unchecked modes. Generated-program ARC checks run independently
  of compiler traces.

## Validation and closure

Local validation uses macOS Intel, GNU Make 4.4.1 and Apple Clang 17.0.0 at `/usr/bin/clang` for `L0_CC`, `L1_CC` and
`L1_RUNTIME_CC`. The rebuilt L0 Stage 2 launcher supplies the absolute `L1_BOOTSTRAP_L0C`. L1 rebuilt and verified 37
bundled interfaces. Explicit `--prepare-stdlib` followed by `--run --no-auto-prepare` passed with a fresh cache.

- Both L0 stages compiled and ran the nested layout with `-std=c99 -pedantic-errors`. Replacing the recursive pointer
  with by-value storage retained `SIG-0040` and produced no C. L1 retained the expected `TYP-0780`, `TYP-0781` and
  `TYP-0782` rejections in check and generation modes.
- All three targets ran their accepted fixture in unchecked mode with
  `--c-options='-fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer'`. L1 also used
  `--link-arg=-fsanitize=address,undefined` with the normal runtime archive. Use
  `ASAN_OPTIONS=detect_leaks=0:halt_on_error=1` and `UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1`.
- In `l0/`, `L0_TEST_JOBS=4 PYTEST_XDIST_AUTO_NUM_WORKERS=4 gmake -k test-extended` passed with a separate
  `DEA_BUILD_DIR`. All 1,918 Stage 1 tests, 60 Stage 2 cases including triple bootstrap, 224 native executions per
  stage, eight examples, workflow checks and 34 dedicated traces passed. The traces and generated-program ARC suites
  reported zero errors and zero object/string leaks.
- In `l1/`, `L1_TEST_JOBS=3 L1_TRACE_TEST_JOBS=1 gmake -k build test-ci check-examples` passed. This covered 115 normal
  and CI-only cases, 567 native executions, four examples, tooling, productization, environment checks, 53 compiler
  traces and 15 child fixtures. Compiler and generated-program traces reported zero errors and zero object/string leaks.
  The runner used a private `L1_TRACE_ARTIFACT_DIR` with successful raw logs removed after analysis to bound disk usage.
- Repository checks passed with `.venv/bin/python -m pytest -q -n 0 scripts/tests` (721 passed, one skipped). All 259
  repository links in the six changed Markdown documents resolved.

### Native CI and closure

Unified CI passed the repository checks, L0 `test-extended` and L1 `test-ci` on all four native platforms. Each platform
passed both example checks, generated-program ARC regressions, 34 L0 compiler traces, 53 L1 compiler traces and 15 L1
child fixtures with zero trace errors and zero object or string leaks. Both documentation checks and the ADR impact
check passed.

| Platform              | Selected native compiler             |
| --------------------- | ------------------------------------ |
| Linux x86_64          | `/usr/bin/gcc`, GCC 15.2.0           |
| macOS Intel           | `/usr/bin/clang`, Apple Clang 17.0.0 |
| macOS ARM64           | `/usr/bin/clang`, Apple Clang 21.0.0 |
| Windows UCRT64 x86_64 | `/ucrt64/bin/gcc`, MSYS2 GCC 16.2.0  |

All three targets and their permanent regressions passed. L0 ADR-0007 and L1 ADR-0007 and ADR-0073 record the
declaration and type identity rules.

## ADR Impact

- Decision: Give non-early L0 optional wrappers stable tags and separate name declaration from layout completion.

  - Scope: L0
  - Disposition: Amend ADR
  - ADR: `l0/docs/decisions/0007-nullability-and-casts.md`
  - Rationale: The existing nullable representation decision owns wrapper layout and pointer niches.

- Decision: Encode callable and enclosing wrapper identities without losing structural boundaries.

  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0073-c-declaration-requirements.md`
  - Rationale: Declaration reuse requires unique identities for incompatible generated C types.

- Decision: Preserve established callable C representation sharing while retaining distinct semantic signatures.

  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0007-function-pointer-types.md`
  - Rationale: Clarify typedef sharing for equivalent C signatures alongside existing semantic compatibility
    requirements.
