# L1 C Backend Design

Version: 2026-12-31

This is the canonical backend implementation document for the canonical Dea/L1 compiler.

Related docs:

- Compiler architecture and pass flow: [architecture.md](architecture.md)
- Separate-compilation and standalone-link behavior:
  [l1/docs/reference/separate-compilation.md](separate-compilation.md)
- Language/runtime rationale and policy: [design-decisions.md](design-decisions.md)
- Current status snapshot: [l1/docs/project-status.md](../project-status.md)
- External native-library workflow: [l1/docs/user/linking.md](../user/linking.md)

## Overview

Current code generation is implemented in `compiler/src/`:

- the coarse generation API in `backend.l0` and implementation owners under `backend/`
- C emission under `c_emitter/`
- string literal escaping/encoding helpers in `string_escape.l0`

The separate-compilation boundary adds:

- authoritative interface projection and verification in `interface_projection.l0`, `interface_emitter.l0`,
  `interface_fingerprint.l0`, `module_interface.l0`, and `mi_utils.l0`
- shared lifecycle symbol construction in `module_lifecycle.l0`
- verified interface-graph preparation in `link_driver/inputs.l0` and `link_driver/plan.l0`, with opaque native
  host-link orchestration through `link_driver.l0` and its implementation children
- process-wrapper C generation in `wrapper_emitter.l0`

Input is a fully typed analysis result. The backend exposes one production boundary:

- `backend_generate_module(result, target_module, opts, cfg)` emits one source-backed module translation unit for
  `--gen`, `--compile`, `--build`, and `--run`; the resulting objects feed the common verified linker.

`cg_options_from_cli(...)` is the single projection from CLI controls to byte-affecting code-generation settings, so
pure generation, compile-only retention, and build/run retention call the same module operation with the same settings.

L1 has one canonical backend implementation.

## Responsibilities Split

### Backend orchestration (`backend.l0`, `backend/`)

- validates generation preconditions
- selects one canonical source-backed target module for every operational CLI path
- orders type emission using dependency-aware traversal
- lowers statements and expressions into emitter operations
- manages ownership-sensitive cleanup scheduling
- emits function bodies and early-exit cleanup paths

### C emitter (`c_emitter/`)

- emits includes, declarations, definitions, and formatting
- maps semantic types to runtime/C representations
- performs C identifier hygiene and name mangling
- emits helper calls for checked arithmetic, allocation, retain/release, casts, and unwraps
- C-escapes decoded string bytes while neutralizing every historical trigraph spelling without changing runtime bytes

`backend.state` manages lexical scopes. `backend.types` owns target type closure and ordering. `backend.coerce` owns
conversion and `backend.lifetime` owns independent retain/release and drop operations. `backend.lower` keeps the
mutually recursive expression, statement, and registered-cleanup kernel together. `backend.stmt` sets up function
bodies, and `backend.output` assembles the translation unit. `backend.expr` contains independent expression helpers and
static-initializer recursion.

Emitter consumers import `c_emitter.state` for buffers and lifecycle, `abi` for mangling, `types` for C spelling,
`wrappers` for dependency-ordered wrapper definitions, and `declarations`, `expr`, `stmt`, or `lifetime` for their
output contracts. `c_emitter.type_names` is a lower dependency shared by spelling and wrappers. These boundaries
preserve all emitted text and ownership operations; no helper-forwarding facade is provided.

### Interface and lifecycle projection

- emits and verifies the `entry;` record along with ordered `import module`, `require`, and `link` operational records
- derives the interface entry marker and native `I5entry` from one shared source-entry predicate
- projects first-occurrence non-virtual imports without mutating exact source-import storage
- keeps operational manifests outside the public-interface fingerprint

## Generated Unit Layout

### Per-module output

`backend_generate_module` emits definitions for exactly the selected source-backed module. Its generated C contains:

1. the file header, runtime includes, forward declarations, and required type declarations;
2. external declarations for provider-owned source and interface values and functions consumed by the target;
3. storage and non-extern function definitions owned by the target module, with export-driven linkage;
4. one external `I4init` definition and one external `I4fini` definition; and
5. an external `I5entry` bridge only when the target defines a resolved, zero-parameter, non-extern source `main`.

Imported non-extern L1 values and functions are declared under their provider-owned LBI names but are never defined by
the consumer translation unit. Imported C `extern` functions retain their declared C spelling. Exported target
definitions keep external linkage; non-exported target definitions use `static`. Compiler-generated `I` symbols remain
external regardless of the source export manifest.

Module output contains no process-level C `main`, legacy global init chain, or calls to dependency lifecycle functions.
The common link path used by standalone link and build/run owns the executable wrapper and cross-module ordering.

`--gen` resolves the selected target from source, resolves imports interface-first under `MRP_ALLOW_SOURCE_FALLBACK`,
and writes this per-module output to stdout or one exact requested file. A selected valid interface is sufficient
without native siblings; generation neither discovers objects nor invokes host tools.

Compile-only writes the same per-module C bytes, the host-compiled relocatable object, and the corresponding
fingerprinted interface into one sibling transaction directory. Canonical module-relative C and object paths are the
host compiler's visible inputs within that transaction. Bare compiler names are frozen to their invocation-time command
search result before the working-directory change. Debug-producing GNU-style options receive a stable `.` compilation
directory when the configured name, canonical filesystem target, or recognized Darwin system-alias identity identifies
Clang or GCC; compiler invocation retains the selected alias. This is a driver-controlled path-neutrality guarantee, not
a byte-identity guarantee for native objects. The driver publishes the object before the interface; `--keep-c` also
selects the exact staged C for publication. Sequential renames provide successful/new and recoverable-failure/prior
endpoints, not an atomic reader-visible snapshot: paths may be absent or from different generations during publication
or rollback, concurrent access requires external serialization, and failed rollback retains recovery files. The backend
does not own staging, rollback, or destination-path policy.

Build/run uses a publication-free adapter around the same module generator, interface projection, and object compiler.
It stages canonical module-relative `.c`, `.o`, and `.l1m` files inside the command-owned workspace, compiling source
nodes once in dependency-first order. Explicit interface-backed providers keep their caller-owned `.l1m + .o` pair;
their C is neither required nor regenerated. Managed bundled providers receive exact copied semantic interfaces and
native objects from a matching complete profile. The common linker consumes the complete source/interface object set
plus foreign objects and selects the requested source target's `I5entry`.

On native Windows, each compile-only and build/run source-object transaction validates the resolved compiler, exact
option/include/input/output words, working directory, and capture names for shell expansion, quote, and line-break bytes
before invoking `cmd.exe`. The later common-link preflight independently covers wrapper compilation and linking.

With `--keep-c`, build/run copies each command-generated application C file into the mirrored `.dea-c` tree and copies
the exact wrapper source used for compilation as `__dea_wrapper.c`. Managed bundled C is regenerated through the same
canonical module backend and selected toolchain inputs, independently of optional profile scratch. Objects and staged
interfaces remain private. The private wrapper compiles beneath hidden `.link/` scratch, so a valid source module named
`__dea_wrapper` does not collide during ordinary build/run. Keep-C rejects that root module name and ASCII case variants
because the public tree reserves the same filename and supported filesystems may compare it case-insensitively.

For identical source, resolved graph, verified interfaces, fingerprints, code-generation settings, and compiler version,
each module file is byte-identical across `--gen`, compile-only keep-C, build keep-C, and run keep-C. Output
destinations, caller mode, and private workspace names do not affect the bytes. Explicit interface/object providers
contribute no C file and are never regenerated. The wrapper is excluded from module identity because it is a separate
link artifact with no `--gen` or compile-only form.

Generated module C contains no `I8metadata`, `I7imports`, metadata byte arrays, replacement anchors, or volatile
retention reads. The sibling `.l1m` carries target identity, public fingerprint, entry presence, first-occurrence
ordered non-virtual imports (including side-effect-only imports), and provider expectations.

### Standalone executable wrapper

`wrapper_emitter.l0` receives one already verified dependency-first module order plus the selected entry module. It
emits a separate C99 translation unit that:

1. includes `dea_rt.h`;
2. declares every linked Dea module's external `I4init` and `I4fini`;
3. declares only the selected module's `I5entry`;
4. defines the link set's only process-level `main(int argc, char **argv)`;
5. calls `_rt_init_args(argc, argv)`, each initializer in dependency-first order, the selected entry bridge, and each
   finalizer in exact reverse order; and
6. returns the normalized status supplied by `I5entry`.

The wrapper has no foreign-object-specific declarations or lifecycle calls. It is compiled to a standalone relocatable
object before the final host link. The final command places the wrapper object first, retains the complete user stream
of Dea objects, foreign objects, libraries, search paths, translated rpaths, and raw host-driver words in encounter
order, appends the selected runtime inputs by exact path, and adds `-lm` for non-MSVC compiler families because
interface manifests do not encode `sys.real` use. `L1_CFLAGS` and `--c-options` configure wrapper compilation and
managed bundled generated-C preparation, and are deliberately absent from the final-link command words. The wrapper
object must be a no-follow regular file, but Dea does not inspect its native format or embedded controls;
caller-selected compiler options may therefore encode toolchain-specific linker controls that the final linker honors
outside the typed native-operand model.

Recognized GCC and Clang driver names plus exact `cc` receive rpaths as repeated `-Xlinker` option/value words so commas
remain intact. TinyCC receives `-Wl,-rpath=VALUE`; comma-containing values are rejected because that syntax would split
them. The link driver diagnoses Windows and unknown family combinations before wrapper compilation. Object-suffixed
library/raw inputs and response, file-list, or driver-config indirection fail during CLI parsing; every accepted raw
argument is otherwise emitted as the original single driver word. MSVC also rejects canonical `-l` / `-L` entries
because correct `/link` placement would require a distinct final-command layout; explicit raw `.lib` inputs remain
host-driver-defined.

## Type Lowering

### Builtins

- `int` lowers through the runtime integer typedefs in `compiler/shared/runtime/include/dea_rt.h`
- `byte`, `bool`, and `string` likewise lower through runtime-defined C-facing types
- `float` lowers to C `float` only when the enforced L1 floating-point contract is satisfied
- `double` lowers to C `double` only when the enforced L1 floating-point contract is satisfied
- `void` lowers to C `void`

Current L1 Binary Interface (LBI) naming policy is:

- Value symbols use the tagged-section encoding `__deaM<seg_len><seg>...N<sym_len><sym>[type-component]`, where the `M`
  section length-prefixes each module-path segment and the `N` terminal length-prefixes the value name. Functions append
  their function type component, so `std.integer::abs` with type `func(int) -> int` mangles as
  `__deaM3std7integerN3absF1ii`; plain `let` and `const` bindings omit the type component.
- Struct and enum type symbols use `S` and `E` terminals, for example `demo.main::Point` -> `__deaM4demo4mainS5Point`
  and `demo.main::Color` -> `__deaM4demo4mainE5Color`.
- Compiler-generated module symbols use the same `M` module section plus an `I` infrastructure section. Every module
  output defines external `I4init` and `I4fini` functions. A module with a resolved, zero-parameter, non-extern source
  `main` also defines external `I5entry`; for example, `std.integer` init is `__deaM3std7integerI4init`. No embedded
  identity or import arrays are emitted. This avoids collisions between dotted and underscored module names while
  keeping compiler infrastructure distinct from source-level values and nominal types.
- The encoding uses only ISO C99 identifier characters; no GCC `$`-in-identifier extension is required. See
  `l1/docs/specs/compiler/abi.md` for the normative spec.
- Exported symbols keep global linkage in generated C and the resulting object file.
- Non-exported top-level symbols are emitted as `static` to allow C compiler optimization.
- Exported `const` bindings are emitted with global linkage (without `static`) to satisfy ABI linking, overruling the
  internal-only `static const` default for non-exported constants.
- `DEA_*` for public generated/runtime preprocessor names.
- `rt_*` for stable runtime API entry points used by generated C and stdlib declarations.
- `_rt_*` for private runtime helpers.
- `_dea_*` / `_DEA_*` for other private runtime names.

Struct fields, named enum payloads and variant union members follow the shared L0/L1 member spelling rule. A C keyword
from the emitter's list, a known runtime-header macro name, or a name starting with `__`, `_` plus an uppercase letter,
`L0_`, `DEA_` or `dea_field_` receives one leading `dea_field_`. Other names keep their source spelling. For example,
`sizeof` becomes `dea_field_sizeof` and `dea_field_sizeof` becomes `dea_field_dea_field_sizeof`. Module interfaces
retain the Dea names. A separately compiled consumer applies the same fixed mapping when emitting C.

The emitter uses these rules to ensure C identifier hygiene and stable link-time identity. The entire `__dea` prefix is
reserved for generated L1 source and compiler infrastructure. Standalone link does not inspect native symbol tables to
enforce that reservation on caller-supplied objects; collisions surface through the host linker.

Generated output now includes the public runtime header `dea_rt.h`. The internal helper `dea_siphash.h` lives only in
the compiled runtime implementation and is not part of the generated-C surface or the public L1 ABI.

Runtime artifacts are derived per toolchain/configuration by managed preparation. Normal compiler families use
`libdea_rt.a`, `libdea_rt_traced.a`, `libdea_rt_check_basic.a`, or `libdea_rt_unchecked.a`; TinyCC profiles contain the
complete matching raw-object set. Managed stdlib C and runtime C use the same selected compiler, but runtime C uses
compiler-owned `-O2 -std=c99`, variant defines and 16 MiB / 4096-record checked tuning rather than arbitrary application
flags. Supported target/ABI/sysroot settings apply to both. Runtime-include overrides affect the native configuration;
runtime-library overrides select only the final runtime input and do not make profiles partial.

Bootstrap supplies public headers and verified bundled interfaces independently of native runtime construction.
Build/run/link obtain matching native support on demand. Final inputs remain exact paths after the encounter-ordered
user stream, so user `-L` paths cannot shadow the selected runtime. An explicit runtime-library override selects its
exact archive and takes priority over automatic TinyCC raw-object selection. See
[l1/docs/reference/stdlib-preparation.md](stdlib-preparation.md) for ownership, identity and conservative reuse.

`make runtime` remains a separate developer workflow producing archives under `$L1_BUILD_DIR/lib` and TinyCC objects
under `$L1_BUILD_DIR/runtime/tcc/{default,traced,check_basic,unchecked}/`. Its content-sensitive configuration stamps
track `L1_RUNTIME_CC`, runtime flags, mode defines and baked tuning, preserving incremental rebuilds. Those Make
controls and products do not implicitly configure or supply managed native profiles. The test targets explicitly build
these artifacts for the standalone runtime harnesses; `build` does not.

### Floating-point backend contract

For FP-using programs, the generated C header now emits explicit compile-time checks instead of assuming every host C
target is acceptable.

Current enforcement:

- generated C includes `float.h` and `math.h` and rejects targets that do not provide `INFINITY` and `NAN`
- generated C requires `FLT_RADIX == 2`, `FLT_MANT_DIG == 24`, `FLT_MIN_EXP == -125`, `FLT_MAX_EXP == 128`,
  `DBL_MANT_DIG == 53`, `DBL_MIN_EXP == -1021` and `DBL_MAX_EXP == 1024`
- generated C rejects macro-visible fast-math configurations such as `__FAST_MATH__` and MSVC `/fp:fast`
- build/run mode also rejects known-invalid explicit `L1_CFLAGS` / `--c-options` such as `-ffast-math`, `-Ofast`,
  `-ffinite-math-only`, `-fno-signed-zeros`, `-funsafe-math-optimizations`, `-fassociative-math`, and
  `-freciprocal-math`

The runtime compiles `dea_rt_math.c` separately. Both translation units check these formats and reject fast-math,
finite-only and MSVC `/fp:fast` macros. TinyCC reports a nonzero `__FINITE_MATH_ONLY__` even in its ordinary mode, so
only that macro has a TinyCC exception. The runtime guard applies to all check modes, tracing and managed preparation,
including independent `L1_RUNTIME_CC` and `RUNTIME_CFLAGS` selections.

### Numeric conversion lowering

The compiler rounds literals with decimal digits and integer powers of two and five. It keeps a sticky bit for discarded
nonzero digits, rounds ties to even and emits exact typed decimals or signed C infinity constants. `_rt_narrow_float`
handles NaNs, infinities and both overflow intervals before narrowing a finite binary64 operand. Between `FLT_MAX` and
the midpoint `2^128 - 2^103`, the result is the signed finite maximum. At or beyond the midpoint it is signed infinity.
The native cast runs only within the finite binary32 range.

`_rt_convert_real` receives a single evaluated operand at its L1 precision, widening binary32 exactly. It rejects NaN
and tests the following exact binary64 bounds before any C integer cast.

| Destination                 | Lower bound        | Exclusive upper bound |
| --------------------------- | ------------------ | --------------------- |
| Unsigned width `w`          | `x > -1`           | `2^w`                 |
| Signed width `w` through 32 | `x > -2^(w-1) - 1` | `2^(w-1)`             |
| `long`                      | `x >= -2^63`       | `2^63`                |

No binary64 value lies strictly between `-2^63 - 1` and `-2^63`. The upper half of `ulong` is converted after
subtracting `2^63`, then restoring the high bit. Checked failures report `non-finite real to <T> cast` or
`real to <T> cast overflow` through the arithmetic panic path, independently of pointer checks.

The three conversion intrinsics read the success flag and saturated payload from the same real helper or the
corresponding signed or unsigned integer helper. Integer lowering restores `byte` and `ushort` width after unary minus.
Range comparisons retain the full integer domain. `try_cast` saves one result before constructing the nullable wrapper.
Only the source contributes startup reads or runtime effects. These helpers need neither `sys.real` nor additional host
math linkage.

### Structs, enums, pointers, and nullable values

- user-defined structs lower to C structs with mangled LBI names
- enums lower to tagged unions with LBI-mangled tag names
- function pointer types lower to signature-specific `dea_func_*` typedefs over plain C function pointers
- variadic L1 function types lower their final `T...` parameter as the same `T[]` descriptor used by fixed slice
  parameters; semantic and LBI identity still distinguish the two function types
- pointer-shaped nullable values use `NULL` representation
- non-pointer nullable values lower to wrapper structs carrying `has_value` plus the wrapped value
- suffix order therefore affects layout visibility across modules: `T*?` remains a pointer-shaped nullable and needs
  only `T`'s declaration, while `T?*` points to a wrapper whose definition embeds `T` and needs `T`'s full layout
- non-null values used in matching nullable contexts lower to present wrappers; for example, returning `0 as ulong` from
  a `ulong?` function stores the converted `ulong` payload in `dea_opt_ulong`
- explicit integer casts to nullable integer targets lower as a checked cast to the inner C type followed by wrapper
  construction; for example, `0 as ulong?` lowers through the same `int` to `ulong` range check as `0 as ulong`
- fixed-size arrays lower to generated wrapper structs named with the ABI type-component layer, for example `byte[1024]`
  -> `__deaA1024_h` and `int[2][3]` -> `__deaA2_A3_i`; the wrapper contains one `data` field, and adjacent dimensions
  lower as contiguous C arrays such as `data[2][3]`
- slices lower to generated descriptor structs named from the element ABI type-component, for example `int[]` ->
  `__deaWi` and `int*[]` -> `__deaWPi`. Each descriptor holds a length and a pointer to the element type. Descriptor
  copies are ordinary value copies with no retain, release, cleanup, or ownership transfer.

The generated C descriptor for `int[]` has the following layout.

```c
typedef struct __deaWi {
    dea_int len;
    dea_int *data;
} __deaWi;
```

Static optional initialization follows the same recursive injection rule as local construction. Each additional layer is
present around the complete source, including Boolean `false` and string literals. Direct bindings, aggregate fields,
enum payloads and array elements preserve the same tags as equivalent deferred initialization. Existing optional source
values use runtime initialization when their presence must be inspected.

### Callable and optional type names

The emitter names a function pointer `dea_func_<key>`. The key starts with `fn_<arity>` and appends
`_<length>_<component>` for the result, then for each parameter in declaration order. The decimal length counts the
bytes in the complete component key. Nested callables use the same encoding recursively. A zero-argument callable has
only a result component.

| L1 signature                    | Generated C typedef                       |
| ------------------------------- | ----------------------------------------- |
| `func() -> int`                 | `dea_func_fn_0_3_int`                     |
| `func(int, int) -> int`         | `dea_func_fn_2_3_int_3_int_3_int`         |
| `func(func(int) -> int) -> int` | `dea_func_fn_1_3_int_16_fn_1_3_int_3_int` |
| `func(int) -> func(int) -> int` | `dea_func_fn_1_16_fn_1_3_int_3_int_3_int` |

Aliases resolve before naming. Safe and unsafe callbacks with equivalent C signatures share a typedef. A variadic tail
has the same descriptor as its fixed-slice equivalent, so those signatures also share a typedef. Semantic compatibility
and unsafe-call checks still apply.

Array and slice components use their exact generated C identifiers in callable keys and enclosing `dea_opt_*` names. For
example, arrays of one safe or unsafe `func(int) -> int` have distinct C types `__deaA1_F1ii` and `__deaA1_XF1ii`. Their
optionals must therefore use distinct typedefs even though the elements share one function-pointer typedef.

Regenerate C and rebuild affected providers and consumers together after upgrading. Rebuild the compiler and bundled
interfaces with `make build` and let normal preparation refresh managed native inputs. The former flattened typedefs
have no compatibility aliases. LBI link symbols, interface serialization and semantic fingerprints are unchanged.

### C declaration order

Each translation unit collects the synthesized types required by its selected declarations, imported signatures and
layouts, annotations, expressions, intrinsics and variadic packs. The emitter keys them by their existing C typedef
names. An ordinary function declaration contributes its parameter and result dependencies. A function used as a value
also needs the function-pointer typedef.

The backend forward declares nominal tags and orders struct and enum definitions by their by-value dependencies. Before
opening each definition, the emitter visits the types of all fields and payloads. Storage in arrays and optional
wrappers requires a complete element or payload. For example, `int[][2]` needs the complete `__deaWi` descriptor before
its array definition. A field of type `func(int[]) -> int` needs the descriptor name before the callable typedef, then
the typedef before the field.

Pointers, slice data pointers and C function prototypes can name an incomplete struct. When a referenced wrapper embeds
a nominal value, the emitter can introduce the typedef first and complete its tagged struct later. Consider a node that
points to an array of its own type.

```dea
struct Node { next: Node[1]*; }
```

Here the emitter declares the array name before defining `Node` and lays out the array storage once `Node` is complete.
Optional wrappers that embed nominal values use the same tag in every translation unit, including those that need no
forward declaration. Pointer-shaped optionals keep their niche encoding.

The emitter requests either a C name or a complete layout at each use. A name request stops at any wrapper with a stable
struct tag. This applies to an enclosing array of row descriptors even when the descriptor points back to the nominal
type being declared. Callable typedefs and anonymous optional wrappers must be defined to supply their names. Storage
requests complete the types stored by value. Raw row typedefs require the complete ultimate element layout.

The signature checker and nominal ordering share the query for a nominal embedded by value. It follows arrays and value
optionals and stops at pointers, slices and callables. Slice escape checks and exported visibility use their own rules.

The emitter tracks forward declarations, definitions being visited and completed definitions separately. A sorted pass
completes remaining types before value declarations, including wrappers used only in function bodies. Each typedef and
layout appears once. Analysis rejects by-value cycles with `SIG-0040`.

Wrapper guards preserve the case of the complete generated type identity. A field using `Box?` and a field using `BOX?`
therefore receive independent definitions, including through arrays and slices. Forward declarations and completed
layouts use the same guard. Immediate optional builtins retain the shared runtime's uppercase guard spellings.

Ordinary variadic call lowering registers the exact array type used for each nonempty pack. Direct and indirect calls
share this decision in their selected semantic context. Empty and spread tails need no new pack type. There is no
predictive syntax scan for packs. To emit declarations before use, the backend buffers bindings, prototypes, lifecycle
functions, function bodies and the entry bridge with the same emitter. It then completes the collected wrappers and
appends the buffered lines once. Trace settings, temporary numbering and source line directives use one emission
session. Each module collects its own requirements from target code and consumed signatures.

## Statement and Expression Lowering

Implemented lowering currently includes:

- literals, local/global references, unary/binary operators, direct and indirect calls, field/index access, casts, and
  constructors
- `new` allocation and sized `drop` begin/finish via runtime helpers; begin validates exact `new` provenance, pointee
  extent, and alignment before recursive owned-field cleanup
- `if`, `while`, `for`, `match`, `case`, `with`, `break`, `continue`, and `return`
- `expr?` null-propagation lowering with early return on empty
- checked integer arithmetic and narrowing via runtime helpers; signed unary negation uses checked zero-subtraction,
  followed by checked narrowing for `tiny` and `short`
- integer shifts use typed runtime helpers after common-type conversion; helpers reject invalid counts, check signed
  left-shift results, preserve unsigned high-bit discard, and implement arithmetic signed right shift
- contextual array literals, array constructors, `new T[N]`, `sizeof(T[N])`, whole-array value copies, and checked array
  indexing
- `len` and `slice` intrinsics, contextual `T[N] -> T[]` conversion, and checked slice indexing
- variadic direct and indirect calls, including empty descriptors, scope-owned fixed-array packs, and pass-through
  `pack...` slice forwarding

## Assignment selection and validation

The backend selects **where to write** before it evaluates **what to write**. The right-hand side (RHS) can change the
value in that slot. The same rules apply in a `for` update.

1. Evaluate the left-hand side once, from left to right. Follow intermediate pointers, fields and indexes. Finish the
   required destination checks without reading the final slot's contents.
2. Evaluate and convert the RHS. For ARC data, retain borrowed references or transfer an owned result.
3. In checked builds, revalidate any tracked storage that could have been invalidated before accessing the slot again.
4. Release the **current** ARC occupant once, install the incoming value and clean up remaining temporary owners.

If `?` propagates on either side, completed effects survive. Control goes through the usual exit cleanups and skips the
remaining assignment steps. See [l1/docs/reference/grammar.md](grammar.md#52-assignments) and
[l1/docs/reference/ownership.md](ownership.md#41-arc-assignment-replacement-semantics).

### Bindings, fields and fixed arrays

The pseudo-C examples shorten generated names and omit source locations. `check_bounds` stands for the emitted range
test and panic on failure. A named binding already identifies its slot. For a field or dereference, a saved address
suffices when the backend can prove that both operands preserve the backing storage.

```c
// x = y;  The binding already identifies the destination.
x = y;

// obj.inner.field = value;  Select the field in the original object.
dea_int *slot = &obj.inner.field;

// Store through the saved address.
*slot = value;
```

The proof accepts simple reads, literals and a conservative subset of scalar operations. Calls, `?` and indexing fall
outside that subset. Both of these assignments to a local `int[N]` array therefore use a local `_rt_pending_access`.

```dea
arr[i] = value;
arr[i] = compute();
```

In the second assignment, the backend captures `i` and selects the element in the original array before `compute()` can
change `i`. An out-of-bounds index prevents the call.

```c
_rt_pending_access pending = {0};

// Capture the index once and check it before the RHS runs.
dea_int index = i;
check_bounds(index, N);

// Record the destination in the original array.
_rt_select_slot(&pending, &arr.data[index], sizeof(dea_int));

// Evaluate the RHS. The call may change i.
dea_int incoming = compute();

// Recover the selected element without reading i again.
dea_int *slot = _rt_resume_slot(
    &pending, sizeof(dea_int), _RT_ALIGNOF(dea_int)
);

// Commit the store.
*slot = incoming;
```

For a local array, `_rt_select_slot` saves the address itself. For a tracked allocation, `pending` holds the tracker
record and generation observed at selection. A recursive call can refresh the static site cache without changing that
copy. `_rt_select_slot` saves the final byte offset. `_rt_resume_slot` checks liveness and generation before deriving an
address, then checks extent, alignment and write permission. The tracker stops before generation wrap. An untracked
lookup does not erase earlier evidence. The runtime can detect a new registration on resumption.

### A field inside an indexed row

Consider an assignment to a string field in an embedded array.

```dea
get_table().rows[next_index()].name = make_name();
```

Here `get_table()` returns a pointer to a tracked `Table` whose `rows` field is an embedded `Row[N]`. The backend saves
the address of the original array wrapper across `next_index()`. Saving that address does not keep the table alive. If
the call frees the table, a checked build detects the lost identity before checking the index or evaluating
`make_name()`.

```c
static _rt_ptr_site site = {0};
_rt_pending_access pending = {0};

// Evaluate the base once and keep the address of the embedded array.
Table *table = get_table();
Table *base = _rt_capture_ptr_site(
    &pending, &site, table, sizeof(Table), _RT_ALIGNOF(Table), _RT_ACCESS_WRITE
);
RowArray *rows = &base->rows;

// Evaluate the index. The call may free the table.
dea_int index = next_index();

// Confirm the table is still live before checking the index.
_rt_confirm_access(&pending);
check_bounds(index, N);

// Record the destination without reading the name.
_rt_select_slot(&pending, &rows->data[index].name, sizeof(dea_string));

// Evaluate the RHS. The call may replace the name.
dea_string incoming = make_name();

// Recover and revalidate the destination.
dea_string *slot = _rt_resume_slot(
    &pending, sizeof(dea_string), _RT_ALIGNOF(dea_string)
);

// Release the current name and install the new one.
rt_string_release(*slot);
*slot = incoming;
```

If `make_name()` replaces A with B in the selected field and returns C, the call releases A. The outer assignment
releases B and installs C. Reading the old string during selection would release the wrong value.

Adjacent fixed dimensions use raw C array rows. A whole-row store selects the actual row type and size. An indexed row
used as a value copies into the array wrapper before the usual retain-on-copy logic. After revalidation, cleanup walks
the current row in reverse order and `memcpy` transfers the secured elements into that row. Direct indexing and mutable
slice creation continue to use original storage.

### Slices, raw pointers and propagation

Now consider a write through a slice where the RHS can propagate absence.

```dea
items[next_index()].name = maybe_name()?;
```

Here `items` is a `Row[]` slice. The backend captures both the data pointer and length before `next_index()` can change
the descriptor. For an index that might invalidate storage, `_rt_watch_base` records any known backing of a nonempty
slice or raw pointer. When such an index completes, `_rt_confirm_access` runs before conversion and bounds checking.
Slice accesses permit initially untracked backing such as a local array.

```c
static _rt_ptr_site site = {0};
_rt_pending_access pending = {0};

// Save both slice fields and watch the backing storage.
RowSlice view = items;
_rt_watch_base(&pending, view.data, view.len > 0);

// Evaluate the index once. The call may change items.
dea_int index = next_index();

// Recheck the backing storage and use the saved length.
_rt_confirm_access(&pending);
check_bounds(index, view.len);

// Select the row and record the address of its name field.
Row *row = _rt_capture_index_ptr_site(
    &pending, &site, view.data, index, sizeof(Row),
    _RT_ALIGNOF(Row), _RT_ACCESS_WRITE | _RT_ACCESS_UNTRACKED_OK
);
_rt_select_slot(&pending, &row->name, sizeof(dea_string));

// Evaluate the RHS. Propagate absence before touching the slot again.
dea_opt_string result = maybe_name();
if (!result.has_value) goto propagate_absence;
dea_string incoming = result.value;

// Recover and revalidate the destination.
dea_string *slot = _rt_resume_slot(
    &pending, sizeof(dea_string), _RT_ALIGNOF(dea_string)
);

// Release the current name and install the new one.
rt_string_release(*slot);
*slot = incoming;
```

Here `propagate_absence` stands for normal exit cleanup. An absent result skips resumption, release and store. If the
index itself uses `next_index()?` and propagates, control leaves before confirmation, bounds checking or the RHS. These
rules also preserve the effects of earlier calls.

Indexed reads use the same base capture and index checks. Slice lookup misses are cached by address and the next
registration generation. In the single-threaded tracker every insertion advances that generation and deletion alone
cannot create a hit. The slice representation is unchanged.

### What `--unchecked` removes

`--gen --unchecked` defines `DEA_RT_UNCHECKED` before including the runtime header. An `unsafe` block lowers as an
ordinary lexical block with the same cleanup edges. Consider a raw pointer write inside an unsafe context.

```dea
p[i] = value;
```

Here `p` is an `int*` and `i` is an `int`. The generated assignment still contains the same temporaries, site
declarations and helper calls as in a checked build.

```c
_rt_pending_access pending = {0};

// Evaluate the base and index once.
dea_int *base = p;
dea_int index = i;

// Compute and save the element address without tracker checks.
static _rt_ptr_site site = {0};
dea_int *dst = _rt_capture_index_ptr_site(
    &pending, &site, base, index, sizeof(dea_int), _RT_ALIGNOF(dea_int), _RT_ACCESS_WRITE
);
_rt_select_slot(&pending, dst, sizeof(dea_int));

// Evaluate the RHS.
dea_int incoming = value;

// Recover the saved address without revalidation.
dea_int *slot = _rt_resume_slot(
    &pending, sizeof(dea_int), _RT_ALIGNOF(dea_int)
);

// Commit the store.
*slot = incoming;
```

The unchecked runtime compiles out pointer validation even at `-O0`. Ordinary pointer captures return their input.
Indexed captures compute the base address plus the byte offset. `_rt_watch_base`, `_rt_save_access` and
`_rt_confirm_access` do nothing. `_rt_select_slot` stores the raw address in `pending.offset` as a `uintptr_t`.
`_rt_resume_slot` converts it back to a pointer without consulting the tracker.

After inlining, a C optimizer can eliminate the helper calls, unused site cache, pending record and redundant copies,
leaving a direct indexed store. Unoptimized builds can retain calls and stack temporaries. A destination selected before
a call may still need a register or stack slot across that call.

Fixed-array and slice bounds checks remain unless the optimizer proves them redundant. Raw pointers have no length
bound, but checked index conversions still apply. Evaluation order, `?` propagation and ARC ownership rules apply in
every mode. For a table that stays live, the indexed field example can reduce to this equivalent sequence.

```c
// Evaluate the base and index once, in order.
Table *table = get_table();
dea_int index = next_index();

// The array bounds check still precedes destination selection.
check_bounds(index, N);
dea_string *slot = &table->rows.data[index].name;

// Evaluate the RHS.
dea_string incoming = make_name();

// Release the current name and install the new one.
rt_string_release(*slot);
*slot = incoming;
```

## Ownership and Cleanup Model

The backend is responsible for scheduling cleanup; the emitter materializes the concrete C.

Key rules:

- ARC-managed `string` values use runtime retain/release helpers
- comparisons register owned ARC operands before consuming them, including optional null checks and string comparisons;
  condition-leaf scopes clean them on both outgoing paths, while boolean values use surrounding-scope cleanup
- optional-to-optional equality snapshots each operand exactly once before the inline presence/payload comparison;
  borrowed ARC snapshots retain before lowering the next operand and register for cleanup on normal and early exits
- borrowed extraction classification follows identity casts, unwraps, and `?` back to the source; an ARC optional wrap
  creates a new owner and retains a borrowed payload once
- field and index projections register fresh ARC-bearing aggregate bases; array bases are registered before index
  evaluation so early index exits clean them, while raw nested rows preserve the enclosing array's ownership
- `for` updates clean temporary owners inside each iteration's emitted C block
- the caller retains a borrowed ARC argument if its owner can be replaced, and reuses an existing owner for a stable
  local or a materialized temporary
- writes and mutable array exposure mark the resolved binding, so a by-value parameter at risk of replacement acquires
  independent ownership on entry
- ARC payload bindings acquire ownership at arm entry
- shadowing bindings and nested owned `match` and `case` operands have distinct C names so an early exit cleans each
  slot once
- a direct return can move an owned local when cleanup cannot overwrite it, otherwise the backend saves an owned result
  before running cleanup
- an overriding exit releases the abandoned result and skips scopes already unwound
- each loop body scope carries its `break` and `continue` labels. A jump from `with` cleanup cleans through the first
  loop body enclosing the cleanup site and uses that scope's label, preserving owners outside that loop
- scope exit cleanup runs in reverse declaration order
- early exits run pending `with` cleanup before normal owned-value cleanup
- block cleanup reserves nullable header slots initialized to `null`. Only cleanup can see a reserved slot before its
  initializer finishes. Earlier header items and the initializer itself still resolve outer bindings. The guard for
  non-nullable bindings covers inferred and annotated types even in a short-circuited branch
- `for` initialization and update execute in the surrounding loop context; body loop control alone targets the new
  `for`, and condition-false/body-break exits clean initialization-scope ARC values once
- both cleanup forms report whether control can fall through. Only a surviving path emits the remaining releases, outer
  cleanups and original jump or return. A replacement unwinds from its own scope and releases an abandoned ARC result
  once. Unconditional replacements emit one evaluation per operand and one final return
- statement analysis records entry and fallthrough in each cleanup context. Startup checks, slice checks and lowering
  consume these outcomes. A direct body and its equivalent braced form route surviving continues to the same update. A
  transfer in that update uses the enclosing loop's labels
- the settled outcome of the whole `if`, `case` or `match` determines whether a pending exit resumes. A missing fallback
  can supply a real continuation. A dead arm supplies none. Dispatch evaluates the scrutinee once and omits impossible
  arms from switches and comparison chains, including their labels and conversions
- a proved `if` evaluates its condition once. Both C edges lead to the selected scoped body or the continuation. This
  makes a definite return visible to the C compiler. An exhaustive terminal switch can still need the existing
  unreachable marker after the switch
- lowering restores fallthrough after emitting the failure branch of a tagged or pointer `?`. A cleanup transfer in that
  branch leaves the success path's body and ARC cleanup intact. Lowering omits statements after unconditional transfers
  and branches marked dead by flow analysis
- inline cleanup emits the registered statements in reverse order through the first explicit transfer. The checker
  rejects value accesses to skipped header slots, including nullable slots. A cleanup-local declaration can still shadow
  a skipped header name
- inline cleanup uses expression types, intrinsic targets and exact local bindings for its registered prefix. Slice
  lifetime analysis uses the same metadata. The checker records reachable prefixes independently of their types.
  Propagation precedes registration. A completed return operand registers its own cleanup before transferring
- flow-proven Boolean gates omit skipped logical operands while retaining evaluation of the left operand. An unreachable
  propagation branch cannot emit cleanup using another registration prefix's metadata. A dynamic answer is cached in
  that exact context. Statement conditions use separate proofs with the language's conservative flow rules. For example,
  `touch() && false` can exclude a later logical operand while the call still executes
- call typing records unevaluated intrinsic `sizeof` and fixed-array `len` operands in the exact cleanup context. Header
  storage and liveness checks for `len` wait for the operand type. Fixed arrays discard the deferred reads. Runtime
  lengths pass them to any enclosing query or check them once. Trial checks for a multidimensional array literal use
  private diagnostics, reads and expression tables. Only the selected shape supplies initializer metadata and value uses
  to the parent. Liveness replay skips the same unevaluated operands. Flow captures propagation after typing and before
  a store, declaration or branch changes liveness. Startup and slice analysis use the same call metadata and stored
  bindings. Slice analysis uses the recorded Boolean gates to skip unreachable propagation and checks loop conditions
  against the state after initialization and reachable updates
- enum and struct cleanup recursively releases owned fields for active values
- arrays whose element type transitively contains ARC-managed data participate in retain and cleanup; cleanup walks
  elements in reverse index order
- raw-pointer indexing inside an unsafe context uses the pointer helpers described above. Full checks recognize exact
  and interior addresses. `--check-basic` retains exact-base validation and skips interior lookups. `--unchecked`
  reduces the indexed pointer helper to address arithmetic. In every mode, the backend captures the base and index once
  and stores the checked conversion of a wide or unsigned offset in a `dea_int` temporary before evaluating the RHS
- dereference lvalues group the complete C pointer operand as `(*(operand))`, so a conditional pointer selects the
  storage that receives the write
- fixed-size array writes preserve the address of the selected wrapper, including fields reached through a call or
  computed index. Flattened nested rows use the enclosing array's storage directly
- array and slice reads and writes share index lowering. Capture nonliteral indexes in the resolved operand type,
  including variables that a later call could change. Check the captured value before narrowing to `dea_int` and use it
  for the access. On failure, use `_rt_panic_oob` for int-sized domains and `_rt_panic_fmt` for `uint`, `long` and
  `ulong` so the diagnostic preserves every digit
- finish an intermediate projection before lowering the next selector, including a constant index that can fail bounds.
  Capture the typed address of a raw row, dereferenced array or projected array field. Preserve its dimensions without
  requiring a slice typedef. Preserve the selected object's C const qualification through the shared storage root.
  Capturing the address preserves aliasing, while a value load constructs the ordinary array wrapper. The
  backing-preservation proof can omit redundant lifetime checks without delaying selection
- capture a slice descriptor before evaluating an index or range arguments. Use the same length and data pointer through
  the access, even when a later call replaces the descriptor through an alias
- explicit and implicit views use the same typed storage path as slice lifetime analysis. Select a projected location
  once and preserve its data pointer before evaluating range operands. A nested fixed-array row already supplies raw C
  array storage. It needs no additional wrapper
- slice descriptors are non-owning and do not retain or clean up elements. Fixed-array rvalues materialized as slice
  backing storage are registered for normal scope cleanup when their element type transitively contains ARC-managed data
- in per-module output, `I4fini` cleans only ARC-managed top-level `let` values owned by that module; it never cleans
  imported storage or calls another module's finalizer
- ordinary variadic arguments are initialized into a synthetic owning fixed-array wrapper and cleaned up with the
  surrounding scope; spread forwarding emits only the contextually converted slice descriptor
- `len(slice)` reads `.len`, `len(array)` is the compile-time length, and `len(string)` calls `rt_strlen`. For
  `slice(...)`, evaluate `start` and `count` in order at their original widths. Check `start` against the base length,
  then `count` against the remaining length before forming the descriptor. A zero-length result uses `len = 0` and
  `data = NULL`

See [ownership.md](ownership.md) for the language-facing ownership rules that this lowering must preserve.

## Entry Point Behavior

### Process wrapper ownership

The common link path emits the separate [standalone executable wrapper](#standalone-executable-wrapper), which owns
process-level C `main`, runtime argument initialization, module initialization in dependency order, and finalization in
reverse order. The per-module backend supplies the lifecycle functions and entry bridge described below.

### Per-module lifecycle and entry bridge

Every module translation unit defines an external `void I4init(void)` and `void I4fini(void)`. `I4init` performs only
that module's deferred top-level initialization in established within-module order. `I4fini` performs only that module's
ARC-managed top-level cleanup. Either body has no work when the module has no corresponding initialization or cleanup,
and neither function calls another module's lifecycle entry point.

Expression checking records `LetDecl.is_deferred` once. The declaration emitter uses it to select a direct C initializer
or zeroed storage, and the lifecycle emitter uses it to select exactly the assignments for `I4init`. Deferred array
wrappers use aggregate zero initialization. The deferred assignment evaluates its source once and preserves the existing
ARC replacement and finalization rules. A local callable that shadows a module function uses the resolved local value
for indirect dispatch.

Each deferred initializer has an ordinary backend scope for temporary owners. Create the scope before evaluating its
operands, secure and store the result, then release remaining temporary owners in reverse order before the next
initializer. The module binding is owned independently and is never registered for temporary cleanup. Nested Boolean
conditions retain their existing branch scopes. Direct C initializers and empty lifecycle functions keep their existing
form.

When a folded number initializes an optional binding, emit a present tag and initialize the payload at its declared
precision. This also applies when the payload type already matches the expression type, as in
`let optional: double? = -seed` for a `double` constant.

Analysis rejects premature reads before C emission. Accepted functions use ordinary reads and calls in every runtime
mode, including when a helper runs both during initialization and after entry. No runtime progress flag, guard, wrapper
or extra parameter is needed.

Startup analysis visits every reachable inline cleanup registration prefix with its own resolved bindings and expression
types. It follows cleanup in LIFO order, stops at an overriding transfer, and skips initializers and bodies after a
terminal header statement. Repeated prefixes report each dependency once. Module callees, constructors and intrinsics
retain their module identity when a later cleanup would shadow them; `len` of a raw array remains unevaluated. Queued
indirect calls retain their prefix's callable signature, while direct function bodies use their own lexical metadata.

A module with a resolved, zero-parameter, non-extern source `main` definition also emits external `int I5entry(void)`,
even when source `main` is non-exported and therefore `static`. The bridge calls the source definition inside the same
translation unit, returns an `int` result directly, maps `bool` `true` to `0` and `false` to `1`, and calls every other
result form before returning `0`. It does not initialize runtime arguments or call `I4init` or `I4fini`.

## Debuggability

- generated C is emitted in labeled sections
- source mapping can include `#line` directives
- runtime tracing flags such as `--trace-arc` and `--trace-memory` are forwarded into generated C preprocessor toggles

## Current Constraints

1. Ordinary `--build` and `--run` compile one module C translation unit per source-backed graph node.
2. The canonical compiler implements the documented C backend contract.
3. The runtime and ABI surface assume a C99-compatible host toolchain.
4. Optimization is delegated to the host C compiler; backend priority is correctness and explicit lowering.
5. Standalone link treats every caller and runtime native input as opaque. Native-format, architecture, symbol, and
   embedded-control validation belongs to the selected host compiler/linker.

## Testing Coverage

Current backend validation is centered on the copied bootstrap test suite under `compiler/tests/`, especially:

- `backend_test.l0`
- `c_emitter_test.l0`
- `driver_test.l0`
- `build_driver_test.l0`
- `l1c_lib_test.l0`
- `module_lifecycle_test.l0`
- `interface_fingerprint_test.l0`
- `interface_replay_test.l0`
- `link_driver_test.l0`
- `wrapper_emitter_test.l0`
- `l1c_generated_c_identity_test.py`
- `l1c_link_set_test.py`
- `l1c_build_run_multi_cu_test.py`

Ownership and trace-oriented validation also uses:

- `run_trace_tests.py`
- `run_test_trace.py`
- `check_trace_log.py`

`make test-compiler` runs canonical implementation and compiler-facing integration tests. Parent and child trace runners
exercise ownership separately. No L1 fixed-point or intra-level stage-parity gate exists.
