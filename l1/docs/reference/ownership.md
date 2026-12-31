# L1 Ownership and Memory Management Reference

Version: 2026-12-31

This document describes how ownership works in current Dea/L1 bootstrap builds, covering:

- `new` / `drop` heap object lifetime
- ARC-managed `string`
- ownership rules for the copied L1 stdlib containers
- optional-string unwrap behavior

## Scope and Status

- The canonical `.l0` compiler in `compiler/` implements the documented contract with the owned L1 stdlib/runtime.
- Normal and trace validation exercise compiler implementation ownership and generated L1 program ownership separately.
- If runtime or codegen behavior differs from this document, treat that as a bug.

## 1. Ownership Model at a Glance

Deferred top-level initializers use the same temporary ownership rules as expressions in functions. Temporary owners
last through result acquisition and the store. Remaining temporaries are released before the next initializer. The
stored global owns its value independently until replacement or module finalization. Short-circuit operands acquire
owners only when evaluated.

L1 currently uses four cooperating lifetime systems:

1. `new` / `drop` for heap-allocated objects
2. raw allocation through `rt_alloc` / `rt_calloc` / `rt_realloc` / `rt_free`
3. ARC for `string`
4. container-level ownership rules inside stdlib collections

These systems are separate:

- generated drop cleanup releases only memory allocated by `new`
- `rt_free` and `rt_realloc` accept only raw allocations, never `new`, ARC, static, or registered foreign storage
- `rt_string_release` frees a string payload when its refcount reaches zero
- dropping an object does not recursively free unrelated child pointers for you

## 2. Normative Rules Matrix

| Operation                                                                   | Ownership result                      | What you need to do                                                                                            |
| --------------------------------------------------------------------------- | ------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| `let p = new T(...)`                                                        | Caller owns the heap object           | Call `drop p` exactly once unless you transfer ownership deliberately.                                         |
| Normal L1 assignment of a `string` (`dst = s`, `*dest = val`, field assign) | Destination takes a managed reference | The compiler emits retain/release automatically. Do not add manual retain/release around ordinary assignments. |
| Removing or clearing string entries from raw storage                        | Container owns stored strings         | Release owned strings before zeroing or removing the storage.                                                  |
| Byte-copy move (`rt_memcpy`) of string-bearing data                         | Ownership moves with the bytes        | Do not release the moved-from slot again.                                                                      |
| `string` returned by value from a container helper                          | Caller receives a managed value       | Follow normal ARC lifetime unless crossing a raw-memory boundary.                                              |
| `return local_var` where `local_var` is owned                               | Ownership moves to caller             | Backend may skip final cleanup for that binding.                                                               |
| `return expr` for a non-local/non-owned value                               | Caller receives a managed reference   | Backend retains the result before scope cleanup.                                                               |

## 3. `new` / `drop` Semantics

Omitting the initializer in `new T` or `new T()` requires a valid zero default for the resolved type. Check every struct
field, the element type of each fixed array and the first variant's payload for an embedded enum. The first variant has
tag zero. An enum with no variants has no default. Direct enum allocation still requires a variant.

Non-null object pointers and function pointers, including unsafe functions, require explicit initialization
(`TYP-0284`). For example, `func() -> int?` requires a callable even though its result is optional. An outer optional
such as `(func() -> int)?` or `int*?` defaults to absence without initializing its payload. The same rules apply to
aliases and nested fields.

Current lowering policy:

- `new` lowers to runtime allocation helpers
- `drop` lowers to a sized begin/finish protocol; begin validates exact-base `new` provenance, live state, pointee
  extent, and alignment before cleanup, and finish releases the allocation
- `new Struct` and `new Struct()` zero-initialize one object when all fields allow it
- `new Struct(args...)` allocates and initializes fields positionally
- `new Variant(args...)` allocates the owning enum object for that active variant
- `new T[N]` and `new T[N]()` zero-initialize one array wrapper when `T` has a valid default
- `new T[N]([ ... ])` and `new T[N](value)` use the same array literal and fill construction rules as stack array
  values; the fill value has element type `T`, which may itself be an array
- `drop` accepts both `T*` and `T*?`
- dropping `null` is a safe no-op

Before generated cleanup dereferences a pointee, the backend validates that the pointer is still registered as a `new`
allocation. This makes stale `drop` failures deterministic even when cleanup must release ARC fields or fixed-array
elements first.

Before calling the final drop helper, compiler-generated cleanup may release owned fields such as `string` members.
Pointer children with independent ownership are still your responsibility.

For an allocated optional, `drop` releases the payload when it is present and owns ARC data. Here `S` is an alias for
`string?` and `concat_s` comes from `std.string`.

```l1
let present = new S(concat_s("a", "b") as string?);
drop present;  // Releases the heap string, then frees its slot.
let empty: S = null;
let absent = new S(empty);
drop absent;   // Frees the slot without releasing a payload.
let missing: S*? = null;
drop missing;  // No slot to free.
```

An optional pointer payload borrows its pointee. Dropping a slot containing an `int*?` frees the slot and leaves the
pointed-to integer with its original owner.

### Raw and foreign memory boundaries

Passing a pointer through `void*` leaves its owner and release method unchanged. L1 requires `as T*` in an `unsafe`
block or `unsafe func` for recovery from raw storage. Check the actual type, lifetime, alignment, accessible size and
permission to read or write. Recovering a different type can bypass the compiler's checks on writable aliases. Even a
live allocation of the right size can hold the wrong type. For examples and the conversion rules, see
[l1/docs/reference/grammar.md][pointer-conversions].

Use `rt_free`/`rt_realloc` only for pointers returned by the raw allocation family, and use `drop` only for pointers
returned by `new`. Cross-family release is a checked-runtime error.

External C storage becomes accessible to checked generated pointers only after
`rt_register_foreign(ptr, bytes, read_only)`. Registration records its lifetime and extent without transferring
ownership. `rt_unregister_foreign(ptr)` removes tracking without freeing the payload, and must run before the external
lifetime ends. Later access fails as unregistered in the fully checked runtime; `--check-basic` retains its general
hash-miss-as-untracked behavior. In checked modes, identical live registrations are idempotent; conflicts and invalid
unregistration panic. Registered foreign storage cannot be dropped, freed, or reallocated by the checked Dea runtime;
unchecked mode validates basic registration arguments but keeps no registration state. Both registration calls,
`rt_free` and `rt_realloc` require an unsafe context in L1.

Fixed-size arrays are value types. Copying an array copies the full wrapper value; if the element type transitively
contains ARC-managed data, generated code retains copied elements and releases overwritten or leaving-scope elements.
Array cleanup runs elements in reverse index order, recursively applying the same rules to nested arrays, structs,
enums, nullable non-pointers, and `string`.

Slices (`T[]`) are non-owning views and carry no ownership. A slice descriptor is `{ dea_int len; T *data; }`, copied by
value with no retain, release, or cleanup for the descriptor itself; the underlying fixed array remains the sole owner
of the storage. Because slices never own their elements, they are restricted to locals, parameters, and call arguments
and may not be returned or stored in long-lived locations (see [design-decisions]). Passing, assigning, or copying a
slice emits only the descriptor copy. If the compiler materializes a fixed-array rvalue to back a slice, that backing
temporary is still an owned array and is cleaned up by the normal array rules when its element type transitively
contains ARC-managed data.

A view formed from an array location borrows the original storage, including a row or embedded field selected by a call.
Identity casts preserve this origin. Forming a mutable view of constant storage fails at the conversion, even if the
receiving function only reads its argument. Use a mutable array copy for independent storage.

A borrowed slice's backing must outlive its destination binding or storage, including indexed descriptor-array slots. L1
tracks direct aliases by binding identity and rejects shorter-lived or unprovable transfers before C emission
(`TYP-0818`). It does not use last-use analysis or permit a temporary invalid assignment followed by restoration.
Array/nullable/pointer wrappers and imported aliases cannot bypass the containment restrictions. Caller-owned descriptor
storage requires a separate lifetime proof from callee-local storage. For a nullable ARC array, bind an owning extracted
array before borrowing it; an unowned extraction carrier does not guarantee payload ownership under later replacement.
Explicit raw-pointer lifetime responsibilities remain unchanged.

An ordinary variadic call owns a compiler-materialized fixed array containing copies of its trailing arguments. That
array follows the same recursive retain and cleanup rules as any other `T[N]` value and remains alive through the call;
the callee receives only its `T[]` descriptor. Mutating the callee pack therefore does not mutate the original argument
places. A spread call `f(pack...)` forwards existing slice backing storage without copying, so mutations retain normal
slice aliasing behavior.

## 4. ARC `string` Semantics

Every runtime `string` value is reference-counted.

In normal code:

- ordinary assignments are ARC-balanced by the compiler
- local scope cleanup releases initialized owned values
- explicit retain/release calls are reserved for raw-memory boundaries and low-level container internals

## 4.1 ARC assignment replacement semantics

Ordinary assignment to an ARC-managed destination is a slot replacement operation.

That rule applies to:

- local `string` variables
- struct or enum string fields
- dereferenced pointer destinations
- raw-pointer indexed destinations such as `ptr[i]` inside an unsafe context
- fixed-size array element destinations such as `arr[i]`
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

Raw-pointer writes inherit that same slot-replacement rule. In checked builds, `ptr[i] = value` inside an unsafe context
still validates the pointer access dynamically before identifying the destination slot; in `--check-basic` builds it
keeps exact-base validation and hash-miss overflow/alignment checks; in `--unchecked` builds the access lowers directly
and relies on the programmer to establish valid access. Once the destination slot is identified, every mode must retain
the incoming ARC-managed value before releasing the overwritten contents of that slot.

### Lifetime of a selected location

In checked modes a recognized backing allocation or foreign registration must stay continuously live through each
required access. Freeing, dropping, unregistering or successfully reallocating it ends that identity, even if the same
address is used again. Repeating an identical live registration preserves it. Selecting a pointer to a separately
allocated child makes that child the relevant backing. Releasing its former parent need not invalidate the child.

Full checking recognizes both base and interior addresses. `--check-basic` protects known owners but can miss a newly
encountered interior pointer. A lookup miss leaves lifetime obligations with the caller. `--unchecked` omits tracking.
The check does not pin memory or recover history lost before selection.

For indexed operations this protection starts before an effectful index. Initially untracked slices, such as a view of a
local array, retain their ordinary lifetime requirements. An interior projection from a known enclosing allocation keeps
its identity even when a fresh basic lookup at the projected address would miss.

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

The same rule applies to fixed-array elements. Creating a mutable slice of a parameter's own array exposes that storage
to replacement and requires defensive ownership. A slice parameter still refers to its caller's backing. Passing an
array value alongside a view into it protects the original ARC elements throughout the call.

A `match` payload binding owns its ARC data from arm entry. Replacing either the binding or the source enum does not
invalidate the other. Each exit releases the arm's owners except for ownership transferred to the result. If a `with`
cleanup replaces a pending return, it also discards the saved result.

A returned fixed-array row owns copies of its ARC elements before cleanup runs. Replacing the source row in cleanup
leaves the pending result intact. Cleanup can instead return the replacement row or an earlier snapshot; either result
has ownership independent of both the source row and the abandoned return value.

## 5. Optional Unwrap

When you unwrap `string?` with `opt as string`, the resulting `string` is ownership-stabilized by the backend.

In ordinary L1 code, you should not need to add a compensating manual retain after `opt as string`.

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

## 6. Container Ownership Contracts

### `std.bytes` / `ByteBuffer`

- `create`, `with_capacity`, and `from_string` return opaque owned pointers; release each exactly once with
  `bytes::free`, normally through `with` cleanup.
- Pointer copies share one cleanup obligation. They do not retain the buffer or permit a second `free`; all aliases
  expire at cleanup. Callers cannot construct, dereference, inspect, or directly `drop` the opaque pointee.
- `append_range` copies borrowed input synchronously, and `append_buffer` copies source contents, including self-append
  across reallocation. Neither operation stores borrowed input or returns a view.
- `to_string` returns an independent ARC string, and `from_string` copies without retaining its input. Both preserve
  arbitrary bytes. Buffer mutation and cleanup cannot invalidate string copies.
- Shrink and clear retain capacity; later resize zeroes newly visible bytes. Clear is not secure erasure. Invalid
  sizes/ranges, length overflow, and allocation failure terminate execution rather than returning a partial result.
- `with_raw_range` is an unsafe synchronous borrow. It validates logical bounds, invokes the action exactly once even
  for an empty range, checks the returned progress, and preserves size/capacity without allocating context or results.
  The caller keeps both buffer and context resources live; context pointer copies do not transfer ownership or extend
  lifetime. The callback may access only the supplied bytes and must not retain a storage pointer or derived view in any
  result, context, global, object, or asynchronous work.
- During a range action, do not free or reallocate the buffer, structurally mutate it through aliases, or reenter its
  operations. Coordinate conflicting concurrent access externally. The callback type checks its unsafe signature but
  does not prove bounds, lifetimes, alias discipline, or diagnostic-schema pairing. No automatic pinning or rollback is
  provided; an empty range grants no byte access.

### `std.entropy` / `RandomBytesResult`

`fill` borrows a pre-sized `ByteBuffer` for the synchronous call and preserves its cleanup owner, logical size, and
capacity. A failed fill exposes its completed prefix and leaves the suffix unchanged. `random_bytes` returns one owned
buffer on success and frees partial storage before returning failure. Copies of a successful `RandomBytesResult` share
one cleanup obligation; extracted pointers borrow that owner. Call `free_random_bytes_result` exactly once, normally
through `with`, and do not separately free an extracted buffer. Cleanup expires every alias and does not promise secure
erasure. Context and result transport add no Dea heap allocation to `fill`.

### `std.temp` / temporary objects

A successful `TempFileResult` or `TempDirResult` owns one cleanup obligation. Copies share it. The path is an
ARC-managed string and can outlive the owner. The extracted file pointer borrows the owner. Calling `std.file::close`
retires the file and preserves its first close outcome, while the temporary owner retains the original identity.

Pass the complete result to `close_and_remove` or `remove_tree` once. Both helpers release their owner and invalidate
borrowed pointers even on failure. The returned diagnostic paths have ordinary ARC ownership. Retain the cleanup result
when reporting both a workload failure and any cleanup failure. Failed creation results can use the same scoped cleanup.
See [l1/docs/reference/standard-library.md](standard-library.md#stdtemp).

### `std.vector` / `StringVector`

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

### `std.hashmap`

- map keys are ARC strings owned by the map
- insert/update retains new keys and releases replaced keys
- remove/clear/free release all occupied keys
- `spm_keys` and `sim_keys` return caller-owned `StringVector*`

### `std.hashset`

- set keys are ARC strings owned by the set
- add/remove/clear/free follow the same retain/release discipline as map keys
- `ss_to_vector` returns caller-owned `StringVector*`

### `std.linear_map`

- `LinearMapBase` is byte-oriented and does not provide deep ownership on its own
- ARC-aware specializations release owned strings on remove/free paths

## 7. Manual `rt_string_retain` / `rt_string_release`

Manual retain/release is required when you:

1. manipulate string-bearing storage through raw memory operations
2. implement remove/clear/free loops for owned string slots
3. cross an ownership boundary outside ordinary assignment semantics

It is usually wrong when you:

1. perform ordinary assignment on ARC-managed fields or locals
2. use stdlib helpers that already own the ARC transitions for you

## 8. Control Flow and Cleanup

Comparisons borrow their operands for evaluation. An owned temporary consumed by a comparison is registered for normal
ARC cleanup, including a `string?` or ARC-bearing aggregate compared with `null` and a temporary string used in equality
or ordering. Binding a function result to a local first is not required for cleanup. Comparing an existing local or
field does not consume that binding, and pointer comparisons do not take ownership of the pointee.

Condition temporaries are released on either outgoing path before entering the selected branch or loop body. Each loop
evaluation creates and cleans its own temporaries; skipped `&&` and `||` operands are neither evaluated nor cleaned.
Comparisons used as ordinary boolean values register their owned operands in the surrounding scope for normal cleanup.
An ARC-bearing temporary aggregate used as a field or index base is also registered, so selecting one field or element
does not lose ownership of the others. A fresh array base is registered before evaluating its index, so an early `?`
exit from the index also cleans the array. Nested rows keep the enclosing array's ownership, and indexing a borrowed
array preserves its storage. A `for` update has its own temporary cleanup scope inside each loop iteration, while header
`break` and `continue` retain their enclosing-loop targets.

Optional-to-optional equality evaluates each operand exactly once. The backend captures the left operand before lowering
the right, retaining a borrowed ARC payload so right-hand evaluation cannot invalidate the captured value. Both operand
snapshots receive normal scope cleanup, including when the right operand returns early through `?`. Scalar optional
operands also use snapshots because the generated equality expression reads presence and payload separately.

Current compiler behavior:

- scope cleanup runs in reverse declaration order
- `continue` cleans only the current iteration body scope before control returns to the loop update/condition path
- `return`, `break`, and `expr?` early exits run pending `with` cleanup before ordinary owned-value cleanup
- direct return of an owned local may be treated as a move
- `for` initialization and update execute in the surrounding loop context; header `break` / `continue` targets an
  enclosing loop, while body loop control targets the `for` itself
- normal `for` condition-false and body-break exits clean initialization-scope ARC values exactly once
- a `for` update needs a body fallthrough or `continue` that survives cleanup. An unreachable update is still type
  checked. It contributes no dropped reads, startup dependencies or slice transfers
- loop entry and surviving backedges determine liveness at the head. The exit meets surviving breaks and the settled
  head when the condition can fail. For an omitted or proven true condition with a surviving break, only the breaks
  contribute. With no feasible exit the checker conservatively retains the head. A loop alone never proves a return
- `if`, `match`, and `case` alternatives start from the same incoming state and meet only reachable fallthrough states.
  A whole local assignment, including `(p) = value`, revives only the selected binding after a successful store. A
  qualified store cannot revive a same-named local. If either operand propagates absence, the registered `with` cleanups
  observe the state before replacement
- declarations in inline cleanup share a child scope in LIFO execution order. Each exit checks that scope independently.
  Bindings and expression types reflect only the registered prefix; an unregistered declaration cannot shadow a binding.
  A shadow declared there cannot revive or drop the outer binding. Only settled loop states contribute exits to
  enclosing cleanups and loops
- module startup checks reads and calls in every reachable cleanup prefix with those same bindings and expression types.
  A declaration in a later cleanup cannot hide a premature module read or change the signature of an earlier indirect
  call. Cleanup after an overriding transfer and header items after an early exit contribute no startup dependencies
- intrinsic `sizeof` and fixed-array `len` operands create no propagation path, startup dependency or slice lifetime
  transfer. Slice and string lengths evaluate their operands, as do calls through shadowing locals
- propagation runs cleanup with the binding state at the `?`. If a condition propagates, cleanup runs before either
  branch can revive a dropped pointer. The same rule applies in initializers, standalone expressions, `case` and `match`
  scrutinees, updates, return operands and nested cleanups. A loop condition sees the state after initialization and
  again after each iteration. If a `with` header item propagates, only earlier inline cleanups have been registered,
  even when the item is a `return`. A block cleanup runs even if the first item fails
- a `?` in a skipped operand of `&&` or `||` creates no cleanup path. The checker recognizes Boolean literals and named
  constants, identity casts, negation, Boolean equality and inequality, and nested logical operators. When the operand
  might run, its propagation path still counts
- a named Boolean gate in inline cleanup uses the declarations visible in the registered prefix. An unregistered cleanup
  shadow leaves the module constant visible. Local and mutable module values remain dynamic. A proof can be reused
  across loop iterations. Each evaluated read still uses the binding state on the current path
- inline cleanup runs in LIFO order. Only fallthrough reaches the next cleanup in the sequence. A transfer replaces the
  pending exit, even if both exits are returns. Slice lifetime checks follow the same paths and still check stores on
  the successful path through a propagating expression. A loop condition can propagate after initialization and after
  each completed update. An update that breaks or continues an enclosing loop carries the current slice backing to that
  loop's exit or next iteration
- a `return`, `break` or `continue` in a `with` header registers its own inline cleanup before leaving. Later items
  never register. Inline cleanup cannot read, assign or drop a skipped header binding, even when it is nullable
  (`TYP-0156`). Intrinsic `sizeof` and fixed-array `len` need only the operand type. In block cleanup a skipped nullable
  local starts as `null`. Reserving that slot leaves outer bindings visible to earlier header items and to the
  initializer of the new local
- a type query leaves liveness unchanged. After `drop p`, intrinsic `sizeof(*p)` and fixed-array `len(*p)` require only
  the type. Reading a string or slice length through `p` still requires a live pointer. When an array constructor can
  take either an outer literal or a broadcast row, only the selected initializer contributes reads. Two source uses in
  that initializer are checked independently in written order, even when named fields occupy different declaration
  slots. Each cleanup path checks those reads against its own incoming state
- a statically impossible `case` arm is type-checked but contributes no reads, slice transfers or loop jumps at runtime.
  Only a feasible fallthrough can resume the pending exit after dispatch
- a loop jump runs cleanup for each `with` it exits, from the inside out. The target loop sees the binding state after
  cleanup. A jump to a loop wholly inside the body leaves that `with` active
- a cleanup's `break` or `continue` targets its nearest enclosing loop even when a pending return came from a loop
  inside the `with` body. The jump carries the binding state at that return, including any changes made by cleanup. A
  dropped pointer stays dropped until revived
- a surviving `continue` reaches the update even when the body is a single unbraced statement. A `continue` in that
  update targets the enclosing loop and runs its update, including any required `drop`

## 9. Validation and Bug Reporting

For ownership issues, provide:

1. a minimal `.l1` reproducer
2. the generated C excerpt showing retain/release/drop order
3. trace logs when applicable

Useful local checks:

```bash
make use-dev
source build/dea/bin/l1-env.sh
l1c --gen examples/hello.l1
python compiler/scripts/run_trace_tests.py
```

## 10. Ground-Truth References

Primary implementation references:

- `compiler/src/backend/lower.l0`
- `compiler/src/backend/lifetime.l0`
- `compiler/src/c_emitter/lifetime.l0`
- `compiler/src/expr_types/liveness.l0`
- `compiler/src/expr_types/stmt.l0`
- `compiler/src/lexer.l0`
- `compiler/src/parser.l0`
- `compiler/shared/l1/stdlib/std/vector.l1`
- `compiler/shared/l1/stdlib/std/hashmap.l1`
- `compiler/shared/l1/stdlib/std/hashset.l1`
- `compiler/shared/l1/stdlib/std/linear_map.l1`
- `compiler/shared/runtime/include/dea_rt.h`

[design-decisions]: design-decisions.md
[pointer-conversions]: grammar.md#mutable-pointer-conversions
