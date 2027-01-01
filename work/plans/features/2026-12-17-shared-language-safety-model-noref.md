# Feature Plan

## Define the Dea safety model for L0 and L1

- Date: 2026-12-17
- Last edited: 2027-01-01
- Status: In progress
- Title: Specify existing safety guarantees, runtime checks and caller obligations for L0 and L1
- Kind: Feature
- Priority: High
- Scope: Shared
- Subsystem: Language semantics, runtime safety and public documentation
- Targets:
  - L0 Stage 1
  - L0 Stage 2
  - L1 canonical compiler
- Origin: Accepted shared decisions and the current language, ownership and runtime contracts of each level.
- Porting rule: State common guarantees once. Apply the same L0 contract to both stages and identify L1 extensions
  explicitly.
- Target status:
  - L0 Stage 1: In Progress
  - L0 Stage 2: In Progress
  - L1 canonical compiler: In Progress
- Modules:
  - `docs/specs/language/safety-model.md` and `docs/reference/safety.md` (planned)
  - `README.md`, `l0/README.md`, `l1/README.md`, `docs/README.md`
  - `l0/docs/reference/design-decisions.md`, `l0/docs/reference/ownership.md`
  - `l1/docs/reference/design-decisions.md`, `l1/docs/reference/ownership.md`
- Test modules:
  - `l0/compiler/stage1_py/tests/backend/test_runtime_pointer_validation.py`
  - `l0/compiler/stage2_l0/tests/l0c_build_run_test.py`, `l0/tests/fixtures/`
  - `l1/compiler/tests/runtime_pointer_validation_test.py`, `l1/compiler/tests/slice_lifetimes_test.l0`
  - `l1/compiler/tests/l1c_build_run_multi_cu_test.py`, `l1/compiler/tests/fixtures/`
- Related:
  - [docs/decisions/0002-arc-ownership-model.md][arc]
  - [docs/decisions/0010-checked-runtime-pointer-access-validation.md][checks]
  - [docs/decisions/0030-valid-default-initialization.md][defaults]
  - [docs/decisions/0031-expression-evaluation-order.md][order]
  - [docs/decisions/0032-string-vector-ownership.md][vectors]
  - [l1/docs/decisions/0010-unsafe-marker-and-raw-pointer-indexing.md][unsafe]
  - [l1/work/plans/features/closed/2026-12-27-checked-integer-conversions-and-intrinsics-noref.md][conversions]
  - [work/plans/tools/closed/2026-12-17-shared-end-to-end-compiler-validation-noref.md][validation]

## Summary

The public design goal is that operations have a defined result, are rejected at compile time or produce a named runtime
failure. The conditions behind that goal are spread across language references, runtime modes and library contracts.
Priority is High because readers need to know which obligations they retain, and compiler tests need an independent
statement of the expected behavior.

## ADR Impact

- Decision: Establish one normative safety model for the guarantees shared by L0 and L1 and define its relationship to
  level-specific contracts.
  - Scope: Shared
  - Disposition: New ADR
  - ADR: `docs/decisions/`
  - Rationale: A single authority for the scope of the public safety claim gives future language and runtime changes a
    common baseline. Existing decisions retain their detailed rules and rationale.

## Guarantee inventory

This inventory covers current L0 Stage 1, L0 Stage 2 and canonical L1 behavior. The table summarizes the evidence. The
sections below identify the source, compiler, assertion and limit for each rule. The L1 conversion section records the
level-specific contract and its regression coverage.

| Area                          | Existing suites                                 | Added native coverage                                      |
| ----------------------------- | ----------------------------------------------- | ---------------------------------------------------------- |
| Arithmetic                    | Negation and L1 shifts in all modes             | Direct division, remainder and narrowing failures          |
| L1 numeric conversions        | Source and interface rounding, intrinsic typing | Checked casts, predicates, nullable results and saturation |
| Initialization and optionals  | Invalid defaults, widening and nested absence   | Dynamic empty unwraps                                      |
| Evaluation and cleanup        | Counters, early exits and LIFO cleanup          | Failed calls traced in Stage 2 and L1                      |
| Ownership                     | ARC traces, container cleanup and liveness      | Child pointers and native Stage 2 vector cases             |
| Pointer access                | Tracked access failures and bounded quarantine  | Stage 2 native checks beyond double drop                   |
| L1 arrays and slices          | Escape diagnostics and valid aliasing           | Exact bounds failure and evaluation count                  |
| Unsafe and foreign operations | Unsafe signatures and registration lifetime     | Invalid unregister and foreign reallocation                |
| Failure behavior              | Diagnostic codes and selected named panics      | Named panics and abort status                              |

### Reading the evidence

Static rules apply before native compilation. Pointer mode does not change arithmetic, optional, ARC or structured
control-flow rules. Execution evidence refers to default checked programs unless other modes are named. Traces exercise
checked programs. A generated-C check inspects text. An object check invokes the host compiler. An exit-only check can
miss a failure for the wrong reason. The native fixture runner adds independent object and execution checks. Its
`runtime_checks` program and `failures.toml` live in each compiler test tree under `fixtures/native/`. Run
`make test-native-fixtures FIXTURE=runtime_checks` from the owning level to reproduce the runtime observations.

Resolve test names relative to the column's directory. Short names in the inventory refer to these suites.

| Test      | L0 Stage 1                                   | L0 Stage 2                                | L1                                   |
| --------- | -------------------------------------------- | ----------------------------------------- | ------------------------------------ |
| Directory | `l0/compiler/stage1_py/tests/`               | `l0/compiler/stage2_l0/tests/`            | `l1/compiler/tests/`                 |
| Types     | `type_checker/` and `integration/`           | `expr_types_test.l0`                      | `expr_types_test.l0`                 |
| Driver    | Individual Python tests below                | `l0c_build_run_test.py`                   | `l1c_build_run_multi_cu_test.py`     |
| ARC       | `backend/test_trace_arc.py`                  | `l0c_stage2_arc_trace_regression_test.py` | `l1c_arc_trace_regression_test.py`   |
| Pointers  | `backend/test_runtime_pointer_validation.py` | See individual tests below                | `runtime_pointer_validation_test.py` |
| CLI       | `cli/test_cli_mode_flags.py`                 | `cli_args_test.l0`                        | `cli_args_test.l0`                   |

Shared L0 programs live in `l0/tests/fixtures/`. L1 programs live under `l1/compiler/tests/fixtures/`. A library or
runtime harness gives evidence about that component only. A compiler trace measures the compiler process. A
generated-program trace measures the compiled program.

### Arithmetic and conversions

Sources are [l0/docs/reference/design-decisions.md][l0-design] sections 4 and 7,
[l1/docs/reference/design-decisions.md][l1-design] sections 9, 11, 12 and 15 and
[docs/decisions/0028-integer-shift-boundaries.md][shifts]. The runtime arithmetic helpers in
`l0/compiler/shared/runtime/l0_runtime.h` and `l1/compiler/shared/runtime/src/dea_rt_math.c` distinguish operator
failures from library precondition failures.

- **Negating a signed minimum fails.** Evaluate once. L0 promotes `byte` to `int`.

  - **L0 Stage 1** `backend/test_codegen_overflow_and_control_flow.py` exercises all modes.
  - **L0 Stage 2** `negation_runtime_test.py` exercises all modes.
  - **L1** `integer_boundary_runtime_test.py` exercises signed domains and unsigned controls in all modes.

- **Checked addition, subtraction and multiplication fail on unrepresentable results.**

  - **L0 Stage 1** `backend/test_codegen_overflow_and_control_flow.py` checks addition failure.
    `backend/test_codegen_advanced.py` checks emitted multiplication.
  - **L0 Stage 2** `backend_test.l0` checks emitted addition. `mul_runtime_test.l0` checks failing exits.
  - **L1** `mul_runtime_overflow_test.py` requires the multiplication failure message. All three targets also run
    `runtime_checks` with independent addition, subtraction and multiplication failures in each mode.

- **Integer `/` and `%` reject zero divisors and signed minimum with divisor -1.** All three targets check these four
  named runtime failures with nonconstant operands and adjacent valid controls.

  - **L0 Stage 1** `backend/test_codegen_basic.py` requires generated C and checks helper calls.
    `backend/test_math_runtime.py` checks library preconditions.
  - **L0 Stage 2** `math_test.l0` checks library calls.
  - **L1** `math_runtime_compile_test.l0` checks library calls.

- **Reject out-of-range constant integer casts.** Narrowing a dynamic integer must fail on overflow. All targets narrow
  -1 and 256 to `byte` and check both valid endpoints in all modes.

  - **L0 Stage 1** `integration/test_byte_type.py` checks `TYP-0700` and the emitted narrowing helper.
  - **L0 Stage 2** The Types suite checks two `TYP-0700` casts.
  - **L1** The Types suite checks constant ranges. `backend_test.l0` checks the emitted narrowing helper.

- **L1 wide literal bases and padding must preserve values in expressions and dispatch.** `l1c_compile_only_test.py`
  compiles `typing_large_int_ok`, compares retained C, links and runs `wide_literals`.

- **L1 uses the common integer width after promotion.** Reject counts outside `[0, width)` and signed left overflow.
  Preserve unsigned truncation and arithmetic signed right shift. `integer_boundary_runtime_test.py` checks values and
  failure categories in all modes, with optional UBSan.

- **L1 floating arithmetic is non-trapping on supported targets.** Preserve signed zero, infinities and NaNs. Reject
  incompatible host options. `integer_boundary_runtime_test.py` checks signed zero. `l1c_lib_test.l0` runs
  `real_classify_main`, rejects `-fno-signed-zeros` and builds `float_zero_div_main`. The native runner executes `float`
  and `double` division by zero and checks infinity and NaN in every mode.

### L1 numeric conversions

The L1 conversion contract was accepted on 2026-12-27. It applies in default, `--check-basic` and `--unchecked` modes.
Both L0 stages retain their existing rules.

- **Checked integer casts.** Converting `float` or `double` to any of the eight integer types requires an explicit
  conversion. An `as` cast truncates toward zero, then checks the destination range. Both signs of zero and
  `-0.75 as byte` yield zero. NaN, either infinity and a truncated value outside the range cause an arithmetic panic
  only when the cast is evaluated, including for real literals. Explicit integer/real cross-casts remain outside the
  `const` initializer subset.
- **Real precision.** Round at each declared precision to nearest, breaking ties toward the even significand. `float`
  widens exactly to `double`. Explicit `double` to `float` narrowing produces infinity with the source sign on overflow
  without panicking. A subsequent checked cast of that infinity to an integer panics.
- **Contextual integer literals.** In an existing typed `float` or `double` context, round an eligible integer literal
  directly from its exact value to the destination precision, even when the result is inexact. `let x: float = 16777217`
  yields `16777216`, while the same literal in a `double` context stays `16777217`. This exception does not extend to
  integer variables or mixed arithmetic.
- **Consistent source values.** Preserve the source width before conversion, including after unsigned negation. Local
  expressions, folded initializers, constants and imported interfaces must agree on each intermediate rounding step. For
  example, `2147483647.0f as double` yields `2147483648.0`, which fails a checked cast to `int`.

The accepted L1 prelude additions use the same success test for real and integer sources. `dea::fits(x, T)` returns true
exactly when conversion succeeds, even if it discards a fraction. `dea::try_cast(x, T)` returns a present result on
success and `null` on failure. A real `x as T?` remains invalid for integer `T`. `dea::saturate(x, T)` returns the
converted value on success, clamps overflow and infinities to the corresponding endpoint and maps NaN to zero. These
additions are outside the L1 stabilization requirements.

**L1 evidence.** The checks in
[l1/work/plans/features/closed/2026-12-27-checked-integer-conversions-and-intrinsics-noref.md][conversions] cover all 16
real casts and all 80 numeric source and integer destination pairs for each intrinsic. In all three modes,
`integer_boundary_runtime_test.py` compares runtime results with an independent Python integer oracle, including
adjacent representable values, signed zeros, infinities and NaNs. Child processes verify cast failures.
`runtime_checks.l1` checks panic order, skipped operands and full-width index failures. `typing_conversions_ok.l1`
checks narrow negation, nullable initialization and propagation, cleanup and stable assignment indexes.
`l1c_build_run_multi_cu_test.py` compares local, folded, source-imported and interface-only values, including contextual
rounding, narrowing overflow, integer arm diagnostics and qualified type lookup. `runtime_build_config_test.py` verifies
the separate runtime guard against incompatible floating-point flags.

### Initialization, optionals and evaluation

Sources are [docs/decisions/0030-valid-default-initialization.md][defaults],
[docs/specs/language/nullable-numeric-widening.md][widening],
[docs/decisions/0031-expression-evaluation-order.md][order], [l0/docs/reference/design-decisions.md][l0-design] section
4 and [l1/docs/reference/design-decisions.md][l1-design] sections 7.1, 9 and 10.1. Diagnostic meanings follow
[docs/specs/compiler/diagnostic-code-catalog.md][catalog].

- **Omitted storage needs a valid recursive default.** Initialize non-null pointers explicitly. An absent optional and
  inactive enum payloads need no live pointee.

  - **L0 Stage 1** `backend/test_codegen_constructors.py` blocks four invalid defaults before emission and runs valid
    cases.
  - **L0 Stage 2** The Driver suite checks four `TYP-0284` diagnostics, no C and `valid_defaults`.
  - **L1** The Driver suite checks ten `TYP-0284` and eight `TYP-0819` diagnostics, including callable fields and
    omitted array tails, and runs valid cases.

- **Injecting a value adds a present layer.** Lifted numeric widening preserves each existing absence and evaluates the
  source once.

  - **L0 Stage 1** `integration/test_implicit_conversions.py` runs `widening` and `contextual_null`.
  - **L0 Stage 2** The Driver suite runs both shared cases.
  - **L1** `nullable_numeric_widening_test.py` checks implicit and explicit widening, nested layers and rejected
    conversions. The Driver suite runs `contextual_null_main`.

- **An implicit assignment cannot discard optionality.** Reject a provably null pointer unwrap. An explicit `as` unwrap
  of a dynamically absent pointer or value must panic. The native runner checks the type-specific panic in all modes.

  - **L0 Stage 1** `type_checker/test_expr_typechecker_casts_and_nullability.py` checks `TYP-0310` and `TYP-0701`.
  - **L0 Stage 2** The Types suite checks both codes. ARC checks successful unwrap.
  - **L1** The Types suite checks both codes. ARC checks successful unwrap.

- **Preserve type identity in generated C.** Both L0 stages declare optional names before recursive pointer uses and
  require complete layouts for value storage. L1 keeps nested callback signatures and their array and slice types
  distinguishable across module boundaries.
  [work/plans/bug-fixes/closed/2026-12-31-shared-wrapper-declarations-and-callable-identities-noref.md][wrapper-identities]
  records the native and ARC regressions that passed on all four supported platforms.

- **Evaluate eager operands once in written order, preserving earlier values across mutations.** Skip lazy operands and
  stop at propagating `?`.

  - **L0 Stage 1** `backend/test_codegen_semantics.py` checks C order. ARC runs `evaluation_order/main` and verifies
    balance.
  - **L0 Stage 2** The Driver suite runs `evaluation_order/main` including failed calls and constructors.
  - **L1** The Driver suite runs the extended case including reordered names, an indirect callee, arrays and variadics.

- **Propagation requires a nullable operand and compatible return.** A cleanup block must not read an uninitialized
  header binding.

  - **L0 Stage 1** `integration/test_semantics_matrix.py` and `integration/test_with_statement.py` check rejection.
  - **L0 Stage 2** The Types suite checks `TYP-0250`, `TYP-0251` and `TYP-0156`.
  - **L1** The Types suite checks the same three codes and nullable controls.

The shared order probes expect `12` from two counter arguments, `-1` from subtraction, no increment from skipped
operands and one cleanup on failed acquisition. The L1 reversed named call expects `21`. The two Driver suites check
values and control flow. The ARC suites also verify balanced traces for these same programs.

### Cleanup and ownership

Sources are [docs/decisions/0002-arc-ownership-model.md][arc],
[docs/decisions/0012-shared-for-header-control-flow-liveness-and-cleanup-semantics.md][flow],
[l0/docs/decisions/0010-with-statement-cleanup.md][with], [docs/decisions/0032-string-vector-ownership.md][vectors] and
the rules in [l0/docs/reference/ownership.md][l0-owners] and [l1/docs/reference/ownership.md][l1-owners].

- **Reject reads after a tracked local is dropped, including across branches and loop backedges.** Callers must stop
  using aliases when their owner releases the allocation.

  - **L0 Stage 1** `type_checker/test_control_flow.py` checks `TYP-0150` and valid paths.
  - **L0 Stage 2** The Types suite checks branch and loop diagnostics. ARC runs revival paths.
  - **L1** The Types and ARC suites cover the same paths.

- **Run inline cleanups in reverse acquisition order.** On fallthrough, `return`, `break` and `continue`, clean up
  completed bindings. Header `?` skips later acquisitions. Abrupt cleanup can replace a pending exit.

  - **L0 Stage 1** `integration/test_with_statement.py` runs partial headers, break, continue and return overrides.
  - **L0 Stage 2** ARC checks header failure, LIFO order, overrides and loop exits.
  - **L1** ARC checks the corresponding header, override and loop cases.

- **ARC stabilizes incoming strings before replacement.** Callers protect borrowed arguments across mutation. Writable
  by-value parameters and pattern bindings own their ARC values. Returning a borrow must keep it alive.

  - **L0 Stage 1** ARC checks copies, parameter reassignment, borrowed returns and optional unwrapping.
  - **L0 Stage 2** ARC checks the same events and temporary cleanup.
  - **L1** ARC checks borrowed returns, parameter reassignment, array self-assignment, nested copies and indexed
    replacement.

- **Release each `new` allocation once.** `drop` releases owned ARC fields and only active optional payloads. Dropping a
  null pointer does nothing.

  - **L0 Stage 1** `backend/test_trace_memory.py` checks object releases. ARC checks heap fields and
    `nullable_ownership/drop`. The pointer suite runs `test_null_drop_is_noop`.
  - **L0 Stage 2** ARC checks struct and active enum fields. `test_nullable_ownership` distinguishes two releases from
    `noop-null`.
  - **L1** ARC checks fields and optional payloads, including `noop-null` in `test_optional_drop_without_owned_payload`.

- **Use `sv_*` for string slots.** Removing, clearing and destroying release live strings once. Never independently free
  borrowed backing storage.

  - **L0 Stage 1** ARC runs `string_vector/main`. `type_checker/test_expr_typechecker_calls.py` rejects generic cleanup.
  - **L0 Stage 2** ARC checks reuse and rejects `vec_free` and `vec_clear` with `TYP-0312`.
  - **L1** ARC checks reuse and both rejection cases.

- **Vector indexing respects logical length.** `vec_push_bytes` must preserve the appended bytes when growth moves an
  aliased source.

  - **L0 Stage 1 and Stage 2** `vector_logical_bounds_test.py` and `vector_aliasing_test.py` run each vector program
    through both compilers. The separate sanitizer control uses Stage 1.
  - **L1** `vector_logical_bounds_test.py` checks non-element access. `vector_aliasing_test.py` covers checked and
    unchecked growth.

Copying a raw pointer creates no additional owner. The traced native control reads an independently owned child after
dropping its parent and checks both releases. A separate map control forces a rehash, reads a moved string key and uses
the caller-owned value after map destruction. These checks cover selected ownership contracts. Raw moves and manual ARC
operations still require the obligations in the ownership references.

### Pointer access, release and foreign storage

Sources are [docs/decisions/0010-checked-runtime-pointer-access-validation.md][checks],
[l0/docs/reference/design-decisions.md][l0-design] section 3 and [l1/docs/reference/design-decisions.md][l1-design]
section 7. These checks assume single-threaded tracker access. Callers remain responsible for pointee type, lifetime,
extent and external synchronization. Tracking an address cannot prove type identity or detect all reuse.

- **Default checked.** Validate tracked base and interior access, range, alignment, release state and write permission.
  The target-specific probes below exercise selected violations. A released record can identify a stale alias while
  quarantined.

- **Basic checks** (`--check-basic`). Keep exact-base tracking, null and alignment checks and checked release. A lookup
  miss lacks the full interior range and ownership proof. The Stage 1 and L1 pointer suites check base use after free,
  double drop, read-only string bases and derived drop. Stage 2 `c_emitter_test.l0` checks the mode define. Native The
  native runner checks stale bases, both string storage classes and release families on all three targets.

- **Unchecked** (`--unchecked`). Disable pointer tracking. The caller must establish validity before access.
  Registration arguments still require a valid extent. The Stage 1 and L1 pointer suites check invalid foreign extent
  and valid byte-span operations. Stage 2 runs valid base, interior and foreign borrows in this mode.

- **Reject a misaligned, out-of-range or unregistered access before touching storage in full mode.**

  - **L0 Stage 1** The pointer suite checks misalignment, derived range and unregistered access.
  - **L0 Stage 2** `backend_test.l0` and `c_emitter_test.l0` inspect emitted checks. The native runner also checks
    alignment, extent and expired registrations.
  - **L1** The pointer suite checks negative and past-end indices, misalignment and unregistered reads.

- **For non-null releases, `drop` requires the base of a live, sufficiently large `new` allocation.** Only raw
  allocations permit `rt_free` or `rt_realloc`. Checked builds validate before field cleanup.

  - **L0 Stage 1** The pointer suite checks wrong-family releases in both directions, derived drop and undersized drop.
  - **L0 Stage 2** ARC checks double drop before repeated cleanup. `backend_test.l0` checks sized drop emission. The
    native runner rejects both wrong-family releases in checked and basic modes.
  - **L1** The pointer suite checks both families and undersized drop. ARC verifies double drop ordering.

- **Exposed static and heap string bytes are read-only.** Keep the string alive for every use.

  - **L0 Stage 1** The pointer suite checks reads, rejected writes and rejected drop.
  - **L0 Stage 2 and L1** The native runner rejects both writes in full and basic modes.

- **Assignments select and validate the target before the RHS.** A completed replacement rechecks storage after possible
  invalidation and releases the current occupant. Propagation skips the remaining evaluation and store. Both checked
  modes preserve the identity of known backing even across eviction and same-address re-registration.

  - **Both L0 stages and L1** `evaluation_order` checks redirection, propagation and ARC replacement. Native failures
    check early rejection, identity loss, marker order and the access location.
  - **L1** Indexed reads and writes also check known backing after an effectful index, before bounds or conversion. A
    fresh basic lookup can miss an interior address. An inline projection preserves an already recognized owner.

- **Full checks reject stale aliases while the allocation record is quarantined.** A fresh access cannot recover
  allocation history lost before selection.

  - **L0 Stage 1** The pointer suite checks callee-side drop, cached source location, raw release and derived access.
  - **L0 Stage 2** ARC checks stale double drop. The native runner also checks a stale base read before reuse.
  - **L1** The pointer suite checks stale slice backing and basic exact-base access.

- **Register foreign extent and permissions, then unregister before external release.** Registration never transfers
  ownership. Checked modes accept identical registrations and reject conflicts and invalid unregistration. A fresh basic
  lookup can miss a prior unregistration. An already selected tracked destination retains its identity requirement.

  - **L0 Stage 1** The pointer suite checks duplicate and conflicting registrations, read-only writes, post-unregister
    reads and forbidden free/drop.
  - **L0 Stage 2** The native runner checks identical and conflicting registrations, invalid unregistration, forbidden
    reallocation and full-mode access after unregistration on all three targets.
  - **L1** The pointer suite checks the same categories plus a basic-mode writable registration.

Both L0 stages share one header runtime. Stage 1 `backend/test_runtime_alloc_tracker.py` and
`backend/test_runtime_quarantine_asan.py` probe that runtime directly. L1 has `runtime_alloc_tracker_test.py` and
`runtime_quarantine_asan_test.py`. These test retention limits and, when ASan is available, poisoning versus eviction.
They cannot substitute for generated access tests. The basic-mode probes of stale interior pointers in both pointer
suites characterize a tracking limitation. Never promise that a stale read will succeed or rely on allocator reuse.

### Indexing, borrowed storage and unsafe calls

Sources are [l0/docs/reference/design-decisions.md][l0-design] section 3.4,
[l1/docs/reference/design-decisions.md][l1-design] sections 7 to 8.1 and
[l1/docs/decisions/0010-unsafe-marker-and-raw-pointer-indexing.md][unsafe]. Only the pointer-indexing comparison applies
to L0.

- **L0 rejects pointer indexing.** L1 requires an unsafe context, a sized non-null pointer and an integer offset that
  fits `int`. The caller must establish the valid range. Stage 1 `type_checker/test_expr_typechecker_ops.py` and Stage 2
  `l0c_stage2_pointer_indexing_reject_test.py` check `TYP-0212`. The L1 Types suite checks valid indexing and
  `TYP-0210`, `TYP-0211` and `TYP-0213` through `TYP-0215`. The L1 pointer suite checks negative and past-end access in
  full mode. The marker supplies no source-level bound.

- **Typed recovery is explicit.** Both levels allow implicit pointer erasure to `void*`. Recovering `T*` requires
  `as T*` even through aliases and nullable forms. The `pointer_invariance` fixtures exercise round trips, rejected
  contextual conversions and retained absence. The cast leaves type, alignment, extent and lifetime with the caller.

- **Unsafe function types remain distinct.** L1 requires an `unsafe func` body or lexical `unsafe` block for raw pointer
  recovery, raw-pointer indexing and calls through unsafe signatures. The Types suite checks `TYP-0780` through
  `TYP-0782` and context restoration. The Driver suite checks imported calls from source and interfaces. Typing cannot
  prove foreign code or callback preconditions.

- **Raw byte ranges require caller proofs.** L1 marks `std.string::bytes_to_s`, `sys.rt::rt_string_from_byte_array` and
  `sys.hash::rt_hash_data` unsafe. Direct and callback calls retain the marker through source imports and semantic
  interfaces. Bounded buffer wrappers establish their own extents. Raw linear map headers use an aligned stride in L0
  and L1; payloads remain byte storage without an arbitrary typed alignment guarantee.
  [work/plans/bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md][pointer-fixes] records the
  completed audit and native four-platform validation. The storage boundary is recorded in
  [docs/decisions/0037-raw-linear-map-storage-and-alignment.md][map-storage].

- **Require positive constant `int` array bounds.** Copy arrays by value, retaining nested ARC elements on copy and
  releasing overwritten elements. The Types suite checks `TYP-0815` through `TYP-0817`. ARC checks nested copies, slot
  replacement and loop exits. The ARC suite matches terminal frees against the reverse allocation order of three array
  elements.

- **Index an array or slice only within its length.** Validate start and count before pointer arithmetic. A zero-length
  slice at the end is valid. `l1c_lib_test.l0` runs `slice_main` and checks nonzero exits for `fixed_array_oob_main` and
  `slice_oob_main`. `backend_test.l0` checks emitted bounds guards. The native runner checks the exact bounds panic for
  negative and past-end indices and invalid ranges in all modes. A counter verifies the base and index execute once in
  written order.

- **Borrowed slices must not outlive their backing storage.** Copies share the backing. Wrappers cannot hide an escape.
  `slice_lifetimes_test.l0` checks 33 `TYP-0818` cases across aliases, stores, joins, loops and cleanup, plus rejected
  shapes. `l1c_compile_only_test.py` runs `slice_lifetime_ok`. `slice_trace_test.l0` runs traced backing arrays.
  Preserve acceptance controls alongside rejections. Backing lifetime analysis does not prove raw pointee lifetime.

### Library ownership beyond language values

L1 adds the following obligations to the common ownership rules. See [l1/docs/reference/ownership.md][l1-owners] section
6 and the file, temporary object and process contracts in [l1/docs/reference/design-decisions.md][l1-design]. Both L0
stages are outside this group.

- **Keep a byte buffer and callback context live through synchronous range access.** Invalid ranges fail before the
  callback. Reported progress cannot exceed the range. `bytes_test.py` and `byte_buffer_range_action_test.py` check
  logical bounds and callback counts in all modes. A callback retaining raw storage remains a caller violation.

- **An owning file result has one destruction obligation.** Repeated close preserves the original outcome. Extracted
  handles expire at destruction. `file_runtime_test.py` runs public, injected-failure and traced tests. Its checked
  `expired_alias` probe requires a stale-access diagnostic.

- **Borrow entropy output from its owning result.** Consume a temporary owner exactly once even when removal fails.
  `entropy_runtime_test.py` checks allocation and stale access. `temp_runtime_test.py` traces normal and
  injected-failure cleanup.

- **A process result owns its child and newly created parent endpoints.** Supplied files and pipes retain their owners.
  `process_runtime_test.py` exercises pipe closure, child waiting and result cleanup. Keep caller-owned handles distinct
  in the guide.

### Failure reporting and mode selection

[docs/specs/compiler/cli-contract.md][cli] and
[docs/decisions/0010-checked-runtime-pointer-access-validation.md][checks] separate compiler diagnostics, runtime
failures and build profiles.

- **Source rejection.** The Stage 2 directory's `diagnostic_inventory_parity_test.py` compares both L0 compilers'
  statuses and diagnostic multisets, with independent expectations for recovery cases. Agreement alone can miss a common
  regression. Stage 1 `backend/test_codegen_constructors.py` and both native Driver suites independently require
  rejected defaults to produce no C. Both Driver suites check status 1 under both `--check` and `--gen`.
- **Runtime failure.** The L0 header and `l1/compiler/shared/runtime/src/dea_rt_panic.c` print `Software Failure:` and
  abort. A failed build, signal alone or sanitizer report cannot establish the expected failure category. The Stage 1
  pointer suite checks the cached access line. The Stage 2 and L1 ARC double-drop cases assert the failure reason before
  repeated field cleanup. Structured cleanup applies to language exits. Do not promise unwinding on process abort.
- **Mode selection.** All three CLI suites check conflicting pointer modes and tracing options. The native compiler
  executables' own basic-check defaults are exercised by `l0/tests/test_compiler_runtime_build_flags.py` and L1
  `compiler_runtime_build_env_test.py`. Those settings do not select generated program modes. L1 requires runtime inputs
  matching the generated C. Treat option parsing and build-environment tests separately from runtime probes.

### Focused verification

On 2026-12-17, macOS x86_64 with `/usr/bin/clang` (Apple Clang 17.0.0), the following existing tests passed. Use the
shared virtual environment, select that compiler with `L0_CC`, `L1_CC` and `L1_RUNTIME_CC`, and run each selection from
its level directory. Native checks used the existing development compilers.

- L0 Stage 1 passed 52 pytest cases under `compiler/stage1_py/tests/backend/`. The selection comprised
  `test_codegen_overflow_and_control_flow.py`, `test_runtime_pointer_validation.py`,
  `test_trace_arc.py::test_evaluation_order_pending_owners` and the `test_invalid_defaults_stop_codegen` and
  `test_valid_defaults_run` cases in `test_codegen_constructors.py`.
- L0 Stage 2 passed `python compiler/stage2_l0/tests/negation_runtime_test.py` in default, basic and unchecked modes,
  both natively and with UBSan.
- L1 passed `python compiler/tests/nullable_numeric_widening_test.py` and
  `python compiler/tests/runtime_pointer_validation_test.py`.

The companion [work/plans/tools/closed/2026-12-17-shared-end-to-end-compiler-validation-noref.md][validation] records
the native compilation sweep, runtime probes and available platform evidence. That evidence predates acceptance of the
L1 conversion contract.

## Specification and guide

1. Write the versioned specification for the current development tree. Link to detailed level rules, and distinguish
   them from the common contract. Identify guarantees that depend on the standard library, a matching runtime or
   external code. Resolve contradictory descriptions against accepted decisions and regression evidence.
2. Compare generated programs in default checked, `--check-basic` and `--unchecked` modes. Separate pointer tracking
   from static checks, checked integer operations, ARC and structured cleanup. Distinguish the compiler executable's own
   build profile from the mode selected for its output.
3. Explain exact-base and interior-pointer checks, bounded quarantine, address reuse and the single-threaded tracker
   assumption. Describe the lifetime and extent obligations of foreign registration. Explain the L0 recovery audit and
   L1 unsafe contexts, including how a wrapper can establish caller preconditions locally.
4. Write a short guide using checked examples. Follow a copied string and an aliased pointer across `drop`, trace
   partial acquisition through `with` and `?`, and contrast a valid L1 slice with a rejected escape. Show how to select
   a checking mode and interpret a diagnostic. Label invalid uses without executing unprotected accesses.
5. Keep the design goal in the root and level READMEs. State its scope beside it, including mode-dependent pointer
   checks and caller obligations. Link the guide and specification from those introductions, the documentation index and
   the ownership and design references. Preserve the distinction between released and development behavior.

## Boundaries and verification

- Document the accepted L1 conversion rules as a level-specific extension. Keep compiler repairs, new APIs and their
  tests in the L1 plan. Otherwise preserve existing semantics, APIs, runtime defaults and diagnostic codes. Track any
  implementation defect separately. Exclude L2 and new shared mechanisms.
- Review every inventory row against both L0 stages and the L1 compiler where applicable. Identify the responsible test
  and expected observation, or record the precise gap and its disposition. Keep the normative text independent of test
  filenames.
- Compile and run valid guide examples with the applicable compilers. Check rejection examples for the documented
  reason. Verify links, version dates, Markdown formatting and consistent wording of the safety claim.
- At closure, add the shared ADR, index entry and links to the closed plan and current specification. Update the
  companion plan's links when either plan moves.

[arc]: ../../../docs/decisions/0002-arc-ownership-model.md
[catalog]: ../../../docs/specs/compiler/diagnostic-code-catalog.md
[checks]: ../../../docs/decisions/0010-checked-runtime-pointer-access-validation.md
[cli]: ../../../docs/specs/compiler/cli-contract.md
[conversions]: ../../../l1/work/plans/features/closed/2026-12-27-checked-integer-conversions-and-intrinsics-noref.md
[defaults]: ../../../docs/decisions/0030-valid-default-initialization.md
[flow]: ../../../docs/decisions/0012-shared-for-header-control-flow-liveness-and-cleanup-semantics.md
[l0-design]: ../../../l0/docs/reference/design-decisions.md
[l0-owners]: ../../../l0/docs/reference/ownership.md
[l1-design]: ../../../l1/docs/reference/design-decisions.md
[l1-owners]: ../../../l1/docs/reference/ownership.md
[map-storage]: ../../../docs/decisions/0037-raw-linear-map-storage-and-alignment.md
[order]: ../../../docs/decisions/0031-expression-evaluation-order.md
[pointer-fixes]: ../bug-fixes/closed/2026-12-31-shared-pointer-safety-review-fixes-noref.md
[shifts]: ../../../docs/decisions/0028-integer-shift-boundaries.md
[unsafe]: ../../../l1/docs/decisions/0010-unsafe-marker-and-raw-pointer-indexing.md
[validation]: ../tools/closed/2026-12-17-shared-end-to-end-compiler-validation-noref.md
[vectors]: ../../../docs/decisions/0032-string-vector-ownership.md
[widening]: ../../../docs/specs/language/nullable-numeric-widening.md
[with]: ../../../l0/docs/decisions/0010-with-statement-cleanup.md
[wrapper-identities]: ../bug-fixes/closed/2026-12-31-shared-wrapper-declarations-and-callable-identities-noref.md
