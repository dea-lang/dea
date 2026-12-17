# Diagnostic Code Policy

Version: 2026-12-17

Normative L0 Stage 1/Stage 2 supplement for compiler diagnostic-code assignment and reuse.

## Related Docs

- [docs/specs/compiler/diagnostic-code-catalog.md](../../../../docs/specs/compiler/diagnostic-code-catalog.md):
  normative shared registry of diagnostic code identifiers, levels, and meanings.
- [diagnostic-format.md](diagnostic-format.md): output rendering format for diagnostics.
- [stage1-contract.md](stage1-contract.md): Stage 1 compiler contract and stable external behavior.

This document supplements the shared diagnostic code catalog by defining how L0 Stage 2 reuses or allocates codes
relative to the L0 Stage 1 oracle.

## Core Rule

For any Stage 2 condition that is equivalent to an existing Stage 1 condition, Stage 2 MUST reuse the exact same
diagnostic code.

This applies to all diagnostic families, including internal compiler errors (`ICE-xxxx`).

## Equivalent Condition

An equivalent condition is defined by semantic meaning or invariant, not by implementation site.

Equivalent examples:

- the same parser rejection,
- the same signature or type-checking failure,
- the same backend invariant failure during equivalent lowering,
- the same CLI-mode failure with the same user-visible meaning.

Non-equivalent examples:

- a Stage 2-only NYI mode with no Stage 1 counterpart,
- a new implementation invariant introduced only by Stage 2 architecture,
- a new behavior added after Stage 1 feature freeze.

## Reuse Rules

1. Stage 2 MUST reuse the exact Stage 1 `XXX-NNNN` code for equivalent conditions.
2. Stage 2 MUST NOT repurpose an existing Stage 1 code with a different meaning.
3. Family parity alone is insufficient; `TYP-*` or `ICE-*` similarity does not satisfy this policy.
4. If no Stage 1 equivalent exists, Stage 2 MAY introduce a new code, provided it is unused across the repository.

## Semantic recovery

After a clean parse, both stages check each declaration using the facts available for that declaration. Any error still
prevents code generation. Warnings alone permit it.

- Report `RES-0010` on every duplicate module declaration. The first declaration determines the symbol kind. For
  repeated module-level `let` bindings, retain the first successfully resolved or inferred type together with its own
  initializer. Preserve earlier resolution errors. A mismatch in that initializer remains an error even if a later
  declaration would type-check. If no type resolves, the binding is unavailable. Qualified and open imports see the same
  selected declaration.
- Skip a function body if its signature cannot resolve or needs an unavailable inline layout. Reserve `TYP-0002` for
  unexpectedly missing internal signature state. A body error leaves its resolved signature usable by callers. For a
  call without a usable signature, check the argument expressions independently and suppress checks requiring the
  missing signature. An inferred local depending on an unavailable value retains its name for recovery.
- Report `SIG-0020` at each participating alias. An expression naming an unresolved alias still receives `TYP-0270` at
  the use. Separately, report `SIG-0040` once per cyclic strongly connected component of the inline layout graph. Struct
  fields, enum payloads and nullable inline values contribute edges. Pointers end the dependency. Select the earliest
  member by module name and then declaration order, and show a closed path through it. Incomplete layouts, cycles and
  their inline dependents are unavailable. A declaration that only depends on a cycle gets no cycle report.

## Checking semantic diagnostics

`make test-stage2` runs
[l0/compiler/stage2_l0/tests/diagnostic_inventory_parity_test.py](../../../compiler/stage2_l0/tests/diagnostic_inventory_parity_test.py)
from `l0/`. It compares both compilers on each top-level typing and semantics fixture. The comparison preserves repeated
reports and checks the exit status, severity, code, source file, starting line and column, and visible caret width. For
a multiline span, the CLI shows only the first line. The separate trigger and message tests cover code presence and
selected wording. The recovery fixtures also specify the expected diagnostics independently of both compilers.

## ICE Rule

`ICE-xxxx` codes are part of the same parity contract.

When Stage 2 ports a Stage 1 backend or emitter invariant:

- reuse the Stage 1 `ICE-xxxx` number if the invariant is equivalent,
- allocate a new unused `ICE-xxxx` number only if the invariant is genuinely Stage 2-only,
- never reuse a Stage 1 ICE number for a different invariant.

## Search and Allocation

Before assigning or changing a diagnostic code, search Stage 1, Stage 2, tests, and docs:

```bash
rg -n 'XXX-NNNN' compiler/stage1_py compiler/stage2_l0 docs
```

The search result is the registry of existing meaning. Code allocation is invalid if the same numeric code is already
used with a different meaning elsewhere in the repository.

## Examples

- Valid reuse: `L0C-9510` in Stage 2 for the same compile-mode NYI condition implemented by Stage 1.
- Invalid reuse: assigning Stage 2 `ICE-1300` to a new emitter precondition if Stage 1 already uses `ICE-1300` for a
  different backend invariant.
