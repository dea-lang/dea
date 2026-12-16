# Bug Fix Plan

## Improve L0 semantic error recovery and literal spans

- Date: 2026-12-16
- Status: Draft
- Title: Preserve valid bindings, highlight whole literals and recover from independent errors in both L0 stages
- Kind: Bug Fix
- Severity: Medium
- Stage: Shared
- Subsystem: Name and signature resolution, expression checking, cycle detection and diagnostic spans
- Modules:
  - `l0/compiler/stage1_py/l0_name_resolver.py`, `l0/compiler/stage1_py/l0_signatures.py`
  - `l0/compiler/stage1_py/l0_expr_types.py`, `l0/compiler/stage1_py/l0_analysis.py`
  - `l0/compiler/stage1_py/l0_lexer.py`, `l0/compiler/stage1_py/l0_parser.py`
  - `l0/compiler/stage2_l0/src/name_resolver.l0`, `l0/compiler/stage2_l0/src/signatures.l0`
  - `l0/compiler/stage2_l0/src/type_resolve.l0`, `l0/compiler/stage2_l0/src/expr_types.l0`
  - `l0/compiler/stage2_l0/src/expr_types/initializers.l0`, `l0/compiler/stage2_l0/src/sem_context.l0`
  - `l0/compiler/stage2_l0/src/lexer.l0`, `l0/compiler/stage2_l0/src/parser/shared.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/integration/test_toplet.py`,
    `l0/compiler/stage1_py/tests/signatures/test_signatures.py`
  - `l0/compiler/stage1_py/tests/type_checker/test_type_checker_cycles.py`
  - `l0/compiler/stage1_py/tests/diagnostics/test_diagnostic_codes.py`,
    `l0/compiler/stage1_py/tests/parser/test_parser_recovery.py`
  - `l0/compiler/stage2_l0/tests/expr_types_test.l0`, `l0/compiler/stage2_l0/tests/signatures_test.l0`
  - `l0/compiler/stage2_l0/tests/parser_test.l0`, `l0/compiler/stage2_l0/tests/diagnostic_inventory_parity_test.py`
  - `l0/compiler/stage2_l0/tests/fixtures/typing/`, `l0/compiler/stage2_l0/tests/fixtures/semantics/`
- Related:
  - [l0/work/plans/bug-fixes/closed/2026-12-15-stage-diagnostic-parity-gaps-noref.md](closed/2026-12-15-stage-diagnostic-parity-gaps-noref.md)
  - [l0/docs/specs/compiler/diagnostic-format.md](../../../docs/specs/compiler/diagnostic-format.md)
  - [l0/docs/specs/compiler/diagnostic-code-policy.md](../../../docs/specs/compiler/diagnostic-code-policy.md)
  - [docs/specs/compiler/diagnostic-code-catalog.md](../../../../docs/specs/compiler/diagnostic-code-catalog.md)
  - [docs/decisions/0013-compiler-diagnostic-collection-parser-recovery-and-phase-barriers.md](../../../../docs/decisions/0013-compiler-diagnostic-collection-parser-recovery-and-phase-barriers.md)
  - [l0/docs/decisions/0026-stage2-semantic-result-and-pass-ordering.md](../../../docs/decisions/0026-stage2-semantic-result-and-pass-ordering.md)
- Repro: Run each example below through both L0 compilers with `--check`.

## Summary

Both stages can agree on misleading diagnostics. A duplicate declaration can make a correct initializer appear wrong,
literal highlights omit part of the source and an invalid signature can obscure unrelated errors. These defects have
Medium severity because they impede diagnosis and require repeated edits and checks. The examples still fail
compilation.

## ADR Impact

- Decision: Keep one declaration and its own resolved type together during duplicate binding recovery.
  - Scope: L0
  - Disposition: New ADR
  - ADR: `l0/docs/decisions/`
  - Rationale: Name lookup, signature tables and initializer checking need a common rule for binding identity after a
    duplicate.
- Decision: Use physical source spelling and Unicode code-point columns for literal spans.
  - Scope: Shared
  - Disposition: Covered by ADR
  - ADR: `docs/decisions/0009-logical-lexer-error-recovery-tokens-and-codepoint-columns.md`
  - Rationale: Including the delimiters applies the existing source coordinate model and preserves lexer recovery spans.
- Decision: Continue semantic checking where the required declarations and types remain usable.
  - Scope: L0
  - Disposition: New ADR
  - ADR: `l0/docs/decisions/`
  - Rationale: Both implementations need the same rules for incomplete semantic results and safe downstream checks.
- Decision: Report each independent by-value type cycle once at a declaration in that cycle.
  - Scope: L0
  - Disposition: New ADR
  - ADR: `l0/docs/decisions/`
  - Rationale: Cycle membership determines both diagnostic ownership and which layout dependencies are unusable.

## Reproduction and current behavior

From `l0/`, build with `make install-dev-stage2`. For each example, put `module main;` on line 1 of a temporary
`main.l0` and the snippet starting on line 2. Set `root` to that file's directory. Run each command and inspect stderr.

```sh
./scripts/l0c --check -Rp "$root" main
./build/dea/bin/l0c-stage2 --check -Rp "$root" main
```

### Duplicate bindings

```l0
let value: int = 0;
let value: string = "text";
```

Both stages report `RES-0010` on line 3 and `TYP-0310` on line 2. Name resolution keeps the first declaration, while
signature resolution replaces the type with the last resolved type. This pairs the first initializer with the second
annotation.

### Literal spans

```l0
func bad() -> int { return "hello"; }
```

Both stages emit `TYP-0315` at line 2, column 28 with five carets. The quoted spelling occupies seven columns. Stage 1's
`_extend_span` and Stage 2's `ps_extend_span` measure the token text from the opening delimiter.

### Independent failures

```l0
func broken(x: Missing) -> int { return 0; }
func independent_error() -> int { return "wrong"; }
```

Both stages emit `SIG-0019`. Stage 1 also emits a location-free `TYP-0002` and the independent `TYP-0315`. Stage 2 skips
all function bodies when expression checking starts with semantic errors.

```l0
struct Dependent { a: A; }
struct A { b: B; }
struct B { a: A; }
struct C { c: C; }
```

Both stages emit a single `SIG-0040` at `Dependent`. Only `A` and `B` participate in the first cycle. The self-cycle at
`C` goes unreported.

## Approach

1. **Preserve the first valid binding.** Diagnose every later definition with `RES-0010`. For repeated module-level
   `let` declarations, keep the first declaration with a successfully resolved or inferred type and use its own
   initializer. If the first type fails, retain that error and use the first later resolvable pair only for recovery. If
   none resolves, mark the binding unavailable. A failed initializer still receives its own diagnostic. Never replace a
   usable type or rebind an imported symbol because a later duplicate has another type. Check collisions across
   declaration kinds and preserve local shadowing rules.
2. **Measure complete spellings.** Derive exclusive ends from the physical token range, including both quotes, escapes
   and numeric prefixes. Preserve code-point columns and byte offsets separately. Cover expressions ending in a literal
   as well as standalone tokens. Keep decoded values, malformed-token recovery spans and parser synchronization intact.
   Check existing parser diagnostics for double counting of delimiters.
3. **Recover by dependency.** After a clean parse, track failed declarations and the facts that later checks need. Skip
   bodies with unusable signatures. A valid signature remains usable by callers even if its body has errors. Continue
   checking independent functions, modules, initializers and expressions. At a failed dependency, suppress only
   diagnostics that require the missing type. Keep independent argument errors and real unresolved alias uses. Reserve
   `TYP-0002` for unexpected missing internal state. Keep Stage 2 ownership in `AnalysisResult` and release all partial
   tables through its cleanup path.
4. **Identify actual cycles.** Compute strongly connected components of the resolved by-value graph. Include struct
   fields, enum payloads and inline nullable values. Stop at pointers. Report one `SIG-0040` per cyclic component,
   including self-edges, in deterministic module and declaration order. Anchor it at a member and show a real dependency
   path. Mark downstream layouts unavailable without blaming their declarations for the cycle. Keep alias recursion
   separate and retain `SIG-0020` at the participating aliases.

Specify expected diagnostics in focused tests first. Implement each change in Stage 1 and Stage 2 together and update
the L0 documentation in the same change. The live catalog already covers these errors. No new diagnostic codes or
reservations are planned. Recheck the catalog at implementation time if a distinct diagnostic condition emerges.

## Scope and compatibility

Limit the work to L0 diagnostics and recovery. Preserve the existing frontend gate after lexer or parser errors, the
backend gate after any error, warning-only success, valid-program semantics, C ABI and CLI format. Exclude language
extensions, changes to other levels and terminal display-width calculations.

## Verification criteria

- The duplicate example emits only `RES-0010`. In `typing_toplet_initializer_err`, retain the independent `TYP-0310` on
  line 9 and the duplicate on line 14. Remove the false mismatch on line 13. Cover three declarations, an unresolved
  first type, no usable type, inferred types and qualified access from another module.
- Require the literal example to span `[28, 35)` on line 2. Assert raw start and end coordinates and rendered widths for
  empty strings, escaped quotes, multibyte text, byte literals, numeric spellings and enclosing expressions.
- Require exactly `SIG-0019` and `TYP-0315` in the independent-function example. Check dependent calls, unrelated errors
  in imported modules, warnings and valid controls. Require two `SIG-0040` reports at `A` and `C` in the cycle example.
  Test multiple cycles in one component, disjoint components, mixed struct and enum cycles, aliases and legal pointer
  recursion. Repeat with varied import order and hash seeds.
- Extend the fixture inventory comparison and retain explicit expected results so shared mistakes fail tests. Compare
  exit statuses, codes, severities, multiplicities and locations. Verify `--gen` emits no C on errors and that clean and
  warning-only controls still compile as C99.
- Run `make test-extended` from `l0/`, including both stages, triple bootstrap, examples, workflows and the Stage 2
  trace sweep. Require zero leaked objects or strings on the new recovery paths.
