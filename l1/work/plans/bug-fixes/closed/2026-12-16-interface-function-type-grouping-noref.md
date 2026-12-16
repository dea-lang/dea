# Bug Fix Plan

## Preserve function type grouping in module interfaces

- Date: 2026-12-16
- Status: Completed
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
  - `l1/compiler/tests/fixtures/interface/iface_callbacks.l1`
  - `l1/compiler/tests/fixtures/interface/iface_callback_client.l1`
- Related:
  - [l1/work/plans/bug-fixes/closed/2026-12-15-composite-type-declaration-ordering-noref.md][ordering]
  - [l1/docs/specs/compiler/module-interface-format.md][format]
  - [l1/docs/decisions/0007-function-pointer-types.md][callables]
  - [l1/docs/decisions/0014-module-interface-artifact.md][interfaces]
  - [l1/docs/decisions/0019-whole-module-interface-fingerprints.md][fingerprints]
  - [docs/specs/compiler/diagnostic-code-catalog.md][diagnostics]
- Repro: Export `type Pair = Op[2];` with `type Op = func(int) -> int;` and compile the provider.

## Summary

The interface emitter printed an array of callbacks as a callback returning an array. The compiler then rejected its own
interface when it verified the public types. Severity was High because this blocked separate compilation of valid public
APIs even with explicit parentheses in the source. The emitter now preserves the grouping of the public type.

## ADR Impact

- Decision: Preserve the existing semantic type when printing a function type followed by a suffix.
  - Scope: N/A
  - Disposition: ADR not warranted
  - ADR: None
  - Rationale: The existing grammar already supports grouping. Correcting the producer spelling preserves the type
    system, interface grammar, fingerprint algorithm and verification policy.

## Original failure and reproduction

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

Before the fix, analysis and interface emission succeeded on Intel macOS. Apple Clang 17.0.0 also compiled the C from
`--gen` as C99. The interface contained `type Pair = func(int) -> int[2];`. Compilation exited 1 with `SIG-0282` and
`L1C-2034`, leaving the output directory empty. The same defect was present before the composite C declaration ordering
fix.

The original consumer constructed a `Pair` from two functions and called the second through a local binding. With only
the provider interface available via `-I`, both `--gen` and `--compile` rejected it. Changing only the declaration to
`type Pair = (func(int) -> int)[2];` in a temporary copy allowed both commands to succeed with the original fingerprint.

Additional probes reproduced the mismatch for `Op[2][3]`, `Op*`, a parameter of type `Op[]`, and arrays of unsafe or
variadic callbacks. Controls that compiled included `Op?`, `Op?[2]`, a variadic parameter `Op...` and a genuine function
returning `int[2]`.

## Cause and resolution

`ps_parse_type_atom` consumes a complete result type after `->`. The emitter previously grouped a direct `TY_FUNC` only
for nullable types, so pointer, slice and array suffixes attached to the result on import. The two trees have distinct
canonical fingerprints. `cd_validate_staged` correctly detected the mismatch through `ifp_verify`.

`ie_format_suffix_base` now groups the entire function type, including `unsafe`, before `[N]`, `[]`, `*` or `?`.
Consecutive array dimensions retain their order and share one pair of parentheses. Genuine result suffixes and variadic
parameter markers retain their spelling. The module interface format specification documents these rules.

Regenerate affected interfaces from source. The grammar, C backend, ABI, fingerprint encoding and validation policy are
unchanged. The existing diagnostics remain `SIG-0282` for fingerprint mismatches and `L1C-2034` for failed staged
validation.

## Verification

On Intel macOS, `gmake -o venv install-dev-stage2` in `l0/` rebuilt the bootstrap compiler. In `l1/`,
`gmake -o venv build runtime` used that compiler via `L1_BOOTSTRAP_L0C` and verified 37 bundled interfaces. The host
compiler was Apple Clang 17.0.0 at
`/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin/clang`, checked with
`--no-default-config`. Native checks also used MacPorts GCC 15.3.0 at `/opt/local/bin/gcc-mp-15`.

- Both compilers passed the original reproduction and the callback fixtures. The provider's `--compile --keep-c`
  interface matched `--emit-interface`. A consumer with only `-I` access to the provider compiled, linked and ran
  successfully. A source build produced the same callback results.
- Tests distinguished the text, types and fingerprints of `(func(int) -> int)[2]` and `func(int) -> int[2]`. Reparsed
  aliases matched the projected types, the original fingerprint verified and re-emission was byte-identical. Additional
  probes covered nested callables, mixed suffixes and a qualified imported type.
- A stale ungrouped interface still triggered `SIG-0282`. Failed imports and a staged validation failure reproduced with
  the old compiler left the previous C, object and interface files byte-identical.
- Before and after the fix, 37 positive typing fixtures and 15 existing interface fixtures emitted identical interfaces.
  Generated C for both new modules was unchanged.
- `gmake test-compiler` passed for `interface_test`, `interface_fingerprint_test`, `interface_replay_test`,
  `l1c_compile_only_test.py` and `l1c_build_run_multi_cu_test.py`. All three interface suites passed
  `gmake test-compiler-trace` with zero object and string leaks. All four examples passed `gmake check-examples`.

[callables]: ../../../../docs/decisions/0007-function-pointer-types.md
[diagnostics]: ../../../../../docs/specs/compiler/diagnostic-code-catalog.md
[fingerprints]: ../../../../docs/decisions/0019-whole-module-interface-fingerprints.md
[format]: ../../../../docs/specs/compiler/module-interface-format.md
[interfaces]: ../../../../docs/decisions/0014-module-interface-artifact.md
[ordering]: 2026-12-15-composite-type-declaration-ordering-noref.md
