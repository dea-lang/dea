# Bug Fix Plan

## Require valid defaults for non-null storage

- Date: 2026-12-15
- Status: Draft
- Title: Reject implicit initialization that creates invalid non-null values in L0 and L1
- Kind: Bug Fix
- Severity: Critical
- Scope: Shared
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: Define the default rule against the L0 Stage 1 allocation reproducer.
- Porting rule: Match the rule and diagnostics in Stage 2. Extend the same test to L1 callable types and fixed arrays.
- Target status:
  - L0 Stage 1: Pending
  - L0 Stage 2: Pending
  - L1 canonical compiler: Pending
- Subsystem: Expression typing, heap initialization, nullable injection and array padding
- Modules:
  - `l0/compiler/stage1_py/l0_check_expr.py`, `l0/compiler/stage1_py/l0_backend_lowering.py`
  - `l0/compiler/stage2_l0/src/expr_types/expr.l0`, `l0/compiler/stage2_l0/src/backend/lowering.l0`
  - `l1/compiler/src/expr_types/expr.l0`, `l1/compiler/src/backend/lower.l0`, `l1/compiler/src/backend/expr.l0`
- Test modules:
  - `l0/compiler/stage1_py/tests/backend/test_codegen_constructors.py`
  - `l0/compiler/stage1_py/tests/diagnostics/test_diagnostic_codes.py`
  - `l0/compiler/stage2_l0/tests/expr_types_test.l0`, `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`
  - `l1/compiler/tests/expr_types_test.l0`, `l1/compiler/tests/array_test.l0`, `l1/compiler/tests/backend_test.l0`
- Related:
  - [l0/docs/decisions/0007-nullability-and-casts.md](../../../l0/docs/decisions/0007-nullability-and-casts.md)
  - [l0/docs/reference/ownership.md](../../../l0/docs/reference/ownership.md)
  - [l1/docs/reference/ownership.md](../../../l1/docs/reference/ownership.md)
  - [l1/docs/decisions/0011-fixed-size-array-policy.md](../../../l1/docs/decisions/0011-fixed-size-array-policy.md)
- Repro: Generate C for `new Slot()` and inject its `int*` field into `int*?`.

## Summary

The severity is Critical because ordinary typed code can obtain a null pointer from a field declared non-null. A later
conversion that must produce a present optional can silently produce absence. A dereference or indirect call could
consume an invalid value.

## ADR Impact

- Decision: Require every implicitly initialized value to have a valid default for its resolved type.
  - Scope: Shared
  - Disposition: New ADR
  - ADR: `docs/decisions/`
  - Rationale: A recursive rule limits the documented zero-initialization guarantee and changes which allocations are
    legal across both levels.
- Decision: Permit omitted L1 array elements only when their element type admits a default.
  - Scope: L1
  - Disposition: Amend ADR
  - ADR: `l1/docs/decisions/0011-fixed-size-array-policy.md`
  - Rationale: The existing array decision promises zero padding for short literals without qualifying the element type.

## Review evidence

```text
module defaults;
struct Slot { value: int*; }

func main() -> int {
    let slot = new Slot();
    let item: int* = slot.value;
    let observed: int*? = item;
    drop slot;
    if (observed == null) { return 1; }
    return 0;
}
```

The local in-memory L0 Stage 1 review accepted this source. With no arguments the checker skips field checks and the
backend emits a zero-initialized C struct. Reading the field and injecting it into the nullable pointer uses a plain
pointer copy. The null representation therefore denotes absence. No native execution or exit status was observed. Source
inspection found analogous zero-initialization paths in Stage 2 and L1. Confirm their behavior with fresh compilers.

## Scope and approach

1. Define a predicate over resolved types. Follow aliases and by-value fields recursively. Accept a struct only if every
   field qualifies. A fixed array has a default exactly when its element type does. A non-null pointer has no default,
   regardless of its pointee. Apply that rule to plain and unsafe L1 function pointers, including `func() -> int?`. An
   outer optional defaults to absence without inspecting its inactive payload, including `int*?`, `Slot?` and
   `(func() -> int)?`.
2. Keep valid scalar, empty aggregate and string defaults. Check actual tag and active payload validity for embedded
   enums. Preserve explicit variant construction. Require an initializer where no valid default is defined. Terminate on
   already diagnosed type cycles and avoid dependent errors for unresolved layouts.
3. Check both `new T` and `new T()`, including pointer aliases and nested structs. For L1 check array allocation such as
   `new int*[2]()`, static and runtime contextual literals, nested rows and omitted tails. For example,
   `let a: int*[2] = [p];` omits a required pointer. Accept `[p, q]`, a valid explicit fill and optional elements. Apply
   the rule to omitted values only, after resolving literal versus fill context.
4. Reject at the omission before emission and identify the offending field or element path. Inventory bootstrap, stdlib,
   fixture and example uses before tightening the rule. Migrate affected constructions to full initializers or genuinely
   optional fields. Reconcile both ownership references and L1 padding guidance with the selected rule during
   implementation.

Do not change pointer representation, drop ownership, raw allocation APIs or unobservable compiler scratch storage.
Never substitute a dummy pointee or silently make a field nullable.

## Diagnostic-code planning

The [docs/specs/compiler/diagnostic-code-catalog.md](../../../docs/specs/compiler/diagnostic-code-catalog.md) has
openings in the existing typing ranges. Provisionally suggest `TYP-0284` for allocation without a valid default and
`TYP-0819` for omitted L1 array elements without a valid default. The latter is the last slot of the earlier array
range. Use one primary error per omission and preserve arity and explicit-initializer errors. Recheck both slots against
the live catalog and compiler registries at implementation, replacing any taken number. No new family or block is
needed.

## Verification criteria

- Both L0 stages and L1 reject the example, nested fields and aliased non-null storage under `--check` and `--gen` with
  matching primary diagnostics and no C output. Add L1 negatives for callable fields, zeroed arrays and partial inner
  rows.
- Compile and run positive C99 cases with `new Slot(p)` for a live allocated `p`, explicit null in optional storage,
  defaultable aggregates and complete arrays. Verify present injection, absence, element values and exactly one drop per
  allocation. Run ARC and memory traces on aggregate cleanup.
- Rebuild Stage 2 from Stage 1 and run `make triple-test` from `l0/`. From `l1/` rebuild the canonical compiler with
  that Stage 2 bootstrap and run the focused typing, array and backend tests plus examples. Each level owns its
  fixtures.
