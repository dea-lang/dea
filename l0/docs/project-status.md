# L0 Project Status

Version: 2026-12-31

This document summarizes what is implemented in this repository today. The latest Dea/L0 release is `2.2.0`.

L0 now lives as one language subtree inside the Dea monorepo; monorepo release tags use the `l0-vX.Y.Z` namespace while
historical pre-monorepo tags remain legacy references. The monorepo also contains the L0-implemented Dea/L1 development
toolchain and the independent L1-implemented Dea/L2 compiler.

## Scope and Canonical References

Use this file as a status snapshot. For implementation details, use:

- [docs/project-status.md](../../docs/project-status.md) for the Dea-wide monorepo status snapshot.
- [l0/docs/releases/2.0.0.md](releases/2.0.0.md) for the previous major release and migration guidance.
- [l0/docs/releases/2.2.0.md](releases/2.2.0.md) for the current release body and compatibility guidance.
- [l0/docs/reference/architecture.md](reference/architecture.md) for pass structure and data flow.
- [l0/docs/specs/compiler/stage1-contract.md](specs/compiler/stage1-contract.md) for external interfaces and guarantees.
- [l0/docs/reference/c-backend-design.md](reference/c-backend-design.md) for backend lowering and generated C behavior.
- [l0/docs/specs/runtime/trace.md](specs/runtime/trace.md) for tracing flags and runtime trace semantics.
- [l0/docs/reference/grammar.md](reference/grammar.md) for accepted concrete syntax.
- [l0/docs/reference/standard-library.md](reference/standard-library.md) for current std/sys module APIs.
- [l0/docs/specs/compiler/cli-contract.md](specs/compiler/cli-contract.md) for the shared CLI contract across stages.
- [l0/docs/specs/compiler/stage2-contract.md](specs/compiler/stage2-contract.md) for Stage 2 contract and provenance.

## Current Status

### L0 2.2.0

L0 2.2.0 is the current stable release. See [l0/docs/releases/2.2.0.md](releases/2.2.0.md) for release notes and tooling
migration instructions.

- Independent Stage 1 and Stage 2 references replace the combined source reference. Compiler distributions embed
  verified offline Stage 2 HTML/PDF, and release documentation assets use stage-qualified names.
- Both stages check signed negation overflow and recover from malformed declarations at the correct brace depth.
  Temporary-directory failures include the failed validation requirement.
- Cleanup, sanitizer capability detection, Windows Python separation, and validation routing are strengthened.
- L0 syntax, compiler CLI options, standard-library APIs, public C signatures, and diagnostic codes remain unchanged.
  Packaging requires `DOCS_ARTIFACT`, and `make test-extended` replaces `make test-all`.

### L0 2.1.1

- Both compiler stages clean up owned `string` and optional comparison operands, including those reached through casts
  and optional extraction. Field access on temporary aggregates and `for` update expressions also preserve ARC cleanup.
- AddressSanitizer test probes use bounded deadlines, preserve the configured compiler, and can retry with non-PIE flags
  on affected host toolchains.
- L0 syntax, CLI options, public C interfaces, standard-library APIs, and diagnostic codes are unchanged from 2.1.0.

### L0 2.1.0

- The declaration-only public C header `dea_rt.h` is included in install prefixes and distributions. Additional C
  translation units use it while generated L0 C owns the header-only runtime through `l0_runtime.h`.
- Shared `dea_*` aliases, `DEA_*` value macros, and identically typed common `rt_*` functions provide a bounded C
  source/representation compatibility surface with L1; runtime binaries and level-specific records are not
  interchangeable.
- Byte-vector self-appends remain valid across backing-store relocation. Optional scalar hashes ignore inactive payload
  bytes and padding, while absent optional strings use a distinct input domain from present values. Exact runtime hashes
  are not persistent identifiers or compatibility fingerprints.
- AddressSanitizer can detect stale accesses to quarantined user storage. Generated Dea trace locations remain intact;
  foreign-C runtime calls use the documented `<runtime>:0` fallback.
- Both stages separate CLI, semantic, emitter, and backend responsibilities into cohesive modules with canonical state
  owners. Stage 1 uses modern Python annotations and structural dispatch while retaining its Python 3.14 minimum; Python
  3.15.0rc2 compatibility was also validated locally.
- Unified CI validates strict generated documentation. Docker validation includes its required cross-level and vendored
  inputs, and shared editors correctly handle wildcard-only `case` defaults.

These changes preserve the 2.0.0 language, CLI, public L0 types, and diagnostic-code surface. The repeatable
`--c-source` option predates this update; the supported runtime declaration header is new in 2.1.0.

### Stage 1

Stage 1 (`compiler/stage1_py`) is complete and remains the reference implementation for language behavior, diagnostics,
and C generation.

At a high level, it provides:

- the full current frontend pipeline from lexing through type checking,
- C99 code generation for the implemented L0 language surface,
- the shared public CLI surface documented in [l0/docs/specs/compiler/cli-contract.md](specs/compiler/cli-contract.md),
- tracing support via `-Va` / `--trace-arc` and `-Vm` / `--trace-memory`.

### Stage 2

Stage 2 (`compiler/stage2_l0`) is self-hosted and currently the main delivery vehicle for normal developer, install,
distribution, and release workflows.

At a high level, it provides:

- full public CLI parity with Stage 1 across `--check`, `--tok`, `--ast`, `--sym`, `--type`, `--gen`, `--build`, and
  `--run`; L0 recognizes and rejects the reserved `--compile` mode and parses interface paths without searching them or
  producing artifacts,
- self-hosted C99 generation, build, and run flows,
- repo-local, install-prefix, and distribution delivery paths,
- strict triple-bootstrap validation via `make triple-test`,
- embedded provenance in artifact-producing Stage 2 binaries via `--version`,
- independent Stage 1 and Stage 2 HTML/PDF references, with verified offline Stage 2 autodocs required in distributions,
- release packaging plus stage-qualified documentation assets and publishing automation through the repository
  workflows,
- current parity fixes for Stage 2 diagnostics, drop-liveness checks, string comparisons, bare enum variants in
  top-level bindings, ARC borrowed-parameter reassignment, unwrap-cast ARC cleanup, optional-wrapper typedef ordering,
  and Windows trace-runner behavior,
- current Stage 2 correctness fixes for canonical match validation and binding identity, alternative-branch liveness,
  expression-analysis replay ownership, trigraph-safe C strings, logical vector bounds and filesystem error boundaries,
  top-level initializer typing, and C99-portable static `ord(Variant)` constants.

Stage 1 remains the behavioral oracle for equivalent Stage 2 paths.

The L0 2.0.0 CLI gives conventional driver spellings stable meanings across levels. Dea-specific short options use
semantic namespaces such as `-Gc` / `-Gk` for generated artifacts, `-Rp` / `-Rs` for source roots, `-Cc` / `-Co` for
host-C controls, `-Ri` / `-Rl` for runtime paths, `-Sb` / `-Su` for runtime safety, and `-Vl` / `-Va` / `-Vm` for
logging and tracing; `-V` prints version information. The long forms remain unchanged. Compile-only output, interface
discovery, debug/assembly emission, and external-library forwarding are not implemented in L0.

## Language and Library Coverage

The current implemented language surface covers the core bootstrap subset used throughout this repository:

- functions, structs, enums, type aliases, and top-level `let`,
- modules/imports with qualified-name disambiguation,
- structured control flow including `if`, `while`, `for`, `match`, `case`, and `with`/`cleanup`,
- explicit nullability, `new`/`drop`, ARC-managed `string`, casts, postfix `expr?`, value-based `string`
  equality/ordering operators, and the `+` string concatenation operator.
- implicit erasure to `void*` and explicit typed-pointer recovery with `as T*` in both stages
- checked pointer access with provenance-separated raw/`new`/ARC/static/foreign storage, extent-aware generated drop
  cleanup, basic and unchecked runtime modes, and explicit foreign lifetime registration in `sys.memory`.

The standard library now includes the core runtime-facing and bootstrap-facing modules for I/O, strings, text, paths,
filesystem access, the shared integer helper surface in `std.integer`, time, randomness, assertions, optionals, and the
current container set. Use [l0/docs/reference/standard-library.md](reference/standard-library.md) for the canonical
module-by-module reference.

## Delivery and Validation

The current repository state supports three practical ways to use L0:

- source-tree Stage 1 usage through `./scripts/l0c`,
- repo-local Dea builds under `build/dea/bin` via `make use-dev-stage1` / `make use-dev-stage2`,
- install-prefix and relocatable distribution archives built from the self-hosted Stage 2 compiler.

Validation is centered on:

- Stage 1 and Stage 2 test suites,
- strict triple-bootstrap reproducibility checks,
- workflow/distribution regression tests for build metadata, archives, and release-tag policy,
- strict docs generation and packaged-reference validation.

L0's suite validates its own sources and artifacts without reading successor files. L1 owns comparisons against the
supported L0 runtime and trace contracts. Shared tooling checks run separately through root test aggregates and Unified
CI's repository-check steps. See [MONOREPO.md](../../MONOREPO.md#compiler-ci).

## Platform Support

The current development support baseline remains:

- Tier 1 hosts: Linux and macOS for Stage 1 and Stage 2 workflows.
- Tier 1 Windows toolchain: MSYS2 `UCRT64` with MinGW-w64 GCC or Clang for build, test, install, and distribution
  workflows, with native CPython for shared repository tooling. Windows L0 CI also runs the complete Stage 1 suite in a
  separate UCRT64 Python environment using the same pytest/xdist settings. MSYS2 `MINGW64` remains a manual alternate
  C-toolchain lane using native Python tooling and the same UCRT64 Stage 1 pass. Generated native `cmd.exe` launchers
  can invoke the packaged toolchain outside the MSYS2 shell.
- Tier 2 / experimental: MSVC-family builds remain outside the validated release matrix.

## Known Limitations and Constraints

These remain true in the current `2.2.0` release:

1. Backend output is one C translation unit (no multi-object/header split pipeline yet).
2. Arrays/slices are not implemented, and pointer indexing is not part of the current L0 language surface; indexing
   syntax exists only as dormant frontend shape and all user-facing indexing expressions are rejected during semantic
   analysis.
3. No address-of (`&`) operator in language semantics.
4. No generics, traits, or macros.
5. Reserved/future keywords and operators are lexed for diagnostics and staged evolution.
6. Bitwise operators and top-level `const` are available in Dea/L1 and remain outside the L0 language surface.
