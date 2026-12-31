# L1 Language and Runtime Design Decisions

Version: 2026-12-31

This document records current design rationale and policy decisions for Dea/L1 as implemented by the bootstrap compiler.

Related docs:

- compiler structure and pass flow: [architecture.md](architecture.md)
- backend lowering details: [c-backend-design.md](c-backend-design.md)
- separate-compilation and standalone-link contract:
  [l1/docs/reference/separate-compilation.md](separate-compilation.md)
- ownership and cleanup rules: [ownership.md](ownership.md)
- standard library surface: [standard-library.md](standard-library.md)

## 1. Scope and Goals

The current L1 bootstrap language aims to be:

- small but expressive
- practical for constructing the next language level's compiler
- suitable for systems/runtime-oriented code
- explicit about safety boundaries
- portable through conservative C99 lowering

Policy: language-level behavior should avoid undefined behavior. Invalid programs should be rejected statically where
possible and otherwise fail in defined runtime ways.

## 2. Runtime Boundary Model

The current stack is intentionally layered:

1. L1 language and compiler
2. L1 stdlib modules under `compiler/shared/l1/stdlib/`
3. C runtime boundary through the public `compiler/shared/runtime/include/dea_rt.h` surface and derived native support
   from a matching managed profile, a caller-owned explicit profile, or an explicit runtime-library override

This keeps platform-specific behavior concentrated at the runtime boundary instead of leaking into core language
semantics.

Standalone `--link` preserves this boundary rather than asking the host linker to discover a runtime by library name.
For normal compiler families the driver selects the runtime variant and passes its archive by exact path. The ADR-0027
TinyCC compatibility carve-out instead permits the complete variant-matched raw runtime object set when TinyCC's object
format is incompatible with the platform archive. In managed mode, explicit runtime-library overrides take priority and
select the requested exact archive. An explicit profile instead supplies its recorded runtime and rejects
runtime-library overrides. See [l1/docs/reference/explicit-profiles.md](explicit-profiles.md). The TinyCC exception does
not make raw runtime objects the general public link contract.

## 3. Portability Policy

Generated code should stay within conservative C99 usage. Platform/compiler quirks belong in the runtime boundary, not
in the language definition.

Current policy also distinguishes between:

- conservative C99 usage that is acceptable as a lowering vehicle
- host/compiler behavior that is too vague to define L1 semantics directly

Where L1 semantics depend on properties not guaranteed uniformly by every C99 target, the backend must validate those
properties and reject unsupported targets rather than silently inheriting implementation-defined or underspecified host
behavior.

## 4. C ABI Naming Policy

Current L1 C ABI policy uses:

- `dea_*` for public generated/runtime C identifiers
- `DEA_*` for public generated/runtime preprocessor names
- `rt_*` for stable runtime API functions
- `_rt_*` for private runtime helpers

Historical `l0_*`, `L0_*`, `_l0_*`, and `_L0_*` names are not part of the current L1 ABI and should not be introduced in
new L1-emitted names. The emitter reserves both the historical prefixes and the current `dea` prefixes when mangling
user/source identifiers so generated C cannot collide with backend/runtime-owned namespaces.

The internal SipHash include now uses the level-local, future-neutral name `dea_siphash.h`, so L1 no longer carries a
legacy-prefixed include exception there.

## 4.1 Standalone Interface Authority

Standalone linking treats each verified sibling `.l1m` as the sole Dea semantic, entry, dependency, and lifecycle
authority. Its paired `.o` is an opaque native implementation payload passed by original path to the host toolchain.
This avoids a second semantic metadata format, format-specific object readers, generated retention anchors, and
exact-byte caller snapshots.

The reusable artifact remains a caller-trusted pair. No checksum or native symbol binds the files, so build systems must
create, copy, invalidate, replace, and keep them stable together. The accepted risk is that a mixed-generation pair may
fail interface validation, fail at the native link, or link successfully with incorrect behavior. All canonical L1
artifacts must be rebuilt after the authority change; there is no interface-format discriminator that makes old
import-free, non-entry interfaces reliably distinguishable.

The interface keeps three dependency views separate:

- `import module` records lifecycle-bearing direct source imports after stable first-occurrence canonicalization;
- `require` records providers exposed through the public surface;
- `link` records implementation-only provider symbols not already in `require`.

Only `import module` forms lifecycle edges. Every non-virtual semantic provider must be present in the explicit set and
transitively reachable through existing lifecycle edges, but that validation never invents an edge or object. The public
fingerprint remains a hash of exported declarations only; entry and every operational manifest stay outside it.

`--foreign-object` is a caller assertion that one regular-file path names a host-compatible relocatable input. Dea does
not inspect native bytes to prove format, architecture, symbols, absence of `main`, reserved-name cleanliness, or lack
of embedded linker controls. Those failures belong to captured host diagnostics. Archives, libraries, scripts, response
files, rpaths, and raw link arguments remain outside this relocatable-object option even when another explicit link
surface can represent them.

## 4.2 External Link Dependency Ownership

External host dependencies are explicit CLI or invoking-build-tool configuration. `-l`, `-L`, `--rpath` / `-Rr`, and
`--link-arg` / `-Cl` share one encounter-ordered stream with typed Dea and foreign objects, but they do not acquire Dea
module identity, lifecycle meaning, or `.l1m` dependency records. There is no package or per-binding library manifest.
This keeps the linker's order-sensitive inputs visible without making an early package-metadata design permanent.

A raw link argument is exactly one host compiler-driver word. It cannot bypass the typed object boundary with a direct
`.o` / `.obj` or hide arbitrary words in a response file. Archive and shared-library words remain available. Native
bytes themselves stay opaque, so linker controls already embedded by an external toolchain are outside Dea validation.

The selected Dea runtime is not an ambient `-l` dependency: its validated archive or TinyCC object set follows the user
stream by exact path. Rpath lowering is compiler-family-specific and unavailable where the driver has no documented
translation. This policy is recorded by
[ADR-0036](../decisions/0036-ordered-external-link-inputs-and-cli-only-dependency-ownership.md).

## 5. Future Evolution

Near-term L1 evolution should preserve the current bootstrap implementation and semantics unless a targeted bug fix or a
decision-complete feature addition requires a deliberate change.

The former L1 Stage 2 now belongs to L2. L1 retains one canonical compiler implemented in L0. Future L1 changes and any
subsequent L2 ports require deliberate feature placement; the split does not freeze L1.

## 6. Bootstrap Adaptation Strategy

L1 owns its compiler implementation, runtime, standard library, and reference documentation. L0 supplies the upstream
compiler used to build the `.l0` implementation; installed L1 operation does not require L0.

Compiler helpers and tests use L1-oriented names such as `l1c_*` and `l1c_lib_test` when their subject is L1, even
though their implementation language remains L0. Historical internal names may remain where they are compatibility
details rather than L1 language semantics. References describe the implemented L1 contract.

## 7. Pointer and Ownership Policy

Current bootstrap policy includes:

- pointer types and ordered pointer/nullable suffix constructor stacks (`T*`, `T*?`, `T?*`, `T??`)
- dereference (`*expr`)
- pointer field access through the current compiler's auto-deref behavior
- postfix pointer indexing syntax (`ptr[index]`) in expressions
- explicit `new` / `drop` for heap object lifetime
- ARC-managed `string`

Mutable pointers are invariant because writing through one alias must preserve what every other alias can read. The
compiler checks resolved pointee types before C emission. Runtime address checks alone cannot enforce this rule. See
[l1/docs/reference/grammar.md][pointer-conversions] for examples and
[docs/decisions/0033-mutable-pointer-invariance.md][pointer-decision] for the rationale.

Equality operators (`==` and `!=`) on same-type pointer operands compare by reference identity. This contrasts with
§16's explicit refusal of `string` identity equality, as heap pointers do not share string's potential for deduplication
or re-homing. Ordered pointer comparisons remain rejected, as address ordering is not defined in L1.

No design decision has been finalized yet on whether address-of (`&`) will become part of the L1 language surface.

Current bootstrap status:

- `&` is reserved in the current implementation and is not yet assigned address-of semantics
- postfix pointer indexing `ptr[index]` is accepted only inside `unsafe func` bodies or `unsafe` blocks and rejects
  nullable bases and `void*`. The integer offset must fit the runtime's signed `int` index in every pointer-checking
  mode
- ordinary pointer dereference (`*p`) and pointer field access remain available in safe code
- pointer erasure to `void*` is implicit. Recovery requires `as T*` inside an unsafe context, including for nullable
  pointers. The cast asserts the storage type without verifying it

An unsafe context leaves the runtime checking mode unchanged. In checked runtime builds, pointer dereference, pointer
field access, raw pointer indexing, and generated `drop` cleanup validate allocation provenance, access range,
writeability, and release state before touching storage. Raw allocations use `rt_free`/`rt_realloc`; `new` allocations
use the sized drop begin/finish protocol, which validates pointee extent and alignment before cleanup. ARC/static string
bytes are tracked read-only at the exposed byte pointer. External storage requires explicit
`rt_register_foreign`/`rt_unregister_foreign` lifetime registration, which never transfers ownership or authorizes
runtime release. `--check-basic` keeps exact-base hash validation, quarantine, generation caches, null checks,
double-drop and untracked-drop diagnostics, exact-base ARC/static string read-only protection, and alignment checks for
hash-miss accesses while compiling out the interior-pointer treap. In `--unchecked` builds, pointer-access validations
compile out and raw pointer indexing lowers to direct C pointer arithmetic and dereference; the code performing the
access must establish the range and provenance.

An assignment or indexed read keeps the identity of recognized backing through each required access. Both checked modes
reject lost or replaced registrations, including after eviction or reuse at the same address. An interior projection
retains a known enclosing owner. A fresh basic lookup can miss an interior address. Revalidation checks for new
registrations even after an allowed tracking miss.

AddressSanitizer builds poison quarantined user payloads until eviction. Generated checked accesses retain the tracker
metadata needed for Dea diagnostics, while direct stale C accesses remain sanitizer-visible; eviction unpoisons the
range before returning it to the C allocator.

The separate `make runtime` developer archives and tcc object variants use content-sensitive configuration stamps.
Compiler selection, runtime flags, mode defines, and baked quarantine settings therefore trigger the necessary rebuilds,
while repeating an identical configuration remains a no-op. Runtime allocation benchmarks use monotonic wall time and
observable pointer escapes so optimized unchecked loops retain their measured work.

Bundled semantic interfaces and rebuild inputs belong to the toolchain; native stdlib/runtime profiles are derived.
Managed preparation uses compiler-input identity `D` and native identity `N`, separate generated-C/runtime settings,
bounded compiler adapters and machine-local integrity memos. Unsupported reuse arrangements can still compile through
fresh command-private preparation. Semantic-only use neither consults native cache state nor rehashes bundled sources.
These boundaries are recorded in
[l1/docs/decisions/0038-bundled-semantic-inputs-and-local-native-preparation.md](../decisions/0038-bundled-semantic-inputs-and-local-native-preparation.md),
[l1/docs/decisions/0039-native-preparation-identity-and-reuse-boundary.md](../decisions/0039-native-preparation-identity-and-reuse-boundary.md)
and [l1/docs/reference/stdlib-preparation.md](stdlib-preparation.md).

The canonical native L1 compiler is an L0 program. Its default compiler-build runtime use basic pointer validation and a
256-record quarantine limit, retaining core checked-runtime diagnostics without the full interior-pointer index.
`L1_COMPILER_RT_CHECK_BASIC`, `L1_COMPILER_RT_UNCHECKED`, `L1_COMPILER_RT_QUARANTINE_MAX_BYTES`, and
`L1_COMPILER_RT_QUARANTINE_MAX_COUNT` configure only the native compiler binaries. They do not change the full checked
default of L1 runtime archives or the runtime mode selected for programs produced by `l1c`.

## 7.1 Fixed-Size Array Policy

Fixed-size arrays are first-class value types spelled `T[N]`, where `N` is a positive compile-time `int` constant
expression. The current direct source subset is an integer literal or a visible top-level `const` reference; referenced
scalar constants may themselves use the supported compile-time scalar expression subset. Suffix order is
source-significant across pointer, nullable, and array suffixes: `T*[N]` is an array of pointers, `T[N]*` is a pointer
to an array, `T?*` is a pointer to optional storage, and `T*?` is an optional pointer. Adjacent dimensions preserve
C-like source order, so `int[2][3]` is two rows of three `int` values.

Array literals (`[a, b]`) are contextual only and have no standalone type. They are accepted only when the expected type
is a fixed-size array `T[N]`. Overlong lists are rejected. Short lists receive zero padding only if `T` has a valid
default. For example, `let xs: int*[2] = [p];` fails with `TYP-0819` because the missing element requires a non-null
pointer. Supply both pointers, use a fill constructor, or use optional elements if absence is meaningful. This check
applies recursively at each omitted row or element after the compiler resolves the literal's shape. Expected fixed-size
array contexts include annotated locals, assignments, function parameters, struct constructor fields, enum payload
fields, `new` initializer fields, return expressions, and explicit array constructors. A slice target `T[]` is not an
array-literal context; users must first create a fixed array value, then use an approved fixed-array-to-slice conversion
context.

Array constructor expressions are restricted to array type calls with one argument, either `T[N]([ ... ])` or
`T[N](value)` for fill. The fill value has the element type `T`, and `T` may itself be an array type:
`int[10][20]([1, 2, 3])` contextually builds one `int[20]` row and broadcasts that row across the ten outer elements.
For a nested array, prefer the outer literal when it fits. Otherwise try a single row. The checker shares natural
element types and shape decisions across trials within one resolution context. Only the chosen interpretation publishes
argument mappings, diagnostics and reads. Array lengths resolve to concrete values before signature and backend
lowering.

Array indexing evaluates the base and index once, then checks `index < 0 || index >= N` at the index's original width. A
failed check reports the full value. Array and slice assignments use the checked index even if evaluating the value to
store changes the index variable. Raw pointer indexing has no source-level upper bound. Checked builds may still catch
invalid allocation/range/provenance at runtime, while unchecked builds rely on the programmer to establish the valid
range.

`std.bytes` supplies opaque owned dynamic binary buffers separately from language arrays. Checked `int` lengths,
explicit cleanup, copied borrowed inputs, and byte-exact string conversion preserve the public ownership boundary.
Capacity growth is checked; shrinking and clearing retain storage and resize zeroes newly visible bytes. Buffers expose
no escaping views. See [l1/docs/decisions/0052-owned-dynamic-byte-buffers.md][byte-buffer-decision] and
[l1/docs/reference/standard-library.md][byte-buffer-library].

## 7.2 Slice Policy

Slices are first-class non-owning views spelled `T[]`. A slice is a descriptor `{ dea_int len; T *data; }` copied by
value with no retain, release, or cleanup for the descriptor itself; ownership of the pointed-to storage stays with the
underlying fixed array. Compiler-materialized fixed-array rvalues used as slice backing storage still follow normal
array cleanup rules when their element type transitively contains ARC-managed data. The initial surface supports `T[]`,
`T*[]`, and `T?[]`; `T[]?` and `T[]*` are rejected so the non-owning escape restrictions are not weakened. The
inferred-length form `T[_]` is reserved and rejected by the parser, never `T[]`.

For a slice of arrays, the data pointer addresses raw rows. For example, slicing an `int[2][3]` gives a view with length
two and a stride of three integers. Indexing and taking subranges preserve the original storage. A store through either
view updates that storage. Loading a row by value produces an independent array value.

Slices are accepted as local variables, parameters, and call arguments. They are rejected as function return types,
returned expressions, struct fields, top-level `let` bindings, and enum payload fields. Containment checks follow
arrays, pointers, nullable wrappers, and source/interface aliases; wrappers such as `int[][1]?` and `int[][1]*` cannot
hide a descriptor. Callable signatures may accept slices but may not return slice-containing values.

After successful typing, L1 validates that backing storage outlives the destination binding or storage. Assigning an
inner-block array to an outer slice is rejected with `TYP-0818`, even if a later assignment would restore the outer
value. Direct aliases retain their actual backing origin, so an inner alias of an outer array can be assigned back to an
outer binding. Branches merge reachable origins; loops converge across backedges, `break`, `continue`, and `with`
cleanup. Fixed-array value copies retain their destination storage lifetime.

Indexed descriptor stores must preserve the same containment rule. A descriptor read from an array is conservatively
guaranteed for its containing storage's lifetime, since aliases may mutate its elements. Local backing cannot be stored
through a caller-owned descriptor array; transfers between independent caller parameters are rejected when their
relative lifetimes cannot be proven. Same-parameter descriptor rearrangement and ordinary parameter forwarding remain
legal.

Materialized array values, nullable unwraps, and loop-update temporaries use their actual cleanup scope. An unowned
nullable carrier cannot prove an ARC array borrow when replacing the original carrier may release its elements; bind an
explicit owning array value first, then borrow that value. No check inserts allocation, copying, or lifetime extension
to make an escape pass. Explicit raw-pointer pointee lifetime contracts remain separate.

A fixed array `T[N]` converts to `T[]` only in known slice target contexts: function arguments, annotated local
initialization, and assignment to an existing slice variable. There is no unconstrained `T[N] -> T[]` decay, keeping
ownership explicit. The conversion forms a descriptor from the array length and a pointer to the array's storage.

`len(x)` returns the `int` length of a fixed array, slice, or string. `slice(x)`, `slice(x, start)`, and
`slice(x, start, count)` build a `T[]` over a fixed array or slice; the third argument is `count`, not an end index.
Index, `start`, and `count` accept builtin integers. Check each operand before narrowing it to `int` or performing
pointer arithmetic. A start may equal the length. The count must fit the remaining length. A zero-length result uses
`len = 0` and `data = NULL`.

- `ptr[index] = value` follows the same slot-replacement ARC discipline as other ordinary assignments when `T`
  transitively contains ARC-managed data

## 8. Function Pointer Types

L1 supports function pointer types with the spelling `func(T1, T2) -> U` and `unsafe func(T1, T2) -> U`. The
zero-argument form is `func() -> U`, and `void` remains the result type for functions that do not return a value. Bare
references to top-level functions have the function pointer type matching their signature, so they can be stored in
variables, passed as arguments, returned, and called indirectly.

Function pointer types are pointer-valued ABI objects. Generated C uses `dea_func_*` typedefs over plain C function
pointers. Equivalent C signatures can share a typedef across safe and unsafe functions or variadic and fixed-slice
functions. L1 compatibility still requires matching arity, parameter types, result type, variadic status and `unsafe`
marker. See [l1/docs/reference/c-backend-design.md](c-backend-design.md#callable-and-optional-type-names).

Nullability follows the existing `T?` model. Because `func(...) -> U?` means a non-null function pointer returning
nullable `U`, a nullable function pointer is written with parentheses: `(func(...) -> U)?`. The same rule applies to
unsafe function pointers, for example `(unsafe func(void*) -> int)?`. Nullable function pointer values use the same
`NULL` niche representation as object pointers. Equality operators compare function pointer identity for same-signature
operands; ordered comparisons remain rejected.

Calling an `unsafe func` requires an `unsafe func` body or a lexical `unsafe { ... }` block. The checker uses the
resolved function type, including imports and unwrapped nullable callbacks. Use a narrow block in an ordinary wrapper
when it establishes the required preconditions. Declare the wrapper `unsafe func` when its caller must establish them.
The block leaves the enclosing signature, statement flow and cleanup rules unchanged.

Lambdas, closures, method pointers, and C variadic function pointer types are intentionally out of scope for the current
bootstrap feature.

## 8.1 L1 Variadic Functions

L1-defined variadic functions use a single trailing parameter `name: T...`; function pointer types mirror the spelling
as `func(Prefix, T...) -> U`. Inside the callee the parameter has effective type `T[]`, so ordinary `len`, indexing, and
slice assignment rules apply. Variadic function types remain distinct from fixed `func(Prefix, T[]) -> U` types even
though both lower their final C parameter to the same slice descriptor ABI.

Calls provide the fixed prefix plus zero or more `T` values. The caller materializes those values into an owned
fixed-array pack and passes a non-owning slice descriptor, so callee mutation changes the pack copy rather than the
original argument values. A final `pack...` instead forwards a compatible slice or fixed array directly and therefore
keeps normal slice aliasing. Spread must be the complete variadic tail, and named variadic calls are rejected.

The LBI encodes the variadic final parameter with `V`, preserving link and function-type identity. Variadic
`extern func` declarations remain rejected because C variadic ABI rules belong to the separate C FFI initiative.

## 9. Nullability, Casts, and Introspection

Current policy:

- `?` is a unary type suffix constructor applied left-to-right with other suffixes
- `null` is the only empty value of a nullable type
- a value of type `T` may be used in a `T?` context, including returns, assignments, and arguments; generated code wraps
  the value as present
- casts with `as` are explicit and checked by the type system/runtime helpers where required
- integer casts may target nullable integer types directly when the same cast to the nullable inner type is valid; for
  example, `0 as ulong?` and `9999999999 as long?` are accepted and apply the same range-checking behavior as
  `0 as ulong` and `9999999999 as long` before wrapping
- an explicit cast may remove exactly one nullable layer before numeric widening, pointer erasure or explicit recovery
  in an unsafe context. Presence is checked before conversion
- `expr?` is the null-propagation operator

Nested nullable types are preserved. `T??` is distinct from `T?` and can represent outer null, outer present with inner
null, and outer present with an inner `T` value. Likewise, suffix order is semantic: `T?*` is a pointer to an optional
`T`, while `T*?` is an optional pointer to `T`.

A null literal denotes absence at the outermost layer of its destination type. Parentheses preserve that context. For
example, `new S((null))` with `type S = string?;` allocates a slot containing an absent string. An inferred local such
as `let value = ((null));` still requires an explicit type.

Equality operators (`==` and `!=`) are accepted between two operands of the same nullable type `T?`, provided the inner
type `T` itself supports equality. The semantics follow a three-valued rule:

- both operands null returns `true` (for `==`) or `false` (for `!=`)
- exactly one operand null returns `false` (for `==`) or `true` (for `!=`)
- both operands non-null return the result of the inner `T == T` or `T != T` comparison

The rule is strict: `T? == T` and `T == T?` are rejected even when `T` supports equality. Users must cast explicitly to
reach a same-type pair, for example `x as T? == y` or `x == y as T`, depending on the side whose type they want to move.
Nullable-pointer operands use the pointer-null niche representation only when the nullable payload is immediately a
non-nullable pointer or function pointer, as in `T*?` and `(func() -> T)?`. `T*??` uses an outer wrapper so it can
distinguish outer null from an outer-present inner null pointer.

For non-pointer nullable values, and for nested nullable values whose outer layer cannot use a pointer niche, generated
C uses wrapper representations rather than exposing host-specific niche assumptions.

L1 lifts each implicit integer widening and `float` to `double` through matching nullable layers. An absent `byte?`
converts to an absent `int?`. Conversion of that same value to `int??` adds a present outer layer. The corresponding
`as` cast preserves the same states. See [docs/specs/language/nullable-numeric-widening.md][nullable-widening].

An absent `byte? as int`, `int*? as void*`, or optional function pointer unwrap fails with `unwrap of empty optional`.
See [l1/docs/reference/grammar.md](grammar.md#explicit-optional-unwrap-with-conversion) and
[docs/decisions/0034-optional-unwrap-before-payload-conversion.md](../../../docs/decisions/0034-optional-unwrap-before-payload-conversion.md).

Future direction: broaden the cast rule so `expr as U` is valid whenever there is an explicit cast target `V` for the
operand and `V` can be implicitly widened to `U`. That would make the current integer-to-optional-integer behavior one
instance of a general "explicit conversion followed by implicit widening" rule, covering future cases such as broader
numeric widenings or nullable pointer-family widenings when those conversions are deliberately added.

## 10. The `dea` Prelude Module

The compiler synthesizes one implicit module, `dea`, for language-level primitives.

Current contents:

- `dea::sizeof`
- `dea::ord`
- `dea::is`
- `dea::len`
- `dea::slice`
- `dea::fits`, `dea::try_cast` and `dea::saturate`

Current policy:

- `dea` is a virtual module owned by the compiler, not a source file loaded from disk
- `dea` is opened into every module automatically
- `dea` has the lowest import precedence, so user locals and explicit imports shadow it normally
- this behavior does not change the surface grammar: `dea` is a semantic prelude mechanism, not a special import syntax
- qualified `dea::*` intrinsics are always available even when the unqualified names are shadowed
- shadowing uses the normal name-resolution rules and warning behavior rather than bespoke intrinsic-specific fallback
- `dea::is(value, Variant)` compares enum tags only and does not evaluate or synthesize payload values for `Variant`
- compiler intrinsics take positional arguments only

Rationale:

- keep intrinsics in the normal symbol/module system instead of hard-coding bare names
- avoid hijacking user-defined functions named `sizeof`, `ord`, or `is`
- preserve ergonomic unqualified use for bootstrap-stage code while keeping an explicit disambiguation path
- leave room for future compiler-owned type aliases and other prelude-level symbols without introducing a synthetic
  source file

## 10.1 Named Arguments

Function calls, struct constructors, and enum-variant constructors may use named arguments in the form `name: value`.

Current policy:

- an argument list must be entirely positional or entirely named
- every required parameter, struct field, or enum payload label must appear exactly once
- each label selects a parameter or field type. Checking, replaying uses and evaluating arguments follow written order.
  Lowering places stabilized values into declaration order for calls and constructors
- compiler intrinsics such as `sizeof`, `ord`, and `is` do not accept labels
- function-pointer calls do not accept named arguments because the pointer type does not carry source parameter names

Rationale:

- make the call-site rule deterministic without optional/default-argument semantics
- preserve side-effect order independently of backend reordering needs
- keep compiler-owned intrinsics separate from user-defined functions that happen to use the same names

## 11. Integer and Failure Semantics

The bootstrap compiler keeps integer behavior defined rather than inheriting host-C vagueness:

- implemented builtin integer names are `tiny`, `short`, `int`, `long`, `byte`, `ushort`, `uint`, and `ulong`
- `tiny` is 8-bit signed semantics
- `byte` is 8-bit unsigned semantics
- `short` is 16-bit signed semantics
- `ushort` is 16-bit unsigned semantics
- `int` is 32-bit signed semantics
- `uint` is 32-bit unsigned semantics
- `long` is 64-bit signed semantics
- `ulong` is 64-bit unsigned semantics
- overflow-sensitive arithmetic and narrowing go through checked runtime helpers
- unary negation of `tiny`, `short`, `int`, or `long` preserves its signed domain and reports overflow for that domain's
  minimum value, including in basic and unchecked pointer-runtime modes. Folding preserves this domain through
  complement and negation. An overflow prevents folding even when the destination is wider
- unsigned negation and complement operate at the declared width before any conversion, including in folded expressions.
  For `const u: uint = 1`, `(-u) as long` is `4294967295`
- integer literals that fit `int` remain ordinary `int` literals
- integer literals outside `int` are carried as opaque bigint payloads until a contextual `uint`, `long`, or `ulong`
  target is known
- fitting integer literals may be used in narrower typed integer contexts without a runtime check, while nonliteral
  narrowing and cross-signedness conversions require an explicit cast
- an explicit cast between builtin integer types is compile-time evaluable when its operand is a compile-time constant;
  the value must fit the target range and never wraps
- explicit integer casts to nullable integer targets, such as `0 as ulong?`, use the same checked conversion policy as
  casts to the inner type and then produce a present nullable value
- binary `&`, `|`, `^`, `<<`, and `>>` use the same common-integer-type lattice as the other integer binary operators
- unary `~` preserves the operand's integer type; the backend casts the promoted C result back to that L1 type
- both shift operands use their normalized common type; counts must be in `[0, width)`, where width is 32 for
  `int`/`uint` and 64 for `long`/`ulong`, or the operation reports a runtime arithmetic error
- signed left shift multiplies by `2^count` with checked representability, including negative left operands; unsigned
  left shift discards high bits outside its fixed width
- signed right shift is arithmetic and unsigned right shift is logical; helpers implement these results without relying
  on invalid or implementation-defined signed C shifts
- shift-count and signed-result checks remain active in basic and unchecked pointer-runtime modes
- integer division by zero is a defined runtime error, not host-C undefined behavior

That policy is part of the language contract even though the current implementation is lowered through C.

The shared shift boundary decision is recorded in
[docs/decisions/0028-integer-shift-boundaries.md](../../../docs/decisions/0028-integer-shift-boundaries.md).

At the stdlib layer, integer helper contracts belong in `std.integer`; copied modules such as `std.time` may consume
those helpers, but they should not own general-purpose arithmetic utilities. The unsuffixed helper names remain the
shared `int` surface. L1-only `uint`, `long`, and `ulong` helpers use explicit `_ui`, `_l`, and `_ul` suffixes so wider
fixed widths do not shadow or blur the shared API. Signed `long` helpers follow the same checked representability policy
as the `int` helpers, while unsigned helpers use plain `div_*` / `mod_*` names and omit signed-only concepts such as
`sign`, `abs`, `ediv`, and `emod`.

Floating-point helpers belong in `std.real` with their runtime C FFI backed by `sys.real`. Explicit `_f` and `_d`
suffixes prevent shadowing and ambiguity between `float` and `double`. To minimize runtime footprints, the host math
library (`-lm`) and the `l1_real.h` C wrapper are only linked and included when the compilation unit actually uses
`sys.real`, rather than treating every float-using program as a math-library consumer.

## 12. Floating-Point Semantics and Backend Contract

L1 now includes builtin `float` and `double` types and floating-point (FP) literals. Their semantic contract is
intentionally narrow and must not be left as an accident of generated C.

Current policy:

- `float` and `double` are builtin noninteger numeric types
- unsuffixed real literals denote `double`
- a trailing `f` or `F` denotes `float`
- floating arithmetic is non-panicking
- floating division by zero is defined and does not panic
- on supported targets, floating arithmetic uses IEEE-style non-trapping behavior with signed zero, infinities, and NaNs
- integer checked arithmetic and floating arithmetic remain distinct lowering paths
- floating `/` does not route through checked integer helpers
- the language-level meaning of floating operations belongs to L1 and is not delegated to unspecified host C behavior

Current conversion and typing policy stays intentionally narrow:

- implicit `float -> double` widening is allowed
- implicit `double -> float` is not allowed
- implicit `int -> float` and `int -> double` are not generally allowed
- implicit `float -> int` and `double -> int` are not allowed
- mixed integer and real binary arithmetic requires an explicit cast to a matching floating type
- explicit `as` conversions support both real types and all eight integer types
- `float` to/from `double` casts are compile-time evaluable for constant operands; integer/real cross-casts remain
  outside the `const` initializer subset

Direct integer literal conversion is a narrow contextual rule:

- an eligible integer literal rounds directly to the expected real precision, even when the result is inexact
- this rule applies to parenthesized integer literals and unary-minus integer literals
- this rule applies to annotated `let` and `const` initializers, function call arguments, return expressions, and
  constructor arguments where the destination type is known
- this rule does not apply to nonliteral integer expressions or variables
- this rule does not create general implicit `int -> float` or `int -> double` promotion
- mixed integer and real binary arithmetic still requires an explicit cast to a matching floating type

### 12.1 Rounding and checked integer conversions

Round real literals and each real conversion to nearest, breaking ties toward the even significand. Widening a `float`
to `double` is exact. Narrowing a `double` to `float` preserves signed zero, infinities and NaN classification. Overflow
yields infinity with the source sign. Each rounding step applies to local expressions, folded module bindings and
imported constants. For example, `16777217.0000000001 as float` first rounds to the `double` value `16777217`, then to
`16777216`. A contextual `float` literal `16777219` rounds up to `16777220`.

For an integer destination `T`, a conversion succeeds when the original integer or the finite real truncated toward zero
lies in the inclusive range of `T`. Both zeros and `-0.75` convert to zero even for an unsigned destination. Discarding
a fractional part is allowed. The source retains its declared width. For `let b: byte = 1`, both `(-b) as int` and
`dea::saturate(-b, int)` yield `255`.

| Operation             | Result on success | Below range or negative infinity | Above range or positive infinity | NaN     |
| --------------------- | ----------------- | -------------------------------- | -------------------------------- | ------- |
| Real `x as T`         | Truncated `T`     | Panic                            | Panic                            | Panic   |
| `dea::fits(x, T)`     | `true`            | `false`                          | `false`                          | `false` |
| `dea::try_cast(x, T)` | Present `T?`      | `null`                           | `null`                           | `null`  |
| `dea::saturate(x, T)` | Converted `T`     | Minimum                          | Maximum                          | Zero    |

A failed real cast panics only on evaluation, including under `--check-basic` and `--unchecked`. The three intrinsics
accept integer and real sources and evaluate the source once. Errors and propagation while evaluating the operand still
apply. They leave the existing constant integer range diagnostics and checked dynamic integer casts unchanged.

```l1
let exact: int = 2147483647.0 as int;
let rounded: double = 2147483647.0f as double; // 2147483648.0
let ok = dea::fits(rounded, int);              // false
let missing: int? = dea::try_cast(rounded, int);
let capped: byte = dea::saturate(300, byte);   // 255
let zero: byte? = dea::try_cast(-0.75, byte);  // present 0
```

A real `x as T?` remains invalid for integer `T`. To panic on failure and then wrap the result, write
`let n: int? = x as int`. The three calls and explicit integer/real cross-casts are outside the `const` initializer
subset.

### 12.2 Real operators and backend requirements

- unary `-` is allowed for `float` and `double`
- binary `+`, `-`, `*`, and `/` require matching real types after the allowed `float -> double` widening step
- `float op double` and `double op float` widen to `double`
- comparison operators on real values follow the same narrow compatibility rule and yield `bool`

Current backend contract for FP-using programs:

- `float` lowers to C `float`
- `double` lowers to C `double`
- the lowered C types must have the required binary-radix representation and precision expected by the L1 types they
  stand for
- the target must provide infinities and NaNs for the lowered types
- floating arithmetic must be non-trapping in ordinary execution
- backend modes or optimization assumptions that would invalidate NaN, infinity, signed-zero, or ordinary ordered
  comparison semantics relied on by L1 are not valid for FP-using programs
- if these requirements are not met, the backend must reject programs that use `float` or `double`

Rationale:

- Dea/L1 wants defined behavior rather than ambient host-language folklore
- plain C lowering is acceptable only when the target contract that makes it sound is stated explicitly
- rejecting unsupported FP targets is cleaner than pretending every C99 target means the same thing
- keeping the conversion lattice narrow avoids accidental promotion creep in the bootstrap compiler

Consequences:

- floating `/ 0.0` is a language-defined non-panicking operation on supported targets
- FP support is conditional on backend validation rather than assumed on every possible C99 target
- future backend or optimization changes must preserve the stated FP contract rather than silently weakening it

## 13. I/O and Runtime API Shape

Bootstrap-stage tooling intentionally favors simple whole-file and console APIs over richer streaming abstractions. That
is sufficient for compiler bootstrapping, diagnostics, and current examples while keeping the language/library surface
narrow.

Current `std.io` numeric output policy follows the same explicit suffix convention as the rest of the L1 numeric stdlib
surface:

- `int`, `string`, and `bool` keep the copied ergonomic spellings such as `print_i`, `print_s`, and `print_b`
- L1-only fixed-width integer output uses `_ui`, `_l`, and `_ul` for `uint`, `long`, and `ulong`
- floating output uses `_f` and `_d` for `float` and `double`
- stdout and stderr expose the same one-value numeric families, with newline variants using the existing `printl_*` /
  `err_printl_*` naming pattern
- pair-print helpers are not expanded cartesian-style for every numeric type; callers can compose labels with
  single-value print helpers or explicit `std.format::format` templates

Typed formatting uses the existing `std.types::Value` enum and L1 variadic arguments. The bounded template grammar
returns an ordinary ARC string or a structured formatting error with byte/argument coordinates. Integer magnitudes
handle signed minima, and real output uses deterministic round-trip precision independent of locale. Formatting and
concrete output remain separate; generic writers belong to L2. See
[l1/docs/decisions/0054-typed-string-formatting.md][typed-formatting] and
[l1/docs/reference/standard-library.md](standard-library.md#stdformat).

Current stdin token policy keeps parsing layered:

- `read_delim`, `read_delim_any`, and `read_delim_ws` own token extraction from stdin
- typed integer reads use `read_delim_ws` plus the matching `std.text` parser
- integer parsing remains in `std.text`, not in `std.io`
- float/double reads are deferred until the library has an explicit floating-point parsing contract

## 14. Name Disambiguation

Qualified references (`module.path::Name`) are the current cross-module disambiguation mechanism.

The compiler also synthesizes one implicit module, `dea`, for language-level primitives. Its exports are opened into
every module at the lowest precedence, so user locals and explicit imports shadow `dea` with the normal `RES-0021`
warning. `dea::sizeof`, `dea::ord`, and `dea::is` remain the stable qualified escape hatch when user code intentionally
reuses those names.

Rationale:

- keep open imports ergonomic for simple programs
- provide an explicit escape hatch for ambiguity
- avoid introducing more namespace surface before it is needed

## 15. Numeric Literal Representation in L1

L1 introduces numeric types that are not native to the L0 implementation language, including implemented integer forms
such as `uint`, `long`, and `ulong`, plus the implemented floating-point forms `float` and `double`.

Current decision:

- integer literals outside Dea's 32-bit `int` range are represented as arbitrary-width `TT_BIGINT(text, base)` payloads;
  `text` is sign-inclusive, prefix-stripped, and lowercase, while `base` is `2`, `8`, `10`, or `16`
- untyped bigint literals require an eligible integer context. Typed integer constants retain their domain whether the
  compiler stores them as a 32-bit payload or as digits. Comparisons use exact integer values across both forms
- folded binary expressions use the same common integer type as runtime expressions. Checked unsigned addition and
  subtraction and unsigned unary operations cover the full width of that type. For example, with `u: uint = 1` and
  `v: uint = 0`, `(-(u + v)) as long` is `4294967295`, while `(-(u + 0)) as long` is `-1` because `0` is an `int`
- contextual checks and canonical-interface conversion reuse the same textual builtin range table; canonical decimal
  conversion rejects values outside the implemented `long` / `ulong` domain before decimal normalization or bounded
  non-decimal multiply-add
- `bigint_to_string` restores the L1 base prefix and retains leading zeros for diagnostics and source display
- C99 emission strips leading zeros from decimal magnitudes, uses a single leading zero for octal and emits binary and
  hexadecimal payloads in hexadecimal. For example, L1 `03000000000` in a `uint` context becomes `3000000000U` in C,
  including in a `case` comparison
- the destination type selects `U`, `LL` or `ULL`. Signed minima use `INT32_MIN` or `INT64_MIN` according to the
  destination width, independent of the source base and padding
- 32-bit `int` compile-time constants can fold checked arithmetic, non-negative bitwise/shift operations, short-circuit
  boolean operators, scalar equality/comparison, and selected scalar casts
- overflow, invalid shifts, divide/modulo by zero, and unsupported bitwise operands are non-evaluable rather than
  compiler failures
- IR and semantic nodes remain typed, so the payload encoding is an internal implementation detail rather than a
  language-level contract

For floating-point literals and expressions, the current bootstrap compiler adds the following rule:

- The canonical compiler does not perform arithmetic evaluation of floating-point expressions unless it can guarantee
  results identical to the L1 floating-point contract

Rationale:

- C99 literal syntax such as `1L`, `1.0f`, and `1.0` is already well-defined
- correctness and constant folding can be delegated to the downstream C compiler in the bootstrap stage only where that
  delegation remains consistent with the stated L1 contract
- this keeps the implementation surface small and avoids blocking L1 feature work on arbitrary-precision constant
  infrastructure
- a later structured constant representation can be introduced without changing the typed IR shape

Consequences:

- compile-time folding covers the integer operations above and real literal rounding, negation and real-to-real
  conversions. General floating-point arithmetic remains outside this subset
- code generation must preserve literal value/base information and emit an equivalent typed C spelling faithfully
- the compiler and emitted C must not disagree about the meaning of floating literals, arithmetic, division by zero, or
  non-finite results

Future direction:

- when L1 needs target-independent constant evaluation or richer compile-time semantics, migrate the payload
  representation to an APInt/APFloat-style structured form that carries explicit type/width/value information

## 16. String Value Semantics

`string` is an ARC-managed value type. Two `string` values are language-equivalent when their byte contents are equal;
their runtime representation (static versus heap, deduplicated or not) is not observable through the language.

Current policy:

- the lexer retains string source-body spelling separately from the decoded byte value used by semantic consumers
- raw Unicode text and equivalent `\x`, `\u`, or `\U` scalar escapes produce equal UTF-8 byte values; octal escapes
  preserve one raw byte, and surrogates or values above `U+10FFFF` are rejected
- equality (`==`, `!=`) on `string` compares by content bytes, backed by the runtime helper `rt_string_equals`
- equality is consistent across `==`, `case` arms over `string`, and `std.string::eq_s`
- ordered comparisons (`<`, `<=`, `>`, `>=`) on `string` use byte-wise lexicographic ordering through
  `rt_string_compare`
- ordered comparisons are consistent across the operators and `std.string::cmp_s`
- string identity, meaning whether two values refer to the same runtime instance, is intentionally not exposed through
  any operator, cast, or intrinsic
- any future need for instance equality will be satisfied through an explicit `sys.*` helper with documented
  implementation-defined semantics, not through a new operator

Rationale:

- identity-based equality would leak backend representation choices such as literal deduplication and static-versus-heap
  selection into user-observable semantics, contradicting the UB-free/defined-semantics policy stated in §1
- value equality is the only semantic consistent with existing `case`-over-string behavior and with the backend's
  freedom to evolve dedup and arena strategies

The top-level `==`, `!=`, `<`, `<=`, `>`, and `>=` operators are now wired for `string` operands in the current
bootstrap compiler. Top-level `+` also accepts `string + string` and yields a fresh owned `string` result with ordinary
ARC behavior; neither operand is mutated or consumed.

## 17. Top-level `const` and `let`

L1 distinguishes between two top-level binding forms:

- `let NAME [: T] = EXPR;` for ordinary top-level bindings, which may have run-time initializers and are mutable by
  default
- `const NAME: T = EXPR;` for compile-time-known bindings whose initializer must stay inside the existing static
  initializer subset

Current policy:

- top-level `const` requires an explicit type annotation
- top-level `const` initializers may use literals, `null`, bare zero-argument enum variants, constructor calls whose
  arguments are themselves constant, visible scalar `const` references, supported checked scalar operators, and the
  selected compile-time scalar casts described in Sections 11 and 12
- compile-time scalar casts cover builtin integer-to-integer casts with target-range checking, `float` to/from `double`,
  and identity casts for `bool` and `string`; other cast families remain outside the accepted constant subset
- scalar, string, and bool `const` values may be referenced from constant-value grammar contexts such as array bounds
  and `case` arms, with the explicit declaration type controlling semantic classification
- top-level `const` lowers to `static const` generated C declarations under the existing `dea_*` ABI naming scheme
- assignment to a top-level `const` binding, including field assignment through a value-typed `const`, is rejected
- block-local `const` is still deferred; only top-level `const` is accepted today

Rationale:

- this keeps the current compile-time-known path explicit
- requiring an explicit type keeps the accepted constant subset deterministic during bootstrap and avoids depending on a
  broader compile-time evaluator, which is not yet a priority for L1

### Availability during module initialization

Direct storage initializers, including folded constants, are available throughout startup. Imported modules finish
before the importing module starts. Deferred initializers execute once in declaration order. A deferred binding becomes
readable only after its own initializer has finished and stored its value. This applies to every type, including a zero
scalar or an absent optional. A plain assignment does not complete the initializer.

For example, the following declarations fail with `TYP-0055` on the read of `later`. The diagnostic reports
`seen -> observe -> later`. Moving the declaration of `later` above `seen` makes the call legal.

```text
let seen: int = observe();
let later: int = seed();
func observe() -> int { return later; }
func seed() -> int { return 7; }
```

The check follows reachable local calls, including recursion and evaluated arguments. Reading a field or indexed element
evaluates its base. Forming a function value does not execute its body. A skipped short-circuit operand, a branch proven
dead by flow analysis, a `sizeof` operand and the array operand of fixed-size `len` do not execute.

Indirect calls require a known compatible function value and a bound on possible targets. The compiler considers all
function values formed so far, including during the current initializer. It conservatively rejects indirect calls when
an imported value or opaque result could have supplied an unknown callback. This includes pointers and nominal
aggregates. Move such work after initialization or use a direct call with provable reads. See
[l1/docs/reference/separate-compilation.md][startup-reentry] for callback and foreign code obligations.

## 18. Comparison Operator Scope

The grammar admits `==`, `!=`, `<`, `<=`, `>`, `>=` between any operand types. The type checker intentionally restricts
which operand types each operator accepts; this section records the deliberate rejections.

Ordered comparison on `bool` is not accepted:

- `bool < bool`, `bool <= bool`, `bool > bool`, and `bool >= bool` are rejected as non-numeric operands
- the rejection is a design choice, not a deferred feature: booleans are two labels, not a scalar ordering, and a
  defined `true > false` meaning would add a footgun without a corresponding use case
- the rejection diagnostic is `TYP-0170`, consistent with other non-numeric operand rejections on the relational
  operators
- callers who want to route on a boolean value should use `if` / `case (b) { true => ...; false => ...; }` or compare
  equality (`b == true`, `b != false`, or the simpler `b` / `!b` expressions)

Equality on `bool` remains accepted, unchanged:

- `bool == bool` and `bool != bool` return `bool`
- this matches `case (b) { true => ...; }` dispatch and the general policy of treating `bool` as a scalar tag for
  equality but not for ordering

Rationale:

- The Dea policy prefers a compile-time rejection over a defined-but-misleading ordering

## 19. Runtime Hash Value Policy

Runtime hashes represent semantic values rather than incidental C object representations. Equal semantic values must
produce equal hashes; type tags and optional-state tags deliberately participate in the hash input domain. In
particular, an ordinary `string`, a present `string?`, and an absent `string?` occupy distinct input domains. An absent
optional string therefore does not feed SipHash the same tagged byte sequence as a present empty string.

The result remains a 32-bit hash, so distinct values and domains may still collide. Exact numeric hashes are not stable
identifiers and must not be persisted or used as compatibility fingerprints. Hash values and accidental collisions are
not API guarantees across runtime versions, implementations, keys, or process executions. This policy does not change
language equality, L1 interface fingerprints, or object-metadata fingerprints.

The shared contract is recorded in
[ADR-0021](../../../docs/decisions/0021-runtime-hash-semantic-domains-and-stability.md).

## Filesystem Metadata Width

`std.fs::FileInfo` and `sys.rt::RtFileInfo` expose `long?` file sizes and modification seconds. `file_size` and
`mtime_sec` return `long?` as well. Persistent host metadata must not inherit the 32-bit length limit of an in-memory
string. Normalized modification nanoseconds remain `int?`, and whole-file string helpers and individual buffer transfers
retain their existing `int` bounds.

See [l1/docs/decisions/0037-wide-filesystem-metadata.md][filesystem-width].

## Direct OS Errors and I/O Results

`std.os::OsError` carries a portable `ErrorKind`, an `ErrorDomain`, and the original signed `long` native code.
`Runtime`, `Errno`, `Win32`, and `NtStatus` distinguish library validation, C runtime/POSIX failures, Win32 failures,
and BCrypt provider statuses. NTSTATUS retains its unsigned 32-bit value in a positive `long`. Runtime operations
capture errors before cleanup, and message rendering uses the captured record. Existing `std.system::errno()` remains an
ambient compatibility helper.

The common `ReadResult`, `WriteResult`, and `FlushResult` enums distinguish success, clean EOF where applicable,
timeout, and failure. Timeout/failure variants retain `OsError`; zero-length reads return `Read(0)` without probing EOF;
positive partial transfers succeed. Interrupted operations return without an implicit retry. Constructor names such as
`ReadFailed` and `WriteFailed` are distinct because enum variants share their module's symbol namespace.

Additive `std.io` standard-stream result helpers establish the first consumer while preserving the existing nullable,
sentinel, and void APIs. They retain asserted byte-array range checks. Writes count acceptance by C stdio, flush reports
delayed output errors, and neither operation requests filesystem durability or changes `SIGPIPE` policy. `std.file` uses
the common attempt results and adds exact/all results that retain accumulated progress on terminal outcomes. `std.pipe`
reuses these transfer results for anonymous byte pipes.

See [l1/docs/decisions/0045-direct-os-errors-and-io-results.md][os-results].

## Filesystem Paths and Streaming Directories

`std.fs` adds direct metadata, followed native identity, call-time absolute anchoring, existing-path canonicalization,
and mutations through `sys.fs`. `std.dir` owns incremental cursors with copied entry names and explicit end/error
states. Public cleanup accepts owning results and destroys successful payloads, even on cursor-close failure; cursor and
collection aliases require exactly one cleanup. Materialization composes with result-to-result, in-place comparator
sorting; default sorting uses `cmp_s` on names. Iterative heapsort provides worst-case `O(n log n)` comparisons with
constant auxiliary entry storage and unspecified equal-key order. Path operations reject NUL, use wide Windows APIs, and
preserve POSIX bytes. Recursive deletion does not traverse links. Rename/replace use native entry operations without
copy fallback, and copying exclusively creates a new destination. Atomic no-replace rename is explicitly deferred.

See [l1/docs/reference/filesystem.md][filesystem-contract] and
[l1/docs/decisions/0046-filesystem-paths-and-owned-directory-traversal.md][filesystem-traversal],
[l1/docs/decisions/0047-followed-native-filesystem-identity.md][filesystem-identity],
[l1/docs/decisions/0048-absolute-anchoring-and-existing-path-canonicalization.md][filesystem-resolution], and
[l1/docs/decisions/0049-filesystem-replacement-and-no-replace-capability.md][filesystem-replacement].

## Stdlib-First I/O Delivery

Public `std.*` contracts, `sys.*` transports, and the L1 runtime define filesystem and I/O delivery. Compiler-private
helpers supply reference behavior and regression cases; migrating compiler consumers or removing those helpers is
separate work. Canonical L1 remains implemented in L0, and L2 compiler adoption does not gate public L1 library
completion. This boundary is recorded in
[l1/docs/decisions/0061-stdlib-first-io-delivery-boundary.md][stdlib-io-delivery].

## Owned File Handles and Direct Transfers

`std.file::OpenFileResult` owns an opaque wrapper. Copies share one cleanup obligation; extracted pointers borrow it.
`close` retires the handle and preserves its first outcome, including failure, until result-level cleanup destroys the
wrapper. Repeated close is stable; destruction is exactly once. A live closed wrapper returns `InvalidHandle` for
ordinary operations, while aliases expire after destruction. Logical retirement does not establish native release when
the host reports a close failure, and interrupted close is never blindly retried. See
[l1/docs/decisions/0055-result-owned-file-handles-and-repeatable-close.md][file-ownership].

Transfers operate synchronously within pre-sized `std.bytes::ByteBuffer` ranges and preserve logical size. No storage
view escapes. One native attempt preserves partial success and explicit EOF; exact/all helpers accumulate progress and
stop on interruption, EOF, timeout, failure, or a zero-progress write. File offsets and extents use `long` independently
of `int` buffer ranges. Positional I/O preserves the shared cursor, native append is used without a seek/write
emulation, and append handles reject positional writes. Metadata is bound to the opened object rather than its path.
These choices are recorded in [l1/docs/decisions/0059-presized-byte-buffer-file-transfers.md][file-buffers],
[l1/docs/decisions/0062-wide-file-extents-and-bounded-transfers.md][file-widths],
[l1/docs/decisions/0057-native-append-and-cursor-independent-file-io.md][file-positioning], and
[l1/docs/decisions/0060-opened-object-file-metadata.md][file-metadata].

`std.bytes` exposes synchronous unsafe range dispatch while retaining opaque layout. A typed callback receives a bounded
`byte*`, count, and by-value context; it returns a finite by-value progress/result record. The helper checks logical
bounds and result counts in every runtime mode, but pointer lifetime, no-escape, alias discipline, and action/decoder
pairing remain manual contracts. Diagnostic integer fields have action-specific meanings without a protocol-domain
token. Private file callbacks own native calls and conversion, so the buffer module has no I/O dependency and dispatch
adds no per-transfer context or result allocation. Existing native resource costs remain separate from that guarantee.
See [l1/docs/decisions/0063-synchronous-byte-buffer-range-actions.md][buffer-range-actions].

The native file API has no library buffer: `flush` only validates liveness. `sync_data` and `sync_all` request minimum
data and metadata guarantees and may use stronger host synchronization. An unavailable minimum is `Unsupported`. Native
handles remain private and non-inheritable. See
[l1/docs/decisions/0056-direct-file-io-and-flush-liveness.md][file-flush] and
[l1/docs/decisions/0058-minimum-file-synchronization-guarantees.md][file-sync]. Current contracts are in
[l1/docs/reference/filesystem.md][filesystem-contract] and [l1/docs/reference/standard-library.md][file-library].

## Secure Operating-System Entropy

`std.entropy` obtains bytes from the operating system and reports failures directly, independently of deterministic
`std.rand`. Linux, FreeBSD, and NetBSD use nonblocking `getrandom`; Apple and OpenBSD use `getentropy`. Windows uses
System32-only loading of `BCryptGenRandom` with the system-preferred RNG. Unsupported sources fail without opening a
device path or substituting predictable bytes. Interruption and unavailable entropy do not trigger implicit retry.

A private entropy callback borrows a validated logical range through `std.bytes::with_raw_range`. Null context state, a
zero scalar argument, and finite results pass by value without Dea transport allocations. Entropy decoding requires
complete success and preserves partial-failure progress; it rejects stopped variants rather than applying file-specific
zero-progress rules. Native domain and full-width codes survive explicit conversion, including distinct `NtStatus` and
`Win32` sources. The buffer module remains independent of I/O.

The runtime stages at most 256 bytes and copies only successful chunks, so a failed host call cannot modify the
remaining destination suffix. Successful short fills continue. Empty requests make no host call. `fill` preserves buffer
ownership, length, and capacity; `random_bytes` returns one owned buffer or frees the partial buffer before returning
failure. Neither API promises secure erasure. The accepted decision is recorded in
[l1/docs/decisions/0064-secure-operating-system-entropy.md][entropy-adr]. Current contracts are in
[l1/docs/reference/standard-library.md][entropy-library] and [l1/docs/reference/ownership.md][entropy-ownership].

## Secure Temporary Files and Directories

`std.temp` validates and pins the parent, including any trusted alias, before exclusive creation. The returned owner
retains the original object identity independently of the file handle and the public path. A caller can close and
publish a file before cleanup. Cleanup consumes the owner even on failure and reports the failed operation, affected
path, and number of entries removed. See [l1/docs/decisions/0065-secure-temporary-files-and-directories.md][temp-adr].

## Shell-Free Processes and Anonymous Pipes

A process result owns its child and any new parent pipe endpoints. Callers select each inherited stream and retain
ownership of supplied files and pipes. See
[l1/docs/decisions/0066-shell-free-processes-and-pipe-ownership.md][process-ownership].

Executable search uses the parent's environment and anchors the selected spelling before changing the child's working
directory. See [l1/docs/decisions/0067-executable-discovery-and-alias-preservation.md][executable-discovery].

For independent stdout and stderr capture, callers can route each stream to a private file, wait, and read the exact
bytes. See [l1/docs/decisions/0068-explicit-child-output-capture.md][output-capture].

## Wide Time, Monotonic Deadlines, and Explicit Sleep Interruption

`std.time` uses signed `long` seconds and normalized `int` nanoseconds. Checked second arithmetic and explicit
nanosecond carry/borrow retain the wide range; converting a full timestamp to signed nanoseconds would lose it. Calendar
years remain `int`, and unrepresentable calendar or native local-time conversions return `null`.

`deadline_after` and `remaining` sample monotonic time once. `sleep` computes one absolute deadline; successful early
wakes recheck it. Zero sleep avoids host operations and allocation. Unsupported clocks, invalid values, overflow, and
captured host failures remain distinct. Sleep interruption returns the original deadline immediately; callers explicitly
resume with `sleep_until`. The concrete failure constructors are `DeadlineFailed`, `RemainingFailed`, and `SleepFailed`
because L1 enum constructors share module scope. Sleep completion is success; operation-level timeout remains the
consumer's result, independent of interruption or positive partial progress.

Windows QPC deadlines use a private relative timer in chunks of at most one second because QPC and modern relative
timers account for suspension differently. POSIX fallbacks also cap chunks when agreement is unestablished. Native
errors are captured before cleanup; a primary operation failure takes precedence over cleanup failure. No monotonic
source falls back to wall time. Scheduler latency has no hard upper bound.

See [l1/docs/decisions/0050-wide-time-and-monotonic-deadlines.md][time-width] and
[l1/docs/decisions/0051-explicit-sleep-interruption-and-restart.md][time-sleep].

[buffer-range-actions]: ../decisions/0063-synchronous-byte-buffer-range-actions.md
[byte-buffer-decision]: ../decisions/0052-owned-dynamic-byte-buffers.md
[byte-buffer-library]: standard-library.md#stdbytes
[entropy-adr]: ../decisions/0064-secure-operating-system-entropy.md
[entropy-library]: standard-library.md#stdentropy
[entropy-ownership]: ownership.md#stdentropy-randombytesresult
[executable-discovery]: ../decisions/0067-executable-discovery-and-alias-preservation.md
[file-buffers]: ../decisions/0059-presized-byte-buffer-file-transfers.md
[file-flush]: ../decisions/0056-direct-file-io-and-flush-liveness.md
[file-library]: standard-library.md#stdfile
[file-metadata]: ../decisions/0060-opened-object-file-metadata.md
[file-ownership]: ../decisions/0055-result-owned-file-handles-and-repeatable-close.md
[file-positioning]: ../decisions/0057-native-append-and-cursor-independent-file-io.md
[file-sync]: ../decisions/0058-minimum-file-synchronization-guarantees.md
[file-widths]: ../decisions/0062-wide-file-extents-and-bounded-transfers.md
[filesystem-contract]: filesystem.md
[filesystem-identity]: ../decisions/0047-followed-native-filesystem-identity.md
[filesystem-replacement]: ../decisions/0049-filesystem-replacement-and-no-replace-capability.md
[filesystem-resolution]: ../decisions/0048-absolute-anchoring-and-existing-path-canonicalization.md
[filesystem-traversal]: ../decisions/0046-filesystem-paths-and-owned-directory-traversal.md
[filesystem-width]: ../decisions/0037-wide-filesystem-metadata.md
[nullable-widening]: ../../../docs/specs/language/nullable-numeric-widening.md
[os-results]: ../decisions/0045-direct-os-errors-and-io-results.md
[output-capture]: ../decisions/0068-explicit-child-output-capture.md
[pointer-conversions]: grammar.md#mutable-pointer-conversions
[pointer-decision]: ../../../docs/decisions/0033-mutable-pointer-invariance.md
[process-ownership]: ../decisions/0066-shell-free-processes-and-pipe-ownership.md
[startup-reentry]: separate-compilation.md#startup-reentry
[stdlib-io-delivery]: ../decisions/0061-stdlib-first-io-delivery-boundary.md
[temp-adr]: ../decisions/0065-secure-temporary-files-and-directories.md
[time-sleep]: ../decisions/0051-explicit-sleep-interruption-and-restart.md
[time-width]: ../decisions/0050-wide-time-and-monotonic-deadlines.md
[typed-formatting]: ../decisions/0054-typed-string-formatting.md
