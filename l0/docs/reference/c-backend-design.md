# L0 C Backend Design

Version: 2026-12-31

This is the canonical backend implementation document for the current C backend. Stage 1 remains the behavioral oracle;
Stage 2 is expected to emit the same C and reuse the same diagnostic/ICE codes for equivalent backend conditions.

Related docs:

- Architecture and pass flow: [l0/docs/reference/architecture.md](architecture.md)
- Language/runtime rationale and future evolution: [l0/docs/reference/design-decisions.md](design-decisions.md)
- Stage 1 contract/index: [l0/docs/specs/compiler/stage1-contract.md](../specs/compiler/stage1-contract.md)
- Stage 2 contract/index: [l0/docs/specs/compiler/stage2-contract.md](../specs/compiler/stage2-contract.md)

## Overview

Code generation separates semantic lowering from target-C syntax. Stage 1 `l0_backend.py` and `l0_c_emitter.py` assemble
explicit collaborators under `l0/compiler/stage1_py/`. Stage 2 `backend.l0` coordinates the `backend.*` and
`c_emitter.*` modules under `l0/compiler/stage2_l0/src/`; there is no root `c_emitter.l0` facade. The existing
`l0_string_escape.py` / `string_escape.l0` modules remain the canonical literal encoding owners.

Input is a fully-typed `AnalysisResult`. Output is one C99 translation unit.

## Responsibilities Split

### Backend orchestration and lowering

- Validates generation preconditions (`CompilationUnit` exists, no semantic errors).
- Orders type emission using a dependency graph + topological sort.
- Lowers statements/expressions to emitter calls.
- Manages scope/lifetime state and ARC cleanup scheduling.
- Handles retain-on-copy for ownership-sensitive assignments/initialization sites.
- Emits function bodies and decides where cleanup runs on normal/early exits.

### C emission

- Emits C includes, declarations, definitions, and formatting.
- Implements name mangling and identifier hygiene for C keywords.
- Converts semantic types to C types.
- Emits C for operators, constructors, casts, loops, switch/case, labels/gotos.
- Emits runtime helper calls (checked arithmetic, unwrap helpers, retain/release, allocation, and sized drop
  begin/finish).
- Lowers string literals (const and non-const) through one canonical decode/encode path, emitted via
  `L0_STRING_CONST(...)`; C escaping neutralizes every historical trigraph spelling without changing runtime bytes.

### Internal ownership and dependencies

Stage 1 `Backend.generate()` delegates the complete translation-unit operation to `ModuleGeneration`; Stage 2
`backend_generate` owns that operation and its `be_create` / `be_free` lifetime directly. Both use these boundaries:

| Responsibility                                                                  | Stage 1 module            | Stage 2 module         |
| ------------------------------------------------------------------------------- | ------------------------- | ---------------------- |
| Current module/function, semantic queries, scopes, labels, and session lifetime | `l0_backend_state`        | `backend.state`        |
| Pointer checks and expected-type conversion                                     | `l0_backend_convert`      | `backend.convert`      |
| ARC temporary materialization, retention, value cleanup, and drop               | `l0_backend_lifetime`     | `backend.lifetime`     |
| Type dependency ordering and definition emission                                | `l0_backend_ordering`     | `backend.ordering`     |
| Static initializer and constructor emission                                     | `l0_backend_initializers` | `backend.initializers` |
| Function/module declarations and function lifecycle                             | `l0_backend_module`       | `backend.output`       |
| Recursive expressions, statements, control flow, and scheduled cleanup          | `l0_backend_lowering`     | `backend.lowering`     |

State sits below conversion and lifetime operations; recursive lowering calls those owners. Module generation calls
ordering, initializers, and lowering. Stage 2 initializer emission retains its existing fallback into expression
lowering. No lower-level owner calls module generation. Cleanup that executes source statements stays inside the
lowering recursion; cleanup of an already-emitted value belongs to the lifetime owner.

C syntax follows the same principle. Stage 1 `CEmitterState` owns analysis, output, current module, and the active
source directive; `CNames` owns temporary numbering, and `CTypes` owns optional-wrapper registries. `CValues`,
`CStatements`, `CCleanup`, and `CDeclarations` receive the lower-level collaborators they use. `CCodeBuilder` owns
indentation and text assembly. There is no forwarding method for each syntax operation on `CEmitter`.

Stage 2 `c_emitter.state` owns the canonical `CEmitter` model and lifecycle, including counters, wrapper registries, and
source context. `c_emitter.builder` owns the builder model and lifecycle. The `names`, `types`, `wrappers`, `values`,
`statements`, `lifetime`, and `declarations` modules operate on that state through an acyclic dependency graph. Backend
and test consumers import the actual canonical owners, including state types, rather than relying on transitive imports.
Type spelling remains below wrapper emission, and source-directive restoration remains below checked-pointer syntax.

## Generated Unit Layout

The generated C file is organized in this order in both stages:

1. File header and includes (`stdint.h`, `stdbool.h`, `stddef.h`, `dea_siphash.h`, `l0_runtime.h`), with optional trace
   defines (`L0_TRACE_ARC`, `L0_TRACE_MEMORY`) emitted before `l0_runtime.h` when enabled via CLI. `l0_runtime.h`
   includes the public declarations from `dea_rt.h` and supplies their single header-only implementation owner.
2. Forward declarations for nominal types and typedefs for all optional wrappers that need a later layout
3. Anonymous optional wrapper definitions for builtin-only payloads
4. Struct/enum definitions in dependency order, completing each stored field or payload's optional wrapper chain before
   opening its enclosing definition
5. Completion of any remaining optional wrapper layouts
6. Top-level `let` declarations (`static` globals)
7. Function declarations (including extern declarations)
8. Non-extern function definitions
9. C `main(int argc, char **argv)` wrapper when entry module defines `main`

Nested optional fields require the complete wrapper chain before their enclosing struct or enum definition. Both stages
emit those layouts after their nominal value dependencies are available. Nested optionals of pointers retain the inner
pointer niche and define only their added value wrappers. Repeated storage uses reuse each typedef.

Current backend target is a **single C translation unit**.

Top-level `let` storage is emitted as file-scope `static` C. Both stages check the initializer during source checking.
Accepted forms include literals, typed `null`, bare zero-field variants, and struct or variant constructors with static
arguments. Parentheses preserve staticness. `sizeof` uses only its operand's type, and `ord` of a static variant lowers
to its C enum-tag constant. An evaluated function call, `new`, a variable read, or another expression outside this
subset produces `TYP-0054` at the offending expression.

## Type Lowering

### Builtins

- `int` -> `l0_int`
- `byte` -> `l0_byte`
- `bool` -> `l0_bool`
- `string` -> `l0_string`
- `void` -> `void`

(Public ABI typedefs live in `compiler/shared/runtime/dea_rt.h`; runtime definitions live in
`compiler/shared/runtime/l0_runtime.h`.)

### Structs and enums

- Structs lower to `struct l0_{module}_{Name}`.
- Enums lower to tagged unions:
  - `enum l0_{module}_{Enum}_tag`
  - `struct l0_{module}_{Enum} { tag; union data { ... } }`
- Zero-field structs/variants emit dummy fields to stay C99-valid.

### Pointers and nullable

- `T*` lowers to pointer type in C.
- `T*?` uses niche representation: also a pointer type, `NULL` represents L0 `null`.
- A value optional stores `l0_bool has_value` followed by the payload. Builtin-only wrappers retain anonymous structs
  and uppercase runtime guards. Every other wrapper has a struct tag identical to its case-sensitive typedef name.

Both stages track declared names separately from completed layouts. Given `type Maybe = Node?;` and
`struct Node { next: Maybe*?; }` in module `main`, the pointer can refer to an incomplete wrapper. The wrapper itself
stores a complete node.

```c
typedef struct l0_opt_s_l0_main_Node l0_opt_s_l0_main_Node;
struct l0_main_Node { l0_opt_s_l0_main_Node* next; };
struct l0_opt_s_l0_main_Node { l0_bool has_value; struct l0_main_Node value; };
```

Completing the struct leaves the typedef in place. A standalone definition uses the same tag and supplies the typedef
itself. By-value recursion through an optional still fails with `SIG-0040`.

A null literal takes its C representation from its destination type, including through grouping parentheses. For a
single-value allocation such as `new S((null))`, the allocated slot supplies that type.

## Name Mangling and Symbol Rules

Both L0 stages use one encoding for struct and enum tags, L0 function names and top-level `let` names. Join the defining
module's components and the local identifier with `_` after the prefix `l0_`. Prefix each component containing an
underscore with its decimal byte length, without leading zeros. Copy all other components verbatim. L0 identifiers are
ASCII and cannot start with a digit, so each length specifies exactly how many bytes to consume. The spelling preserves
case and is independent of import order.

| L0 declaration                  | Generated C identifier              |
| ------------------------------- | ----------------------------------- |
| `aaa.bbb::V`                    | `l0_aaa_bbb_V`                      |
| `aaa_bbb::V`                    | `l0_7aaa_bbb_V`                     |
| `net.http_client::HTTP_Reply`   | `l0_net_11http_client_10HTTP_Reply` |
| `std.linear_map::LinearMapBase` | `l0_std_10linear_map_LinearMapBase` |
| `net::http_parse`               | `l0_net_10http_parse`               |
| `net.http::parse`               | `l0_net_http_parse`                 |
| `net_http::parse`               | `l0_8net_http_parse`                |
| `net::switch`                   | `l0_net_switch`                     |
| `net::l0_kw_switch`             | `l0_net_12l0_kw_switch`             |

Functions and globals share C's ordinary identifier namespace. Prototypes, definitions, calls, global access, cleanup
and entry forwarding all use the defining declaration's spelling. The prefix already protects a qualified name from C
keywords, so a top-level `let` needs no extra keyword escape. Conflicting local identifiers still receive `__v`.

Enum discriminants and optional wrapper names use the encoded type name. Definition guards preserve its case, so `V?`
and `v?` can coexist. Builtin optionals share the runtime header's guards. The C entry point `main`, `extern func`
symbols and public runtime names retain their spellings, including `l0_sys_rt_RtTimeParts` and `l0_sys_rt_RtFileInfo`.

Regenerate C and rebuild affected objects when upgrading from the earlier convention that flattened module paths for
functions and globals. Update handwritten C references to generated names with underscore-bearing components. Top-level
lets are translation-unit local. Code that inspects generated C should also account for the removal of the `l0_kw_`
escape on globals.

Struct fields, named enum payloads and variant union members use their source spellings unless they conflict with the
emitter's C keyword list, a fixed runtime-header macro name (such as `EOF` or `errno`), or a reserved prefix (`__`, `_`
followed by an uppercase letter, `L0_`, or `DEA_`). In those cases the emitter prepends `dea_field_`. It also prepends
that prefix to a source name already beginning with `dea_field_`. Thus `sizeof` and `dea_field_sizeof` yield distinct C
members, and `ord` stays `ord`. The mapping is independent of the host C preprocessor. It preserves member order and
types.

### Public C interoperability header

Additional C translation units passed with `--c-source` include `dea_rt.h`, never `l0_runtime.h`. The public header
contains types, storage-free value macros, and `rt_*` declarations but no runtime function or object definitions, so any
number of foreign C units can include it. The generated L0 unit remains the one owner of the header-only runtime.

The shared scalar `dea_*` types, `dea_string`, four shared optional types, their `DEA_*` value macros, and identically
typed common `rt_*` functions form a source-compatible cross-level subset with L1. Existing `l0_*` names remain L0
aliases. `rt_time_unix`, `rt_time_monotonic`, and `rt_file_info` are not portable between levels because their record
tags are level-mangled. L1-only wider optionals and numeric printers are absent from L0. This promise covers C source
and the representation of common types, not interchange of L0/L1 object files or runtime implementations.
Compiler-private `_rt_*` names, tracker internals, configuration macros, and packaging models are also outside the
subset.

## Statement and Expression Lowering

### Expressions

Implemented lowering includes:

- Literals, var refs, unary/binary ops, calls, field access, casts, constructors. L0 parses indexing syntax but rejects
  indexed reads and writes during type checking.
- String literals are decoded from token escapes to bytes, then emitted as `L0_STRING_CONST("...", len)` values (cast to
  `l0_string` where required by expression context), with decoded bytes C-escaped and trigraph-safe.
- `new` heap allocation (`_rt_alloc_obj`) + initialization
- A dereference lvalue groups its entire C pointer operand as `(*(operand))`, including when that operand is a
  conditional expression. Lowering selects the pointer access mode before emitting the lvalue.
- `try` (`expr?`) lowering to checked unwrap with early return on empty
- Checked int arithmetic uses runtime helpers (`_rt_iadd`, `_rt_isub`, `_rt_imul`, `_rt_idiv`, `_rt_imod`)
- Unary minus uses `_rt_isub(0, operand)` with one operand evaluation, including promotion from `byte` to `int`.
  Negating the minimum `int` fails before overflow in every pointer-checking mode.
- Checked narrowing casts use runtime helpers (`_rt_narrow_*`)

### Assignment selection and validation

The backend selects **where to write** before it evaluates **what to write**. The right-hand side (RHS) can change the
value in that slot. The same rules apply in a `for` update.

1. Evaluate the left-hand side once, from left to right. Follow intermediate pointers and fields in the original
   storage. Finish the required write checks without reading the final slot's contents.
2. Evaluate and convert the RHS. For ARC data, retain borrowed references or transfer an owned result.
3. In checked builds, revalidate any tracked storage the RHS could have invalidated before accessing the slot again.
4. Release the **current** ARC occupant once, install the incoming value and clean up remaining temporary owners.

If `?` propagates on either side, completed effects survive. Control goes through the usual exit cleanups and skips the
remaining assignment steps, including any final revalidation, release and store. A failed destination check therefore
takes precedence over a propagating RHS. See [l0/docs/reference/grammar.md](grammar.md#52-assignments) and
[l0/docs/reference/ownership.md](ownership.md#arc-assignment-replacement-semantics).

#### Bindings and fields

The pseudo-C examples shorten generated names and omit source locations. A named binding already identifies its slot.
For a field or dereference, a saved address suffices if the backend can prove that the RHS preserves the storage. Both
stages recognize simple reads, literals and a conservative subset of scalar operations. For other expressions, including
calls and `?`, the backend saves a local `_rt_pending_access`.

```c
// x = y;  The binding already identifies the destination.
x = y;

// obj.inner.field = value;  Select the field in the original object.
l0_int *slot = &obj.inner.field;

// Store through the saved address.
*slot = value;

// obj.name = other;  Select the string field.
l0_string *name = &obj.name;

// Retain the borrowed RHS first, even if it aliases the destination.
l0_string incoming = other;
rt_string_retain(incoming);

// Release the current string and install the retained value.
rt_string_release(*name);
*name = incoming;
```

A call on the left-hand side can select the object that receives the write.

```dea
get_box().field = compute();
```

Here `get_box()` returns a `Box*`. The backend checks the pointer for writing and selects the field before calling
`compute()`. Changing which box a later call would return cannot redirect this store.

```c
static _rt_ptr_site site = {0};
_rt_pending_access pending = {0};

// Evaluate the LHS once and check the box for writing.
Box *box = get_box();
Box *base = _rt_capture_ptr_site(
    &pending, &site, box, sizeof(Box), _RT_ALIGNOF(Box), _RT_ACCESS_WRITE
);

// Record the destination without reading the field.
_rt_select_slot(&pending, &base->field, sizeof(l0_int));

// Evaluate the RHS.
l0_int incoming = compute();

// Recover and revalidate the destination.
l0_int *slot = _rt_resume_slot(
    &pending, sizeof(l0_int), _RT_ALIGNOF(l0_int)
);

// Commit the store.
*slot = incoming;
```

For tracked storage, `pending` holds the tracker record and generation observed at selection. A recursive call can
refresh the static site cache without changing that local copy. `_rt_select_slot` saves the field's byte offset.
`_rt_resume_slot` checks liveness and generation before deriving an address, then checks extent, alignment and write
permission. These checks do not keep the box alive. Reusing its address cannot satisfy an old generation. The tracker
stops before generation wrap.

Full checks recognize both allocation bases and interior pointers. `--check-basic` can miss a fresh interior pointer,
but a field selected through a recognized base keeps that base's identity. An untracked lookup does not erase earlier
evidence. The runtime can detect a new registration on resumption.

#### Replacement through an alias

The RHS can replace the selected string through the same pointer.

```dea
*p = replace_and_return(p);
```

Here `p` points to a string and the call returns an owned string. Suppose the call replaces A with B and returns C. The
call releases A. The outer assignment releases B and installs C.

```c
static _rt_ptr_site site = {0};
_rt_pending_access pending = {0};

// Evaluate the LHS once and check the pointer for writing.
l0_string *dst = _rt_capture_ptr_site(
    &pending, &site, p, sizeof(l0_string), _RT_ALIGNOF(l0_string), _RT_ACCESS_WRITE
);

// Record the destination without saving its current string.
_rt_select_slot(&pending, dst, sizeof(l0_string));

// Evaluate the RHS. The call replaces A with B and returns C.
l0_string incoming = replace_and_return(p);

// Recover and revalidate the destination before reading it.
l0_string *slot = _rt_resume_slot(
    &pending, sizeof(l0_string), _RT_ALIGNOF(l0_string)
);

// Release B and install C.
rt_string_release(*slot);
*slot = incoming;
```

Now consider a call that can propagate absence.

```dea
*p = maybe_replace(p)?;
```

If `maybe_replace(p)` writes B and returns absence, the outer assignment stops after the call. The slot still holds B
when exit cleanup begins.

#### What `--unchecked` removes

`--gen --unchecked` defines `L0_RT_UNCHECKED` before including the runtime. The generated assignment still contains the
same temporaries, site declarations and helper calls. The runtime compiles out pointer validation even at `-O0`. Pointer
checks and captures return the supplied pointer, and `_rt_save_access` and `_rt_confirm_access` do nothing.
`_rt_select_slot` stores the raw address in `pending.offset` as a `uintptr_t`. `_rt_resume_slot` converts it back to a
pointer without consulting the tracker.

After inlining, a C optimizer can eliminate the helper calls, unused site cache, pending record and redundant copies.
The field example can reduce to this equivalent sequence for a valid destination.

```c
// Evaluate the LHS once and keep the selected box.
Box *box = get_box();

// Evaluate the RHS.
l0_int incoming = compute();

// Store into the original box without revalidation.
box->field = incoming;
```

Unoptimized builds can retain calls and stack temporaries. The selected box must still be available across `compute()`.
Evaluation order, checked conversions, `?` propagation and ARC ownership rules apply in every mode. In the alias example
the release still acts on the string present after the call.

### Statements

Implemented lowering includes:

- `let`, assignment, expression statements
- Stage 1 omits the text of a standalone string literal statement from generated C. The statement has no side effects.
- `if/else`, `while`, `for`
- `match` over enum tags (switch-based)
- `case` (scalar switch or string equality chain)
- `with` (inline or block cleanup forms)
- `break`, `continue`, `return`
- `drop` (provenance/extent validation, owned-field cleanup, then runtime deallocation)

## Ownership and Cleanup Model

The backend schedules cleanup, while emitter produces concrete cleanup code.

Key points:

- ARC types (notably `string`) use runtime `rt_string_retain`/`rt_string_release`.
- Comparisons register owned ARC operands as cleanup temporaries before consuming them. This includes optional presence
  tests and string equality/ordering in both value and condition contexts. Condition-leaf scopes release their
  temporaries on both outgoing edges; ordinary boolean expressions use surrounding-scope cleanup.
- Borrowed extraction classification follows identity casts, unwraps, and `?` through to their source; an ARC optional
  wrap establishes a new owner. Field projections register fresh ARC-bearing aggregate bases, and `for` updates clean
  their temporaries inside the update's emitted C block.
- Copying from place expressions at ownership-creating sites performs retain-on-copy.
- `return expr;` transfers ownership to the caller. A borrowed result needs a retain before scope cleanup runs.
- The caller registers a retained snapshot for a borrowed ARC argument whose owner can be replaced. Fresh temporaries
  already have cleanup. Stable local values can reuse their owner.
- The checker records writes on the resolved binding. A writable by-value parameter acquires independent ownership at
  entry. ARC pattern bindings acquire ownership at arm entry.
- Shadowing bindings and nested owned `match` and `case` operands have distinct C names so an early exit cleans each
  slot once.
- A direct return can move an owned local when cleanup cannot overwrite it. Otherwise the backend saves an owned result
  before running cleanup. An overriding exit releases the abandoned result and skips scopes already unwound.
- Scope exit cleanup runs in reverse declaration order.
- Early exits (`return`, `break`, `continue`, `try` early return) run pending `with` cleanup first, then owned var
  cleanup.
- Loop cleanup is path-sensitive: `continue` cleans only the current iteration body scope before jumping to the update
  step, while `break` and `return` clean all nested scopes up to the relevant exit boundary. This ensures that ARC
  locals declared after a `continue` are not released if the `continue` path is taken before their initialization.
- Each loop body scope carries its `break` and `continue` labels. A jump from `with` cleanup walks outward from the
  cleanup site through the first such scope, then uses that scope's label. Loops already unwound by a return cannot
  intercept the jump, and owners outside the target loop remain live.
- `if`, `match`, and `case` alternatives analyze from the same incoming liveness state and meet only reachable
  fallthrough states; impossible or dead wildcard arms do not make dropped bindings appear live.
- A `for` initialization or update clause executes in the surrounding loop context. Header `break` / `continue`
  therefore targets an enclosing loop, while body loop control targets the `for` itself. Condition-false and body-break
  exits share one cleanup point for initialization-scope ARC values.
- Block cleanup reserves nullable header slots initialized to `null`. Lookup exposes a reserved slot to cleanup on early
  failure. Ordinary header lookup sees it only after its own initializer, preserving outer reads and writes. The guard
  for non-nullable bindings covers inferred and annotated types even in a short-circuited branch. Intrinsic `sizeof`
  needs no slot and emits no operand code or propagation branch.
- Lowering restores fallthrough after emitting the failure branch of a tagged or pointer `?`. A transfer in that branch
  leaves the success path's body and ARC cleanup intact. An unconditional transfer ends its own block sequence, so
  unreachable statements cannot emit references to skipped declarations.
- Both cleanup forms report whether control can fall through. Only a surviving path emits the remaining releases, outer
  cleanups and original jump or return. A replacement unwinds from the cleanup's own scope and disposes of any abandoned
  ARC result once. A chain of unconditional replacements emits each operand once and one final return.
- The checker and liveness replay treat bare `sizeof` as a type query even for dropped locals. Its operand never
  contributes a propagation exit. A loop's update takes its input from body fallthrough and surviving continues.
- Inline cleanup emits the registered statements in reverse order through the first explicit transfer. The checker
  rejects value accesses to skipped header slots, including nullable slots. A cleanup-local declaration can still shadow
  a skipped header name.
- Inline cleanup uses expression types, intrinsic targets and name resolution for its registered prefix. Header
  propagation uses the metadata from before registration; terminal header statements omit later initializers and the
  body.
- Flow-proven Boolean gates omit skipped logical operands while retaining evaluation of the left operand, so an
  unreachable propagation branch cannot emit cleanup using another registration prefix's metadata.
- Each analysis caches Boolean gates by expression and resolution context. A dynamic result is a completed proof. A
  partial registration computes its own gates even when the complete header has already been checked. Propagation
  analysis can request a proof before ordinary inference. Later visits reuse it and check liveness against the current
  incoming state.
- Enum/struct-by-value cleanup recursively cleans owned fields of active values.

## Entry Point Behavior

If entry module defines `main`, backend emits C wrapper:

- Signature: `int main(int argc, char **argv)`
- Initializes runtime argv state via `_rt_init_args(argc, argv)`
- Calls mangled L0 main
- Returns L0 `int` or `bool` result as C `int`, other result types are discarded and return `0` after call

## Debuggability

- Generated code is sectioned and comment-labeled.
- `#line` directives are emitted when enabled in compile context (default on, can be disabled with
  `--no-line-directives`) for accurate source mapping in debuggers and error messages.
- Runtime tracing can be enabled from codegen with `--trace-arc` and `--trace-memory`; generated C emits preprocessor
  toggles consumed by `l0_runtime.h`.
- Escape decoding used by `case` literal semantic checks is shared with codegen to avoid divergence.

Tracing details and runtime log contract are specified in [l0/docs/specs/runtime/trace.md](../specs/runtime/trace.md).

## Current Constraints and Known Gaps

1. Backend emits one `.c` file (no header/source split, no separate object emission strategy).
2. L0 supports direct calls to named functions, including externs. Both stages use function signatures to check calls
   and reject function names in value position during analysis (`TYP-0151`). A function type reaching C value type
   emission indicates an internal compiler error (`ICE-1291`).
3. Runtime/ABI surface is C-only and assumes C99-compatible toolchains. Its public foreign-C entry point is `dea_rt.h`;
   `l0_runtime.h` is the generated unit's implementation header.
4. Advanced optimizations are delegated to the underlying C compiler (focus is correctness and explicit lowering).

## Testing Coverage

Primary Stage 1 backend/codegen tests live under `compiler/stage1_py/tests/backend/`, including:

- `test_codegen_basic.py`
- `test_codegen_advanced.py`
- `test_codegen_semantics.py`
- `test_codegen_overflow_and_control_flow.py`
- `test_codegen_lvalue_caching.py`
- `test_codegen_constructors.py`
- `test_codegen_type_ordering.py`
- `test_driver_cross_module_runtime.py`

Golden expected C outputs are in `compiler/stage1_py/tests/backend/codegen/*.expected`.

Primary Stage 2 backend/codegen parity checks live under `compiler/stage2_l0/tests/`, including:

- `backend_test.l0`
- `c_emitter_test.l0`
- `l0c_lib_test.l0`
- `l0c_codegen_test.py`

Committed Stage 2 backend goldens are in `compiler/stage2_l0/tests/fixtures/backend_golden/` and are refreshed from
Stage 1 via `scripts/refresh_stage2_backend_goldens.py`.

An additional on-demand whole-compiler parity script lives at
`compiler/stage2_l0/scripts/l0c_stage1_stage2_codegen_compare.py`, which diffs exact `--gen` output for
`compiler/stage2_l0/src/l0c` between Stage 1 and a fresh Stage 2 bootstrap compiler when explicit investigation is
needed.
