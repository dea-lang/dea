# Bug Fix Plan

## Prevent string-vector cleanup through the generic API

- Date: 2026-12-15
- Status: Draft
- Title: Prevent generic clear and free operations from bypassing StringVector ownership in L0 and L1
- Kind: Bug Fix
- Severity: Medium
- Scope: Shared
- Targets:
  - L0 Stage 1 (L0 std.vector)
  - L0 Stage 2 (L0 std.vector)
  - L1 canonical compiler (L1 std.vector)
- Origin: Reproduce misuse with the L0 library under Stage 1 and select an enforceable library contract there.
- Porting rule: Validate the same L0 source through Stage 2. Carry the ownership guarantee into the L1 library with
  L1-owned target tests.
- Target status:
  - L0 Stage 1 (L0 std.vector): Pending
  - L0 Stage 2 (L0 std.vector): Pending
  - L1 canonical compiler (L1 std.vector): Pending
- Subsystem: Standard library containers, raw storage and string ARC
- Modules:
  - `l0/compiler/shared/l0/stdlib/std/vector.l0`
  - `l1/compiler/shared/l1/stdlib/std/vector.l1`
- Test modules:
  - `l0/compiler/stage1_py/tests/backend/test_trace_arc.py`
  - `l0/compiler/stage2_l0/tests/string_vector_test.l0`, `l0/compiler/stage2_l0/tests/vector_test.l0`
  - `l1/compiler/tests/vector_aliasing_test.py`, `l1/compiler/tests/vector_logical_bounds_test.py`
  - `l1/compiler/tests/string_vector_test.l0`
- Related:
  - [l0/docs/reference/ownership.md](../../../l0/docs/reference/ownership.md)
  - [l1/docs/reference/ownership.md](../../../l1/docs/reference/ownership.md)
  - [docs/decisions/0002-arc-ownership-model.md](../../../docs/decisions/0002-arc-ownership-model.md)
- Repro: Pass a populated `StringVector*` to `vec_free` or `vec_clear` instead of its string-aware operation.

## Summary

The severity is Medium because ordinary calls can discard owned string references through a type-correct generic
operation. This is misuse of the existing cleanup contract. Callers can already avoid it with `sv_free` and `sv_clear`.
The risk concerns retained heap strings and grows with repeated misuse.

## ADR Impact

- Decision: How should the vector API enforce string-aware destruction while allowing raw storage operations?
  - Scope: Shared
  - Disposition: Pending
  - ADR: None
  - Rationale: Nominal separation and ownership-aware cleanup have different compatibility costs. Determine whether the
    public type or storage contract must change before selecting the disposition.

## Review evidence

```text
module cleanup_probe;
import std.vector;

func main() -> int {
    let words = sv_create(2);
    sv_push(words, "De" + "a");
    vec_free(words);
    return 0;
}
```

L0 Stage 1 accepted the example in memory. Both libraries declare `type StringVector = VectorBase;`. By inspection,
`vec_free` frees the backing array and drops the vector, while `vec_clear` resizes storage and resets the length. Only
`sv_free` and `sv_clear` visit live slots and release each string before delegating. The alias permits bypassing that
step. The review did not measure a leak. Confirm the runtime effect separately in each target, including whether the
concatenation allocates.

## Scope and approach

1. Compare the example with `sv_free(words)` and with `vec_clear(words)` followed by `sv_free(words)`. Include an
   input-dependent concatenation that demonstrably allocates. Trace the vector's reference separately from the caller's
   temporary.
2. Inventory callers, including bootstrap helpers, `sv_sort`, map key lists, set conversions and split results. Identify
   uses of generic size, reserve, indexing, push and storage operations that must remain possible. Check aliases passed
   through another function.
3. Prototype a distinct owning wrapper with explicit access to its backing vector, or carry reliable cleanup information
   into generic operations. Compare source, layout and bootstrap impact. Require rejection before destructive use or
   correct release exactly once, including when `sv_*` delegates internally. Element size and local variable names
   cannot identify ownership.
4. Preserve plain vectors of bytes, integers and borrowed pointers, including raw buffers with the same stride as
   strings. Keep the low-level storage contract explicit. Document the selected boundary and migration in both library
   references. Exclude general alias-type changes, compiler special cases keyed to API spelling and a redesign of ARC.

A nominal wrapper can use the existing `TYP-0312` argument mismatch. A library cleanup path needs no new compiler
diagnostic. No code reservation is proposed.

## Verification criteria

- With fresh compilers, both generic misuse cases must fail predictably before losing references or perform safe
  cleanup. An accepted call that silently skips owned slots fails the test. Verify ordinary `sv_clear`, reuse, repeated
  clear, growth, sorting, empty vectors and final `sv_free`.
- Compile and run positive programs with a shared dynamic string in multiple slots and a separate live owner. Verify the
  survivor after clear and check one release per slot. Run `--trace-arc --trace-memory` and the owning level's analyzer.
  Require zero leaked strings and objects, no stale references and no duplicate releases on successful paths.
- Exercise L0 Stage 1 trace tests, Stage 2 vector and trace tests and the bootstrap build. For L1 compile and trace real
  `.l1` children using its own `std.vector`. The `.l0` compiler tests alone exercise the bootstrap library. Preserve
  generic vector bounds and aliasing regressions.
