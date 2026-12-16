# Bug Fix Plan

## Preserve qualified L0 value names in generated C

- Date: 2026-12-16
- Status: Completed
- Title: Prevent collisions between qualified function and top-level let symbols in both L0 C emitters
- Kind: Bug Fix
- Severity: High
- Stage: Shared
- Subsystem: C identifier encoding, declarations and cross-module references
- Modules:
  - `l0/compiler/stage1_py/l0_c_names.py`
  - `l0/compiler/stage2_l0/src/c_emitter/names.l0`
- Test modules:
  - `l0/tests/fixtures/qualified_value_names/`
  - `l0/compiler/stage1_py/tests/backend/test_driver_cross_module_runtime.py`
  - `l0/compiler/stage1_py/tests/backend/test_codegen_*.py`, `l0/compiler/stage1_py/tests/integration/test_byte_type.py`
  - `l0/compiler/stage1_py/tests/backend/test_runtime_public_header.py`
  - `l0/compiler/stage2_l0/tests/c_emitter_test.l0`, `l0/compiler/stage2_l0/tests/backend_test.l0`
  - `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`, `l0/compiler/stage2_l0/tests/l0c_codegen_test.py`
  - `l0/compiler/stage2_l0/tests/l0c_lib_test.l0`, `l0/compiler/stage2_l0/tests/l0c_stage2_toplet_test.py`
  - `l0/compiler/stage2_l0/tests/negation_runtime_test.py`
- Related:
  - [l0/work/plans/bug-fixes/closed/2026-11-21-qualified-c-type-name-mangling-noref.md](2026-11-21-qualified-c-type-name-mangling-noref.md)
  - [l0/docs/decisions/0011-c-emission-strategy.md](../../../../docs/decisions/0011-c-emission-strategy.md)
  - [l0/docs/reference/c-backend-design.md](../../../../docs/reference/c-backend-design.md)
- Repro: Import `net` and `net.http` and compile the generated C for calls to `net::http_parse()` and
  `net.http::parse()`.

## Summary

Both C emitters now preserve the module and local name boundaries for functions and globals. The severity is High
because distinct, explicitly qualified L0 declarations could prevent an otherwise valid program from compiling as C.
Changing the order of imports could not repair the collision.

## ADR Impact

- Decision: Extend component-preserving C name encoding to L0 module-level value symbols.
  - Scope: L0
  - Disposition: Amend ADR
  - ADR: `l0/docs/decisions/0011-c-emission-strategy.md`
  - Rationale: Generated function and global names are a documented convention visible to handwritten C. The encoding
    and compatibility boundary belong beside the nominal type rule.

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

The original review observed the function collision in Stage 1. Before the fix a freshly built Stage 2 reproduced it.
Both stages accepted `--check` and `--gen` in both import orders. Apple Clang 17 rejected the resulting duplicate
`l0_net_http_parse` definitions. Separate probes reproduced collisions between two `let` declarations, between a
function and a `let`, and between globals named `switch` and `l0_kw_switch`.

## Resolution

Both stages now use the nominal encoder for values. It joins the defining module components and local name with
underscores after `l0_`, prefixing each component that contains an underscore with its decimal ASCII byte length. The
three functions `net::http_parse`, `net.http::parse` and `net_http::parse` now emit `l0_net_10http_parse`,
`l0_net_http_parse` and `l0_8net_http_parse`. A global needs no extra C keyword escape because the complete name already
starts with `l0_`.

The declaration and lowering paths already call the shared name helpers for prototypes, definitions, calls, initialized
globals, reads, writes, cleanup and entry forwarding. The change leaves source lookup, diagnostics, local identifiers,
nominal encodings, the C entry point, runtime names and externs intact. Regenerate C, update handwritten references to
renamed generated functions and rebuild affected objects. The native negation harness uses the revised names. Of eight
Stage 2 backend goldens, only `null_forms_and_with` changed. Its diff renames four functions in prototypes, definitions
and calls.

## Verification

Run the regression from `l0/` with both compilers.

```sh
fixtures=tests/fixtures/qualified_value_names
for compiler in ./scripts/l0c ./build/dea/bin/l0c-stage2; do
    for entry in forward reverse_order; do
        "$compiler" --check -Rp "$fixtures" "$entry"
        "$compiler" --run --trace-arc --trace-memory -Rp "$fixtures" "$entry"
    done
done
```

- All four isolated probes returned 12 after C99 compilation in both stages and import orders. The shared fixture checks
  the same values and returns zero on success. Its duplicate imports of `parse` retain the expected `RES-0022` warning
  for unqualified lookup.
- Both stages emitted the same 11 qualified value names in both import orders. Repeating `--gen --no-line-directives`
  produced byte-identical C within and across stages for each value fixture entry. Apple Clang 17 and GCC 15 compiled
  and ran the value and nominal fixtures as C99. ARC and memory traces for each value run showed two allocated and two
  freed heap strings and zero leaked object or string pointers.
- A local probe combined 18 spellings in 16 modules, including leading and repeated underscores, case differences,
  keywords and multi-digit lengths. Both stages produced 288 distinct function and global names in each import order.
  Clang accepted the C99 output.
- Local L0 validation passed with `make test-stage1` (1,756 tests including public-header linking), `make test-stage2`
  (59 tests including the C goldens, native negation harness and triple bootstrap), `make test-stage2-trace` (34 checks
  with zero leaked objects or strings), `make check-examples` (eight examples) and `make test-workflows`.
