# L1 C Backend Design

Version: 2026-12-28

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

- emits and verifies `entry;`, ordered `import module`, `require`, and `link` operational records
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
  `__deaWi` and `int*[]` -> `__deaWPi`; each descriptor is
  `typedef struct __deaW... { dea_int len; T *data; } __deaW...;`, and descriptor copies are ordinary value copies with
  no retain, release, cleanup, or ownership transfer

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
a nominal value, the emitter can introduce the typedef first and complete its tagged struct later. For
`struct Node { next: Node[1]*; }`, the array name precedes `Node` and its storage follows the complete `Node`. Optional
wrappers that embed nominal values use the same tag in every translation unit, including those that need no forward
declaration. Pointer-shaped optionals keep their niche encoding.

The emitter tracks forward declarations, definitions being visited and completed definitions separately. A sorted pass
completes remaining types before value declarations, including wrappers used only in function bodies. Each typedef and
layout appears once. Analysis still rejects by-value cycles.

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

The backend materializes the destination before lowering the right-hand side. A simple binding already identifies its
slot. For a projection with a provably harmless interval, a checked address suffices. Otherwise the generated code keeps
a local `_rt_pending_access`. It copies the stable tracker record and generation from the successful check, then saves
the final byte offset with `_rt_select_slot`. A recursive call can update the static site cache without changing that
copy.

After a successful right-hand side, `_rt_resume_slot` checks liveness and generation before deriving an address. It
checks the extent, alignment and write permission before ARC cleanup or storage. The tracker stops before its generation
counter could wrap. An untracked lookup does not erase earlier evidence. The runtime can check for a new registration
when a previously untracked access resumes.

The indexed read and write paths capture a slice or raw base before an effectful index. A fixed array preserves the
enclosing address through embedded fields, nested rows and inline slice ranges. `_rt_confirm_access` runs after a
completed index and before conversion or bounds checks. Slice lookup misses are cached by address and the next
registration generation. In the single-threaded tracker every insertion advances that generation and deletion alone
cannot create a hit. The slice representation is unchanged.

Adjacent fixed dimensions use raw C array rows. A whole-row store selects the actual row type and size. An indexed row
used as a value copies into the array wrapper before the usual retain-on-copy logic. After revalidation, cleanup walks
the current row in reverse order and `memcpy` transfers the secured elements into that row. Direct indexing and mutable
slice creation continue to use original storage.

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
- `for` initialization and update execute in the surrounding loop context; body loop control alone targets the new
  `for`, and condition-false/body-break exits clean initialization-scope ARC values once
- abrupt `with` cleanup replaces the pending exit, while cleanup fallthrough resumes it; inline cleanup remains LIFO
- enum and struct cleanup recursively releases owned fields for active values
- arrays whose element type transitively contains ARC-managed data participate in retain and cleanup; cleanup walks
  elements in reverse index order
- raw-pointer indexing inside `unsafe func` lowers through runtime pointer validation in checked and `--check-basic`
  builds, with basic mode retaining exact-base validation while eliding interior treap lookups, and to direct C indexing
  in `--unchecked` builds; side-effectful lvalue bases or indexes are captured once so writes preserve single evaluation
  of both operands. In every mode, store the checked conversion of a wide or unsigned offset in a `dea_int` temporary
  before evaluating the assignment value, which may have side effects or propagate absence
- dereference lvalues group the complete C pointer operand as `(*(operand))`, so a conditional pointer selects the
  storage that receives the write
- fixed-size array writes preserve the address of the selected wrapper, including fields reached through a call or
  computed index. Flattened nested rows use the enclosing array's storage directly
- array and slice reads and writes share index lowering. Capture nonliteral indexes in the resolved operand type,
  including variables that a later call could change. Check the captured value before narrowing to `dea_int` and use it
  for the access. On failure, use `_rt_panic_oob` for int-sized domains and `_rt_panic_fmt` for `uint`, `long` and
  `ulong` so the diagnostic preserves every digit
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

When a folded number initializes an optional binding, emit a present tag and initialize the payload at its declared
precision. This also applies when the payload type already matches the expression type, as in
`let optional: double? = -seed` for a `double` constant.

Analysis rejects premature reads before C emission. Accepted functions use ordinary reads and calls in every runtime
mode, including when a helper runs both during initialization and after entry. No runtime progress flag, guard, wrapper
or extra parameter is needed.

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
