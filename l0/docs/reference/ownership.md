# L0 Ownership and Memory Management Reference

Version: 2026-12-31

This document describes how ownership works in L0 today, covering:

- **`new` / `drop`**: heap object allocation and deallocation.
- **ARC-managed `string`**: reference-counted string values.
- **Container ownership**: how stdlib containers manage the elements they store.
- **`string?` unwrap**: what happens when you write `opt as string` to extract a value from an optional.

## Scope and Status

- The ground truth is the **current implementation**: Stage 1 backend lowering, Stage 2 backend lowering and driver
  paths for `--gen`, `--build`, and `--run`, and the current stdlib/runtime.
- When Stage 1 and Stage 2 wording diverge, treat Stage 1 as the oracle and Stage 2 parity failures as bugs.
- If runtime or codegen behavior differs from this document, treat it as a bug and report it.

## 1. Ownership Model at a Glance

L0 uses four cooperating lifetime systems:

1. **`new` / `drop`** for heap-allocated objects.
2. **Raw allocation** via `rt_alloc` / `rt_calloc` / `rt_realloc` / `rt_free`.
3. **ARC** (automatic reference counting) for `string` values, via `rt_string_retain` / `rt_string_release`.
4. **Container-level ownership** rules that govern elements stored inside stdlib collections.

These systems are deliberately separate:

- Generated drop cleanup releases only memory that `new` allocated. It does **not** recursively walk unrelated child
  pointers.
- `rt_free` and `rt_realloc` accept only raw allocations, never `new`, ARC, static, or registered foreign storage.
- `rt_string_release` frees a string's payload when its refcount reaches zero. It does **not** free `new`-allocated
  object memory.

## 2. Normative Rules Matrix

| Operation                                                                   | Ownership result                      | What you need to do                                                                                                |
| --------------------------------------------------------------------------- | ------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| `let p = new T(...)`                                                        | Caller owns the heap object           | Call `drop p` exactly once, unless you explicitly transfer ownership elsewhere.                                    |
| Normal L0 assignment of a `string` (`dst = s`, `*dest = val`, field assign) | Destination takes a managed reference | The compiler emits retain/release automatically. Do **not** add manual retain/release around ordinary assignments. |
| Removing or clearing string entries from raw storage                        | Container owns stored strings         | Call `rt_string_release` on each owned string **before** zeroing or removing the storage.                          |
| Byte-copy move (`rt_memcpy`) of string-bearing data                         | Ownership moves with the bytes        | Do **not** release the moved-from slot again; the destination is now the sole owner.                               |
| Bulk zero (`rt_memset`, `arr_zap`) on string-bearing storage                | Zeroing bypasses ARC                  | Release owned strings **first**, then zero.                                                                        |
| `string` returned by value from a container helper                          | Caller receives a managed value       | Follow normal ARC lifetime. Avoid compensating manual releases unless you are crossing a raw-memory boundary.      |
| `return local_var` (where `local_var` is owned)                             | Ownership moves to caller             | The compiler skips local cleanup for the returned variable (move optimization).                                    |
| `return expr` (non-local or non-owned)                                      | Caller receives a managed reference   | The compiler retains the result before scope cleanup runs.                                                         |

## 3. `new` / `drop` Semantics

An allocation without an initializer (`new T` or `new T()`) requires a valid zero default for `T`. Aliases use their
resolved type. A struct needs a default for every field. For an embedded enum, the zero tag selects the first variant,
so only that variant's payload needs defaults. An enum with no variants has no default. Direct enum allocation still
requires a variant.

Non-null pointers have no default. For `struct Slot { value: int*; }`, use `new Slot(p)` with a live pointer.
`new Slot()` fails during analysis with `TYP-0284`. An optional defaults to absence even when the payload has no
default. Both `int*?` and `Slot?` can therefore be omitted in a zero-initialized object.

How it lowers at runtime:

- `new` lowers to `_rt_alloc_obj(bytes)`.
- `drop` lowers to a sized begin/finish protocol. The begin helper validates exact-base `new` provenance, live state,
  pointee extent, and alignment before generated field cleanup; the finish helper releases the allocation.
- `new Struct` and `new Struct()` zero-initialize one heap object when all fields allow it.
- `new Struct(args...)` allocates one heap object and initializes fields positionally; when arguments are present, the
  constructor requires full struct-field arity.
- `new Variant(args...)` allocates the owning enum object initialized to that specific variant.
- The `drop` statement accepts both standard pointers (`T*`) and nullable pointers (`T*?`).
- Dropping `null` is a safe no-op (e.g. `drop p` where `p` is `null` does nothing).
- Dropping a pointer that was not allocated by `new` triggers a runtime panic.
- Before generated cleanup dereferences a pointee, the backend validates that the pointer is still registered as a `new`
  allocation. This makes stale `drop` failures deterministic even when cleanup must release ARC fields first.

Between drop begin and finish, the compiler releases ARC data owned by the pointee.

- If the struct/enum has ARC fields (e.g. `string` members), the current backends insert `rt_string_release` calls for
  those fields before freeing the object.
- For `type S = string?;`, dropping a slot allocated with `new S(value)` releases the string when `value` is present.
  Dropping a slot allocated with `new S(null)` frees only the slot.
- Pointer fields that own **separate** heap objects are **not** cleaned up automatically. You must free or drop children
  explicitly before dropping the parent.

**Rule of thumb:** if your struct owns child pointers, clean them up yourself before `drop`.

### Raw and foreign memory boundaries

Passing a pointer through `void*` leaves its owner and release method unchanged. Audit every `as T*` recovery from raw
storage in L0. Check the actual type, lifetime, alignment, accessible size and permission to read or write. Recovering a
different type can bypass the compiler's checks on writable aliases. Even a live allocation of the right size can hold
the wrong type. For examples and the conversion rules, see [l0/docs/reference/grammar.md][pointer-conversions].

Raw allocations and `new` allocations are intentionally different ownership families. Use `rt_free`/`rt_realloc` only
for pointers returned by `rt_alloc`, `rt_calloc`, or `rt_realloc`; use `drop` only for pointers returned by `new`.
Cross-family release is a checked-runtime error.

Storage owned by external C code is untracked until it is explicitly registered with
`rt_register_foreign(ptr, bytes, read_only)`. Registration supplies an accessible lifetime and extent to checked pointer
operations but does not transfer ownership. Call `rt_unregister_foreign(ptr)` before the external lifetime ends; it
removes tracking and never frees the payload. Later access fails as unregistered in the fully checked runtime;
`--check-basic` retains its general hash-miss-as-untracked behavior. In checked modes, identical live registrations are
idempotent, while conflicting registrations or invalid unregistration panic. Registered foreign storage cannot be
dropped, freed, or reallocated by the checked Dea runtime; unchecked mode validates basic registration arguments but
keeps no registration state.

## 4. ARC `string` Semantics

Every `string` value is reference-counted:

- `rt_string_retain` increments the refcount (no-op for static/literal strings).
- `rt_string_release` decrements the refcount and frees the payload when it reaches zero (no-op for statics).

In practice:

- Most ordinary L0 code never needs manual retain/release: the compiler balances ARC automatically on assignments and
  copies.
- Manual retain/release is reserved for **low-level container internals** and **raw-memory boundaries** (see section 7).

### ARC assignment replacement semantics

Ordinary assignment to an ARC-managed destination is a slot replacement operation.

That rule applies to:

- local `string` variables
- struct or enum string fields
- dereferenced pointer destinations
- other ordinary assignment destinations whose type is `string`

Replacement proceeds in this order.

1. Select the destination once and perform its required checks without reading the final occupant.
2. Evaluate and convert the incoming value. Secure its ARC references before releasing anything in the slot.
3. Revalidate the selected storage after possible invalidation, before reading or releasing its contents.
4. Release the **current** occupant once, transfer the incoming value and clean up remaining temporary owners.

In `*p = replace_and_return(p)`, the call may replace A with B and return C. The call releases A. The outer assignment
releases B and installs C. If the right-hand side propagates absence, the inner write survives and the outer assignment
does not touch the slot again.

This means self-referential ARC assignments are valid ordinary code. For example:

```dea
name = name + "." + suffix;
```

must behave as though the old `name` value remains live while the right-hand side is evaluated, then the destination
slot is replaced exactly once by the newly computed string.

Likewise, replacing one owned string value with another is valid ordinary code:

```dea
let s = "";
s = build_name();
```

and:

```dea
let exe_path = default_exe_path();
if (opts.output != null) {
    exe_path = opts.output as string;
}
```

These forms must work without manual retain/release and without restoring clone-like helper functions. If generated code
or runtime behavior differs from this contract, treat it as a compiler bug.

### Lifetime of a selected location

In checked modes a recognized backing allocation or foreign registration must stay continuously live through each
required access. Freeing, dropping, unregistering or successfully reallocating it ends that identity, even if the same
address is used again. Repeating an identical live registration preserves it. Selecting a pointer to a separately
allocated child makes that child the relevant backing. Releasing its former parent need not invalidate the child.

Full checking recognizes both base and interior addresses. `--check-basic` protects known owners but can miss a newly
encountered interior pointer. A lookup miss leaves lifetime obligations with the caller. `--unchecked` omits tracking.
The check does not pin memory or recover history lost before selection.

### Call arguments, by-value parameters and pattern bindings

The caller keeps each borrowed ARC value alive from its evaluation through later arguments, the call and the callee's
cleanup. In `replace(p, *p)`, overwriting `*p` inside `replace` cannot invalidate the original string passed as the
second argument. This applies even to the last argument and to functions whose bodies are unavailable. If a later
argument propagates absence, the caller cleans up the values already acquired.

An existing owner suffices when it covers the entire borrow. A local string can normally be passed directly. A read
through a pointer or from a module variable may need a retained copy. A retained ARC payload does not extend the
lifetime of a manually managed allocation containing it.

A read-only parameter borrows its value. A by-value parameter that can be replaced, in whole or through an embedded
field, acquires its own ARC references on entry. Updating `box.inner.text` therefore leaves the caller's copy intact. A
write through a pointer changes its pointee and gives the parameter no ownership of that pointee. A same-named local has
independent storage.

A `match` payload binding owns its ARC data from arm entry. Replacing either the binding or the source enum does not
invalidate the other. Each exit releases the arm's owners except for ownership transferred to the result. If a `with`
cleanup replaces a pending return, it also discards the saved result.

## 5. Optional Unwrap: `string?` to `string` via `opt as string`

When you have a `string?` (an optional string) and unwrap it with `opt as string`, the result is a plain `string` value.
The key ownership question is: **does the unwrapped value need an extra retain?**

**Short answer:** usually no.

The current backend lowering already handles this correctly. When you write:

```
let s: string = opt as string
```

the unwrapped string is ownership-stabilized: it is **not** tied to the optional's cleanup path, so it will not be
prematurely released when the optional goes out of scope.

The same applies to:

- Returning an unwrapped `string?` from a function.
- Passing an unwrapped `string?` into a container (e.g. `sv_push`).

Parentheses and chains of identity casts, unwrap casts, or `?` extraction preserve the source's borrowed-place
classification. A non-niche ARC `T -> T?` wrap remains an ownership-producing boundary and retains a borrowed payload
exactly once, including when its source is itself an unwrap or identity-cast chain. Further casts of that new owner
preserve its temporary ownership.

Adding multiple optional layers follows the same rule, including when the source is already optional. Copy and retain
using the complete natural source type before wrapping it in present outer layers. Preserve all existing absence tags.
Owned call results transfer into the wrappers; they do not acquire a second retain for each new layer. These rules also
apply to aggregates with ARC-managed fields. Implicit initialization, assignment, returns, constructors and heap
initialization use the same source ownership rules as explicit casts. At each ownership-producing boundary, copy a
borrowed source once before constructing any number of additional layers. Function arguments continue to borrow, with a
retained snapshot when later argument evaluation could replace the source.

**When would you need a manual retain?** Only if you are moving the unwrapped value across a **raw, non-assignment
boundary**, for example storing it via `rt_memcpy` into a manually managed buffer. In normal L0 code, you should not
need to add `rt_string_retain` after `opt as string`.

## 6. Container Ownership Contracts

### 6.1 `std.vector` / `StringVector`

`sv_create` returns a caller-owned `StringVector*`. Free it once with `sv_free`, including after `sv_clear`. Passing the
wrapper to `vec_clear` or `vec_free` is a type error.

- `sv_push` retains one reference per slot. The caller keeps its own reference even if the same string occurs more than
  once. Do not manually release a string to compensate for the push.
- `sv_remove_last` replaces the last live string with the static empty string through ARC assignment before reducing the
  length. This releases the old reference exactly once and leaves the slot safe to overwrite.
- `sv_clear` releases every slot this way, then resets the size to zero and capacity to one. Clearing an empty vector
  and pushing after clear are both valid. `sv_free` releases all live slots and destroys the storage and wrapper.

Low-level code may borrow `storage` for synchronous reads while the owner is live and unchanged. Never mutate, clear or
free that storage independently. The generic `vec_*` operations have no knowledge of string ownership.

### 6.2 `std.hashmap` (`spm` / `sim`)

- Map **keys** are ARC strings owned by the map.
- Insert/update retains the new key and releases any replaced key.
- Remove/clear/free release all occupied keys.
- Rehash moves keys by byte-copy (`rt_memcpy`); old storage is freed without additional per-key release.
- `spm_keys` / `sim_keys` return a **caller-owned** `StringVector*`; you must call `sv_free` on it.

Value ownership:

- `spm` values are `void*` and caller-managed; the map does **not** drop or free pointees.
- `sim` values are plain `int`.

### 6.3 `std.hashset` (`ss`)

- Set keys are ARC strings owned by the set.
- Add/remove/clear/free follow the same retain/release discipline as hashmap keys.
- Rehash uses byte-copy ownership transfer.
- `ss_to_vector` returns a **caller-owned** `StringVector*`; call `sv_free` when done.

### 6.4 `std.linear_map`

- `LinearMapBase` is byte-oriented and does **not** provide deep-ownership semantics on its own.
- ARC-aware specializations (`sslm`, `islm`) use assignment semantics for string fields and explicit release on
  remove/free paths.
- Swap-removal copies bytes to avoid extra assignment churn, but ownership rules still require explicit release when a
  slot is destroyed.

## 7. Manual `rt_string_{retain,release}`: When It's Required vs. Wrong

**Required** when:

1. You manage string-bearing storage through raw memory ops (`rt_memcpy`, `rt_memset`, slot zaps).
2. You implement container remove/clear/free loops over owned string slots.
3. You cross an explicit ownership boundary outside normal assignment semantics.

**Usually wrong** when:

1. You perform ordinary L0 assignment on ARC-managed fields or slots.
2. You use ARC-aware stdlib helpers that already handle ownership (`sv_*`, `sslm_*`, `islm_*`, map/set key APIs).

## 8. Control Flow and ARC Cleanup

Function calls borrow their arguments. When an owned string temporary is implicitly wrapped for a `string?` parameter,
the caller owns the converted temporary and releases its present payload after use. Passing an existing string local
through the same conversion preserves the local's ownership.

Comparisons borrow their operands for evaluation. An owned temporary consumed by a comparison is registered for normal
ARC cleanup, including a `string?` or ARC-bearing aggregate compared with `null` and a temporary string used in equality
or ordering. Binding a function result to a local first is not required for cleanup. Comparing an existing local or
field does not consume that binding, and pointer comparisons do not take ownership of the pointee.

Condition temporaries are released on either outgoing path before entering the selected branch or loop body. Each loop
evaluation creates and cleans its own temporaries; skipped `&&` and `||` operands are neither evaluated nor cleaned.
Comparisons used as ordinary boolean values register their owned operands in the surrounding scope for normal cleanup.
An ARC-bearing temporary aggregate used as a field-access base is also registered, so selecting one field does not lose
ownership of the other fields. A `for` update has its own temporary cleanup scope inside each loop iteration, while
header `break` and `continue` retain their enclosing-loop targets.

The compiler ensures that ARC-managed locals are only cleaned up if they were actually initialized on the current path.

- **`continue` in loops:** Cleanup only runs for variables declared within the current iteration body. The update step
  and loop condition are evaluated after iteration-scope cleanup.
- **`for` headers:** Initialization and update execute in the surrounding loop context. Header `break` / `continue`
  targets an enclosing loop, while body loop control targets the `for` itself. Condition-false and body-break exits
  release initialization-scope ARC values exactly once. A body fallthrough or `continue` reaches the update only if it
  survives cleanup. The checker still checks the types in an unreachable update and ignores dropped reads there.
- **Drop liveness:** A pointer binding is usable only when it is alive on every path reaching the use. Loop analysis
  meets entry with backedges at the head. A break contributes to exit only if it survives cleanup. For an omitted
  condition or literal `true` (including parentheses), a loop with such a break meets its breaks with entry. Otherwise
  the checker meets breaks with the settled head. A continue cannot directly reach the exit.
- `if`, `match`, and `case` alternatives start from the same incoming state and meet only reachable fallthrough states.
  A whole local assignment, including `(p) = value`, revives only the selected binding after a successful store. A
  qualified store cannot revive a same-named local. If either operand propagates absence, the registered `with` cleanups
  observe the state before replacement.
- Declarations in inline cleanup share a child scope in LIFO execution order. Each exit checks that scope independently.
  Bindings and expression types reflect only the registered prefix; an unregistered declaration cannot shadow a binding.
  A shadow declared there cannot revive or drop the outer binding. Only settled loop states contribute exits to
  enclosing cleanups and loops.
- **Propagation** runs cleanup with the binding state at the `?`. If a condition propagates, cleanup runs before either
  branch can revive a dropped pointer. The same rule applies in initializers, standalone expressions, `case` and `match`
  scrutinees, updates, return operands and nested cleanups. A loop condition sees the state after initialization and
  again after each iteration. If a `with` header item propagates, only earlier inline cleanups have been registered,
  even when the item is a `return`. A block cleanup runs even if the first item fails. A `?` in a skipped operand of
  `&&` or `||` creates no cleanup path. The checker recognizes Boolean literals, identity casts, negation, Boolean
  equality and inequality, and nested logical operators. A `?` inside intrinsic `sizeof` creates no cleanup path. When
  an operand might run, its propagation path still counts. Reusing the result of a Boolean proof never skips evaluation
  of the left operand or reuses the liveness state of an earlier loop iteration.
- **Early `return`:** All scopes up to the function top-level are cleaned in reverse order.
- A `return`, `break` or `continue` in a `with` header registers its own inline cleanup before leaving. Later items
  never register. Inline cleanup cannot read, assign or drop a skipped header binding, even when it is nullable
  (`TYP-0156`). Intrinsic `sizeof` needs only the operand type. In block cleanup a skipped nullable local starts as
  `null`. Reserving that slot leaves outer bindings visible to earlier header items and to the initializer of the new
  local.
- A type query leaves liveness unchanged. After `drop p`, `sizeof(*p)` accesses neither the pointer nor its pointee. An
  evaluated read still requires a completed assignment to revive `p`.
- A loop jump runs cleanup for each `with` it exits, from the inside out. The target loop sees the binding state after
  cleanup. A jump to a loop wholly inside the body leaves that `with` active.
- **`with` exit precedence:** Cleanup fallthrough resumes the pending exit. An abrupt cleanup replaces that exit, and
  inline cleanup runs in LIFO order until one statement transfers control. A cleanup's `break` or `continue` targets its
  nearest enclosing loop even when a pending return came from a loop inside the `with` body. The jump carries the
  binding state at that return, including any changes made by cleanup. A dropped pointer stays dropped until revived.
- **Move optimization:** Returning a local variable (`return x;`) skips its final `release` because ownership is
  transferred to the caller.

## 9. Stage 2 Lexer/Parser Ownership Patterns

Recommended pattern for temporary allocations:

```
with (let x = create() => free(x))
```

On successful ownership transfer into a result node, null out the local owner to prevent double cleanup.

Common examples:

- Temporary vectors in parser helpers.
- Token/vector cleanup helpers that release payload strings.
- AST free helpers that release nested containers before dropping nodes.

## 10. Bug Reporting and Trace Validation

If you observe behavior that contradicts this reference:

1. **Stop and report** immediately.
2. Provide a minimal `.l0` reproducer.
3. Include the generated C excerpt showing the retain/release/drop sequence.
4. Include trace logs and triage output.

Recommended commands:

```bash
./scripts/l0c ... --gen ...
./compiler/stage2_l0/scripts/run_test_trace.py <test-or-reproducer>
./compiler/stage2_l0/scripts/check_trace_log.py <stderr.log> --triage
```

For ownership-related Stage 2 changes, run the full finalization checks:

```bash
./compiler/stage2_l0/scripts/run_trace_tests.py
./compiler/stage2_l0/scripts/run_test_trace.py <test_name>
./compiler/stage2_l0/scripts/check_trace_log.py <stderr.log> --triage
```

Pass criteria:

- Analyzer exit code `0`.
- `leaked_object_ptrs=0`.
- `leaked_string_ptrs=0`.
- No definite trace or runtime errors.

## 11. Ground-Truth References

Primary source files:

- `l0/compiler/stage1_py/l0_backend_state.py`, `l0_backend_lifetime.py`, and `l0_backend_lowering.py`
- `l0/compiler/stage1_py/l0_c_cleanup.py`
- `l0/compiler/stage2_l0/src/backend/state.l0`, `backend/lifetime.l0`, and `backend/lowering.l0`
- `l0/compiler/stage2_l0/src/c_emitter/state.l0` and `c_emitter/lifetime.l0`
- `compiler/shared/l0/stdlib/std/vector.l0`
- `compiler/shared/l0/stdlib/std/hashmap.l0`
- `compiler/shared/l0/stdlib/std/hashset.l0`
- `compiler/shared/l0/stdlib/std/linear_map.l0`
- `compiler/shared/l0/stdlib/std/io.l0`
- `l0/compiler/stage2_l0/src/expr_types/state.l0`, `expr_types/liveness.l0`, and `expr_types/flow.l0`
- `compiler/stage2_l0/src/{tokens,lexer,parser,ast,scope_context}.l0`
- `compiler/shared/runtime/dea_rt.h` (public C declarations)
- `compiler/shared/runtime/l0_runtime.h`

Repro-style checks:

```bash
./scripts/l0c -Rp compiler/stage2_l0/tests -Rs compiler/shared/l0/stdlib --gen -o /tmp/map_test.c map_test
./scripts/l0c -Rp compiler/stage2_l0/tests -Rs compiler/shared/l0/stdlib --gen -o /tmp/hashmap_test.c hashmap_test
```

[pointer-conversions]: grammar.md#mutable-pointer-conversions
