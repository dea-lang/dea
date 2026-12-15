# Bug Fix Plan

## Preserve qualified L0 value names in generated C

- Date: 2026-12-15
- Status: Draft
- Title: Prevent collisions between qualified function and top-level let symbols in both L0 C emitters
- Kind: Bug Fix
- Severity: High
- Stage: Shared
- Subsystem: C identifier encoding, declarations and cross-module references
- Modules:
  - `l0/compiler/stage1_py/l0_c_names.py`, `l0/compiler/stage1_py/l0_c_declarations.py`
  - `l0/compiler/stage1_py/l0_backend_lowering.py`
  - `l0/compiler/stage2_l0/src/c_emitter/names.l0`, `l0/compiler/stage2_l0/src/c_emitter/declarations.l0`
  - `l0/compiler/stage2_l0/src/backend/lowering.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/backend/test_driver_cross_module_runtime.py`
  - `l0/compiler/stage1_py/tests/backend/test_runtime_public_header.py`
  - `l0/compiler/stage2_l0/tests/c_emitter_test.l0`, `l0/compiler/stage2_l0/tests/l0c_codegen_test.py`
  - `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`
- Related:
  - [l0/work/plans/bug-fixes/closed/2026-11-21-qualified-c-type-name-mangling-noref.md](closed/2026-11-21-qualified-c-type-name-mangling-noref.md)
  - [l0/docs/decisions/0011-c-emission-strategy.md](../../../docs/decisions/0011-c-emission-strategy.md)
  - [l0/docs/reference/c-backend-design.md](../../../docs/reference/c-backend-design.md)
- Repro: Import `net` and `net.http` and compile the generated C for calls to `net::http_parse()` and
  `net.http::parse()`.

## Summary

The severity is High because two valid, explicitly qualified L0 declarations become one C identifier. A native build can
fail even after source resolution succeeds. Renaming a declaration in an imported library is often outside the caller's
control.

## ADR Impact

- Decision: Extend component-preserving C name encoding to L0 module-level value symbols.
  - Scope: L0
  - Disposition: Amend ADR
  - ADR: `l0/docs/decisions/0011-c-emission-strategy.md`
  - Rationale: Generated function and global names are a documented convention visible to handwritten C. Record the
    encoding and compatibility boundary beside the nominal type rule.

## Review evidence

Use three files under one project root. The return values make accidental aliasing observable.

```text
// net.l0
module net;
func http_parse() -> int { return 1; }

// net/http.l0
module net.http;
func parse() -> int { return 2; }

// main.l0
module main;
import net;
import net.http;
func main() -> int { return net::http_parse() * 10 + net.http::parse(); }
```

In the local review Stage 1 accepted the two functions and emitted `l0_net_http_parse` for both. Apple Clang 17 rejected
the redefinition. Stage 2's `cem_mangle_module` also replaces dots with underscores before appending the local name. Its
failure is predicted from source inspection. Confirm with a fresh artifact. Both let manglers have the same boundary
loss, with additional C keyword handling. Test those cases independently.

## Scope and approach

1. Reproduce in both import orders. Add a pair of top-level lets such as `net::http_count` and `net.http::count`, then
   mix a function and a let across the same ambiguous boundary. They share C's ordinary identifier namespace.
2. Generalize the existing nominal component encoder in each stage. Encode underscore-bearing components, including the
   local name, with their decimal ASCII byte length. For example, `l0_net_10http_parse` and `l0_net_http_parse` are
   distinct. Verify that keyword escaping itself cannot collide with source names such as `l0_kw_switch`. Avoid
   import-order suffixes.
3. Apply the same mapping at prototypes, definitions, calls, global reads, initializers, cleanup sites and entry
   forwarding. Audit generated helpers, goldens, handwritten C consumers and bootstrap tooling for spelling
   dependencies. Document affected names and any rebuild requirement.
4. Preserve `extern func` spellings, public runtime symbols and record tags, the C entry point, local identifier rules
   and existing nominal encodings. Leave L0 source lookup and diagnostics unchanged. No new codes are needed.

## Verification criteria

- From `l0/` use `./scripts/l0c` and a fresh `./build/dea/bin/l0c-stage2` with `-Rp "$fixtures"` and entry `main`.
  Check, generate and compile each positive program as C99. Run the example and verify result `12`, then check distinct
  global values and calls in both import orders.
- Assert identical symbol mappings across stages and repeat generation. Cover dotted versus underscored modules, leading
  and repeated underscores, multi-digit lengths, case distinctions, C keywords and escape-like spellings.
- Run the existing nominal regressions, foreign C linking against the public runtime header, Stage 2 emitter and codegen
  tests, and `make triple-test`. Inspect changed goldens individually and run traces for the Stage 2 name builder and
  ARC-bearing globals.
