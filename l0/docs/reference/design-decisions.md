# L0 Language and Runtime Design Decisions

Version: 2026-12-31

This document records rationale and policy decisions.

Canonical ownership boundaries:

- Compiler architecture and pass flow: [reference/architecture.md](architecture.md)
- C backend implementation/lowering details: [reference/c-backend-design.md](c-backend-design.md)
- Stage 1 contract/index: [specs/compiler/stage1-contract.md](../specs/compiler/stage1-contract.md)
- Stage 2 contract/index: [specs/compiler/stage2-contract.md](../specs/compiler/stage2-contract.md)

## 1. Scope and Goals

The language aims to be:

- small but expressive,
- practical for a self-hosting compiler,
- suitable for systems programming and runtime implementation,
- explicit about safety constraints,
- portable via conservative C99 lowering.

Core policy: language-level behavior should avoid undefined behavior; failures are rejected statically or become defined
runtime aborts.

## 2. Runtime Boundary Model

We keep a layered boundary:

1. L0 language + compiler.
2. L0 std/runtime libraries.
3. Small C kernel/runtime interface (`runtime/dea_rt.h`) with its L0 header-only implementation
   (`runtime/l0_runtime.h`).

Design intent:

- language semantics stay stable,
- platform-specific behavior stays quarantined in the C runtime boundary,
- generated C remains conservative and portable.

Generated L0 C includes `l0_runtime.h` exactly once and owns the implementation definitions. Additional foreign C
translation units include declaration-only `dea_rt.h`. The public `dea_*` types and common `rt_*` declarations are
source-compatible with L1; `l0_*` remains available as the L0 spelling. The levels do not promise binary runtime
interchange: L0 retains generated-unit ownership, while L1 links a runtime archive. Private `_rt_*` helpers, tracker
details, level-mangled records, configuration macros, and packaging are not cross-level interfaces.

## 3. Pointer Model and Address-of Decision

### 3.1 Current pointer model

Current L0 model includes:

- pointer types (`T*`, nullable `T*?`),
- dereference (`*expr`),
- field access with pointer auto-deref behavior (`ptr.field`).

Mutable pointers are invariant because writing through one alias must preserve what every other alias can read. The
compiler checks resolved pointee types before C emission. Runtime address checks alone cannot enforce this rule. See
[l0/docs/reference/grammar.md][pointer-conversions] for examples and
[docs/decisions/0033-mutable-pointer-invariance.md][pointer-decision] for the rationale.

### 3.2 No address-of operator

`&` is intentionally excluded in L0.

Rationale:

- avoids exposing stack-address lifetime hazards,
- keeps ownership/lifetime rules simpler during bootstrap,
- keeps boundary complexity concentrated in runtime/kernel APIs.

### 3.3 Runtime pointer access validation and build modes

Generated pointer dereference, pointer field access, pointer indexing, and `drop` are validated at runtime against an
allocation tracker in checked builds, which are the default. Null, unregistered, freed/quarantined, out-of-range,
wrong-provenance, undersized-drop, and non-base-drop accesses become defined runtime aborts instead of C undefined
behavior.

Key properties:

- Tracked provenance distinguishes raw (`rt_alloc`, `rt_calloc`, `rt_realloc`), `new`, ARC, static, and explicitly
  registered foreign storage. `drop` accepts only `new`, while `rt_free` and `rt_realloc` accept only raw allocations.
  Heap and static string byte spans register lazily at the exact pointer returned by `rt_string_bytes_ptr`, remain
  read-only, and cannot enter either release family.
- Generated drop begin passes the pointee size and alignment and validates them before cleanup touches owned fields.
  This prevents an undersized `new` allocation cast to a larger ARC-bearing type from reaching out-of-bounds cleanup.
- `rt_register_foreign(ptr, bytes, read_only)` makes an external lifetime and extent visible to checked access;
  `rt_unregister_foreign(ptr)` invalidates it without freeing. Registration transfers no ownership, identical live
  registrations are idempotent in checked modes, and foreign storage cannot be dropped, freed, or reallocated by the
  checked runtime. Unchecked mode validates registration arguments but retains no foreign tracker state.
- Checked accesses carry a read or write mode. Stores classify every pointer access on the store path as a write,
  including explicit dereference objects (`(*q).b = ...`) and nested embedded-struct chains (`q.inner.b = ...`), so
  read-only records reject those stores.
- When an assignment selects tracked storage, the same allocation must remain live through replacement. Record reuse or
  a new registration at the same address invalidates the selection. Both checked modes enforce this for recognized
  backing, including after quarantine eviction. A fresh basic lookup can miss an interior address.
- Dropped/freed user allocations pass through a bounded quarantine before their storage returns to the C allocator, so
  use-after-drop is reported with allocation and release locations while the record is quarantined. Heap string blocks
  are untracked and freed immediately on final ARC release: a dangling `rt_string_bytes_ptr` pointer is reported as
  unregistered only until the address range is reused by a later allocation.
- AddressSanitizer builds poison quarantined user payloads until eviction. Generated checked accesses can still consult
  tracker metadata, while a direct stale C access remains sanitizer-visible; eviction unpoisons the range before
  returning it to the C allocator.
- Each generated checked access site keeps one static call-site cache; repeated access from the same site validates with
  a generation compare and a range check. Tracker lookups are O(1) amortized for allocation bases and O(log n) for
  interior pointers.
- The tracker hash table is rebuilt at a capacity sized from the live record count, so sustained alloc/free churn in
  long-running programs purges lookup tombstones at a stable capacity instead of growing the table with the lifetime
  number of frees. Removal also rebuilds when the live count falls below one quarter of the current table capacity, so
  the table contracts after a large live set subsides. Allocation-record pool memory is peak-driven and is never
  returned to the C allocator.
- Quarantine retention is tunable when compiling generated C: `_RT_QUARANTINE_MAX_BYTES` (default 16 MiB) and
  `_RT_QUARANTINE_MAX_COUNT` (default 4096) accept `-D` overrides, for example through `L0_CFLAGS`. Smaller retention
  (including 0) speeds allocation-heavy code by returning freed blocks to the C allocator sooner, at the cost of a
  shorter use-after-drop detection window.
- Retention guidance, backed by the `make bench-runtime` matrix across tcc, clang, and GCC: the default
  `_RT_QUARANTINE_MAX_COUNT=4096` is detection-first and right for development builds; `256` is the suggested setting
  for performance-sensitive checked deployments because it keeps a meaningful detection window while reducing
  allocation-heavy retention costs. The measured benefit and the value of intermediate settings vary by compiler and
  workload, so deployments that need more temporal depth should benchmark their own 1024-or-higher tradeoff. Record-pool
  metadata is peak-driven, tracker-table capacity follows the current live record count with resize hysteresis, and
  quarantined payload memory is bounded by the byte/count caps. Lower caps can therefore reduce both the retained live
  tracker set and freed payload memory. For release performance beyond retention tuning, use `--check-basic` or
  `--unchecked`.
- Native L0 Stage 2 compiler binaries built through the repository helper default to basic checked mode with a
  256-record quarantine limit. `L0_COMPILER_RT_CHECK_BASIC=1` and `L0_COMPILER_RT_QUARANTINE_MAX_COUNT=256` expose those
  compiler-only defaults through Make; setting either variable to an empty value disables that default. Explicit
  `L0_RT_CHECK_BASIC`, `L0_RT_UNCHECKED`, and `L0_RT_QUARANTINE_MAX_*` values override the corresponding compiler
  default, while an existing raw definition in `L0_CFLAGS` takes precedence without duplication. Mode, byte-limit, and
  count-limit selection are independent. These build settings affect the compiler binary itself only: programs emitted
  by that compiler remain full checked with the runtime's normal quarantine defaults unless their own compiler CLI or C
  flags select another mode or retention limit.
- The `l0c --check-basic` flag (valid in `--build`, `--run`, `--gen`; mutually exclusive with `--unchecked` and the
  trace flags) emits `L0_RT_CHECK_BASIC` into the generated C prelude. Basic checked mode keeps exact-base hash
  validation, quarantine, generation caches, null checks, double-drop and untracked-drop diagnostics, exact-base
  ARC/static string read-only protection, and alignment checks for hash-miss accesses. It compiles out the interior
  pointer treap and static-overlap checks, so hash-miss pointer accesses no longer prove allocation containment.
- The `l0c --unchecked` flag (valid in `--build`, `--run`, `--gen`; mutually exclusive with the trace flags) emits
  `L0_RT_UNCHECKED` into the generated C prelude, producing a release build: validation, tracking, and quarantine
  compile out, and allocation/drop call the C allocator directly. Defining `L0_RT_UNCHECKED` through C flags (for
  example `L0_CFLAGS` or the `make` variable `L0_RT_UNCHECKED=1`) achieves the same without the flag. Release builds are
  an explicit opt-out of checked pointer semantics and provide no temporal-safety diagnostics.
- Runtime allocation benchmarks use monotonic wall time and observable pointer escapes so optimized unchecked allocation
  and string loops remain part of the measurement.

### 3.4 No raw pointer arithmetic contract

Pointer arithmetic is not part of L0 surface semantics.

Pointer indexing is also not implemented in L0. Index syntax remains in the frontend AST/checker as preparatory surface
for future array work, but array/slice types do not exist in the language today, so every user-facing indexing
expression is currently rejected during semantic analysis.

## 4. Nullability, Casts, and Introspection

### 4.1 Nullability policy

- `T?` encodes nullable/optional values, `null` is the only empty value of a nullable type.
- Non-pointer nullable values are represented by wrapper forms in generated C (e.g., `l0_opt_*` structs).
- Nullable pointers use pointer-null representation (niche optimization).

The accepted Dea-wide conversion rule applies to L0's `byte` to `int` widening. A plain byte converts to a present
`int?`. Converting a `byte?` to `int?` preserves absence and widens a present byte. Both stages implement the rule,
including nested nullable aliases. See
[docs/specs/language/nullable-numeric-widening.md](../../../docs/specs/language/nullable-numeric-widening.md).

### 4.2 Cast policy (`as`)

Casts are explicit and checked by type rules and runtime helpers where needed.

Important intent:

- narrowing and unwrapping require explicit handling,
- invalid casts are compile-time errors,
- runtime checks are used for defined-failure cases (panic), not UB.

Pointer erasure to `void*` is implicit. The reverse conversion requires `as T*`, including after a raw pointer passes
through a function. Audit the storage and ownership obligations at the cast site.

An explicit cast may remove one optional layer before widening, erasing or recovering its payload. The presence check
runs before payload conversion, so an absent `byte? as int` or `int*? as void*` fails with `unwrap of empty optional`.
See [l0/docs/reference/grammar.md](grammar.md#explicit-optional-unwrap-with-conversion) and
[docs/decisions/0034-optional-unwrap-before-payload-conversion.md](../../../docs/decisions/0034-optional-unwrap-before-payload-conversion.md).

### 4.3 Null propagation operator

The try expression syntax (`expr?`) propagates null out of the current function (returns early) and provides nullable
short-circuiting behavior with explicit type semantics.

### 4.4 Language intrinsics and type introspection

- Bare `sizeof(T)` and `sizeof(expr)` return the size as an `int`. Bare `ord(enum_value)` returns the zero-based variant
  ordinal as an `int`.
- Both names are reserved for intrinsics at module scope. A module declaration named `sizeof` or `ord` is a `RES-0011`
  error, even when unused. Fields and function-local bindings can use either name.
- Qualified calls use ordinary owner lookup. L0 provides no intrinsic module.

## 5. Early I/O Model

Stage-1/early-stage tooling intentionally prefers whole-file and simple console operations over complex streaming APIs.

Rationale:

- enough for compiler bootstrapping and diagnostics,
- avoids premature API surface complexity.

Concrete runtime API names are available in the `sys.rt` module, declared for foreign C in
`compiler/shared/runtime/dea_rt.h`, and implemented by `compiler/shared/runtime/l0_runtime.h`.

See also: [reference/standard-library.md](standard-library.md) for the current `std`/`sys` module API surface.

## 6. Name Disambiguation via Qualified References

Qualified names (`module.path::Name`) select declarations owned by that module. Qualifying a reference with the current
module excludes names introduced by open imports.

Rationale:

- preserve open-import ergonomics for simple programs,
- provide explicit escape hatch for ambiguity,
- avoid introducing aliases/namespaces too early.

## 7. Integer Model Rationale

L0 semantics intentionally avoid inheriting host-C integer vagueness.

Policy:

- `int` is defined as 32-bit signed semantics,
- `byte` is 8-bit semantics,
- runtime helpers enforce defined behavior for overflow/division/mod edge cases.
- unary minus promotes `byte` to `int`; negating the minimum `int` is a defined arithmetic failure, including in
  unchecked pointer mode.

At the stdlib layer, shared integer helper contracts belong in `std.integer`; modules such as `std.time` may consume
those helpers, but they should not own general-purpose arithmetic utilities. The `std.integer` surface remains
integer-focused.

Implementation details of generated helpers and typedef mapping are canonical in
[reference/c-backend-design.md](c-backend-design.md) and `compiler/shared/runtime/l0_runtime.h`.

## 8. Toolchain and Portability Policy

Policy-level decision:

- generated C should stay within conservative C99 usage,
- backend behavior should be deterministic and easy to reason about,
- platform/compiler specifics should be isolated to runtime boundary code.

Operational backend rules belong in [reference/c-backend-design.md](c-backend-design.md).

## 9. Future Evolution

Planned direction:

1. Keep L0 minimal and stable.
2. Expand language features in Dea/L1 when semantics are decision-complete.
3. Continue keeping unsafe/platform-specific details behind explicit runtime boundaries.

## 10. Comparison Operator Scope

The grammar admits `==`, `!=`, `<`, `<=`, `>`, `>=` between any operand types. The type checker intentionally restricts
which operand types each operator accepts; this section records the deliberate rejections.

Ordered comparison on `bool` is not accepted:

- `bool < bool`, `bool <= bool`, `bool > bool`, and `bool >= bool` are rejected as noninteger operands,
- the rejection is a design choice, not a deferred feature: booleans are two labels, not a scalar ordering, and a
  defined `true > false` meaning would add a footgun without a corresponding use case,
- the rejection diagnostic is `TYP-0170`, consistent with other noninteger operand rejections on the relational
  operators,
- callers who want to route on a boolean value should use `if` / `case (b) { true => ...; false => ...; }` or compare
  equality (`b == true`, `b != false`, or the simpler `b` / `!b` expressions).

Equality on `bool` remains accepted, unchanged:

- `bool == bool` and `bool != bool` return `bool`,
- this matches `case (b) { true => ...; }` dispatch and the general policy of treating `bool` as a scalar tag for
  equality but not for ordering.

Rationale:

- The Dea policy prefers a compile-time rejection over a defined-but-misleading ordering.

## 11. String Equality and Ordering

Values of type `string` are ARC-managed immutable byte sequences. Programs compare them for sameness of content, not for
identity of the underlying runtime instance, so their runtime representation (static versus heap, deduplicated or not)
is not observable through operators.

Current policy:

- equality (`==`, `!=`) on `string` compares by content bytes, backed by the runtime helper `rt_string_equals`.
- ordered comparisons (`<`, `<=`, `>`, `>=`) on `string` compare by byte-wise lexicographic order, backed by the runtime
  helper `rt_string_compare`.
- concatenation (`+`) on `string` accepts `string + string`, backed by the runtime helper `rt_string_concat`, and
  returns a fresh owned `string` result without mutating or consuming either operand.
- equality, ordering, and concatenation are consistent across the top-level operators and the corresponding `std.string`
  helper surface.
- string identity, meaning whether two values refer to the same runtime instance, is intentionally not exposed through
  any operator, cast, or intrinsic.

Rationale:

- value-based comparison is the only semantic consistent with `case`-over-string dispatch and with the backend's freedom
  to evolve dedup and arena strategies.
- `rt_string_concat` centralizes allocation and copy behavior, so operator lowering and library helper composition share
  the same ARC ownership contract by construction.

## 12. Runtime Hash Value Policy

Runtime hashes represent semantic values rather than incidental C object representations. Equal semantic values must
produce equal hashes; type tags and optional-state tags deliberately participate in the hash input domain. In
particular, an ordinary `string`, a present `string?`, and an absent `string?` occupy distinct input domains. An absent
optional string therefore does not feed SipHash the same tagged byte sequence as a present empty string.

The result remains a 32-bit hash, so distinct values and domains may still collide. Exact numeric hashes are not stable
identifiers and must not be persisted or used as compatibility fingerprints. Hash values and accidental collisions are
not API guarantees across runtime versions, implementations, keys, or process executions. This policy does not change
language equality or the separate compiler and object-metadata fingerprint paths.

The shared contract is recorded in
[ADR-0021](../../../docs/decisions/0021-runtime-hash-semantic-domains-and-stability.md).

[pointer-conversions]: grammar.md#mutable-pointer-conversions
[pointer-decision]: ../../../docs/decisions/0033-mutable-pointer-invariance.md
