# Bug Fix Plan

## Preserve function type grouping in module interfaces

- Date: 2026-12-16
- Status: Draft
- Title: Preserve arrays, pointers and slices of function pointers when emitting L1 module interfaces
- Kind: Bug Fix
- Severity: High
- Subsystem: Module interface type formatting, semantic round trips and staged artifact validation
- Modules:
  - `l1/compiler/src/interface_emitter.l0`, `l1/compiler/src/interface_projection.l0`
  - `l1/compiler/src/parser/type_ref.l0`, `l1/compiler/src/parser/interface/types.l0`
  - `l1/compiler/src/interface_fingerprint.l0`, `l1/compiler/src/compile_driver/compile.l0`
- Test modules:
  - `l1/compiler/tests/interface_test.l0`, `l1/compiler/tests/interface_fingerprint_test.l0`
  - `l1/compiler/tests/interface_replay_test.l0`, `l1/compiler/tests/l1c_compile_only_test.py`
  - `l1/compiler/tests/l1c_build_run_multi_cu_test.py`
- Related:
  - [l1/work/plans/bug-fixes/closed/2026-12-15-composite-type-declaration-ordering-noref.md][ordering]
  - [l1/docs/specs/compiler/module-interface-format.md][format]
  - [l1/docs/decisions/0007-function-pointer-types.md][callables]
  - [l1/docs/decisions/0014-module-interface-artifact.md][interfaces]
  - [l1/docs/decisions/0019-whole-module-interface-fingerprints.md][fingerprints]
  - [docs/specs/compiler/diagnostic-code-catalog.md][diagnostics]
- Repro: Export `type Pair = Op[2];` with `type Op = func(int) -> int;` and compile the provider.

## Summary

The interface emitter prints an array of callbacks as a callback returning an array. The compiler then rejects its own
interface when it verifies the public types. Severity is High because this blocks separate compilation of valid public
APIs. Hiding the type changes the public API, and writing the parentheses explicitly in the source still triggers the
failure.

## ADR Impact

- Decision: Preserve the existing semantic type when printing a function type followed by a suffix.
  - Scope: N/A
  - Disposition: ADR not warranted
  - ADR: None
  - Rationale: The existing grammar already supports grouping. Correcting the producer spelling preserves the type
    system, interface grammar, fingerprint algorithm and verification policy.

## Reproduction and evidence

From `l1/`, use the repo-local development compiler and a supported host C compiler. Keep the emitted interface separate
from the compile-only output.

```sh
out=$(mktemp -d)
mkdir "$out/src" "$out/gen" "$out/obj"
cat > "$out/src/ops.l1" <<'EOF'
module ops;
export Op, Pair;
type Op = func(int) -> int;
type Pair = Op[2];
EOF
compiler=./build/dea/bin/l1c
"$compiler" --check -Rp "$out/src" ops
"$compiler" --emit-interface -Rp "$out/src" -o "$out/gen/ops.l1m" ops
cat "$out/gen/ops.l1m"
"$compiler" --compile --keep-c -Rp "$out/src" -o "$out/obj/ops.o" ops
```

On Intel macOS with Apple Clang 17.0.0 at
`/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin/clang`, analysis and interface
emission succeeded. Clang also compiled the C from `--gen` as C99. The interface contained
`type Pair = func(int) -> int[2];`. Compilation exited 1 with `SIG-0282` and `L1C-2034`, leaving the output directory
empty. The same defect was present before the composite C declaration ordering fix.

The consumer source constructs a `Pair` from two functions and calls the second through a local binding. With only the
provider interface available via `-I`, both `--gen` and `--compile` rejected it. Changing only the declaration to
`type Pair = (func(int) -> int)[2];` in a temporary copy allowed both commands to succeed with the original fingerprint.

Additional probes reproduced the mismatch for `Op[2][3]`, `Op*`, a parameter of type `Op[]`, and arrays of unsafe or
variadic callbacks. Controls that compiled included `Op?`, `Op?[2]`, a variadic parameter `Op...` and a genuine function
returning `int[2]`.

## Cause and scope

`ie_format_type` groups a direct `TY_FUNC` inside `TY_NULLABLE`. The pointer and slice branches append suffixes
directly. The array branch collects adjacent dimensions and appends them to the ungrouped base type. `pi_parse_type`
uses the ordinary type parser. In `ps_parse_type_atom`, the result after `->` consumes a complete type, so an ungrouped
suffix attaches to that result. The two trees have distinct canonical fingerprint records. `cd_validate_staged`
correctly detects the mismatch through `ifp_verify`.

## Approach

1. Add failing producer and parser tests comparing projected and reparsed semantic types. Assert both the outer
   constructor and the function result. A byte-stable round trip of the wrong spelling alone can miss this defect.
2. Share a suffix-base formatter in `interface_emitter.l0`. Group a direct function type before `[N]`, `[]`, `*` or `?`.
   For consecutive fixed dimensions, group the base once and preserve dimension order. Keep genuine result suffixes
   inside the result type. Preserve qualification, `unsafe`, variadic markers and existing nullable spellings.
3. Exercise aliases, struct fields, enum payloads, parameters and results through the common formatter. Clarify the
   grouping rule in the module interface format specification when implementing the fix.

Keep the source grammar, C backend, ABI, fingerprint version and canonical byte encoding unchanged. Retain strict
validation of malformed or stale artifacts. Regenerate affected interfaces from source. The diagnostic catalog already
assigns `SIG-0282` to fingerprint mismatches and `L1C-2034` to staged validation failures. No new or reassigned
diagnostics are needed.

## Verification criteria

- Require distinct text, semantic types and fingerprints for `(func(int) -> int)[2]` and `func(int) -> int[2]`. Reparse
  and verify the original fingerprint, then re-emit byte-identical text. Removing the required grouping without updating
  the fingerprint must still trigger `SIG-0282`.
- Cover the failing cases and controls above, mixed suffixes and nested callables. Preserve existing canonical fixtures
  for unaffected types. Check that failed validation leaves any previous artifact set intact.
- Require `--compile --keep-c` to produce the provider object, C and matching `.l1m`. Compare the interface with
  `--emit-interface`. Compile a consumer via `-I` with provider source unavailable, link both objects and run it.
  Require the same callback result from a source-based multi-module build.
- Rebuild L1 from a fresh L0 Stage 2 bootstrap. Record the selected C compiler paths and versions and check the native
  reproduction with supported GCC and capability-verified Clang. Run `make test-compiler` for the listed suites and
  `make test-compiler-trace` for the three affected `.l0` suites. Require zero object and string leaks.

[callables]: ../../../docs/decisions/0007-function-pointer-types.md
[diagnostics]: ../../../../docs/specs/compiler/diagnostic-code-catalog.md
[fingerprints]: ../../../docs/decisions/0019-whole-module-interface-fingerprints.md
[format]: ../../../docs/specs/compiler/module-interface-format.md
[interfaces]: ../../../docs/decisions/0014-module-interface-artifact.md
[ordering]: closed/2026-12-15-composite-type-declaration-ordering-noref.md
