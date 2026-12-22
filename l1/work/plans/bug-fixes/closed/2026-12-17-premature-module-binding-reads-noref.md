# Bug Fix Plan

## Prevent premature reads of module bindings

- Date: 2026-12-22
- Status: Completed
- Title: Prevent premature L1 module binding reads with zero steady-state overhead
- Kind: Bug Fix
- Severity: Critical
- Subsystem: Module binding analysis, transitive reads during startup and separate compilation
- Modules:
  - `l1/compiler/src/expr_types/startup.l0`, `l1/compiler/src/expr_types.l0`, `l1/compiler/src/expr_types/stmt.l0`
  - `l1/compiler/src/ast.l0`, `l1/compiler/src/parser/decl.l0`, `l1/compiler/src/expr_types/expr.l0`
  - `l1/compiler/src/expr_types/lookup.l0`, `l1/compiler/src/backend/lower.l0`, `l1/compiler/src/backend/output.l0`
  - `l1/compiler/src/c_emitter/types.l0`
- Test modules:
  - `l1/compiler/tests/l1c_toplet_test.py`, `l1/compiler/tests/l1c_build_run_multi_cu_test.py`
  - `l1/compiler/tests/backend_test.l0`, `l1/compiler/tests/c_emitter_test.l0`
  - `l1/compiler/tests/fixtures/diagnostics/codes.json`
- Repro: Run `test_startup_reads` in `l1/compiler/tests/l1c_toplet_test.py` with the repo-local compiler.

## Summary

A deferred top-level binding has zeroed C storage until its initializer stores the value. In both original examples,
`seen` called `observe` before `later` was initialized. Returning `later` as an optional silently turned a non-null
object pointer or function pointer into absence. Both programs returned 42 and both reordered controls returned 0. L1
now reports `TYP-0055` with `seen -> observe -> later` before C emission. The code is registered in
[docs/specs/compiler/diagnostic-code-catalog.md][catalog].

## ADR Impact

- Decision: Establish availability at the initializer store and enforce it statically.
  - Scope: L1
  - Disposition: New ADR
  - ADR: `l1/docs/decisions/0069-module-binding-availability.md`
  - Rationale: The shared initialization order needs an L1 read rule that adds no work to ordinary functions.
- Decision: Bound possible reentry through completed dependencies and foreign calls.
  - Scope: L1
  - Disposition: New ADR
  - ADR: `l1/docs/decisions/0070-startup-reentry.md`
  - Rationale: The callback and native code contracts apply with provider source or an interface-only dependency.

## Static analysis and compatibility

The expression checker classifies direct storage once using scalar constant evaluation, typed bigint syntax, bare
variants and recursive aggregate checks. Both backend phases consume the same declaration flag. Direct bindings and
dependencies start available. Each deferred initializer sees the current and later deferred bindings as pending. Only
finishing its own initialization makes a binding available. Plain stores, address taking, dead branches and unevaluated
operands do not read a pending value.

A per-initializer worklist computes reachable reads instead of storing a transitive set per function. It visits each
reachable local body at most once, including recursive groups. It retains function values across initializers and
expands indirect, imported and foreign calls to all such candidates, including values discovered by those candidates.
The fixed point terminates because each body and each address can enter its set only once. The diagnostic identifies the
offending read or unresolved call. Rechecking the same helper with a smaller pending set allows later safe calls.

A dependency cannot import the starting module. Under the foreign contract in
[l1/docs/reference/separate-compilation.md][separate], a callback is the only way back into that module. The compiler
considers even retained callbacks and values stored through aliases. It makes no exception by external name or arity.
The existing real getters and lifecycle observer use no such callback. No new interface summary, fingerprint input or
startup-only generated function is required. Native code that bypasses the contract cannot be checked by the L1
compiler.

The approximation can reject a safe program. For example, a provider that only saves a callback is also treated as
potentially invoking it. A pointer or aggregate from opaque code can prevent proof for a later unrelated indirect call.
The tests retain a mixed-target case and an unknown target with an unrelated matching function signature. A helper
shared between startup and normal calls has no additional runtime work.

Two lowering details matter for this proof. A shadowing local callback must invoke the resolved local, since calling the
hidden module function could read pending storage. A deferred fixed array needs aggregate zero storage before its
initializer assigns the completed value. Neither change alters the lifecycle ABI or initialization order.

## Verification

From `l1/` on Intel macOS with Apple Clang 17.0.0:

```sh
export L0_CC=/usr/bin/clang L1_CC=/usr/bin/clang L1_RUNTIME_CC=/usr/bin/clang
make test-compiler TESTS="analysis_test expr_types_test slice_lifetimes_test backend_test c_emitter_test module_lifecycle_test diagnostic_code_parity_test diagnostic_message_parity_test l1c_toplet_test l1c_generated_c_identity_test l1c_build_run_multi_cu_test l1c_compile_only_test"
make test-compiler-trace TESTS="backend_test expr_types_test c_emitter_test"
make check-examples
```

- The two original failures were rejected under `--check`, `--gen` and `--compile` without output. Both reordered
  controls returned 0. Regression coverage includes self-reads, forward references, mutual recursion, assignments,
  argument evaluation, array and field bases, indirect calls, foreign callbacks and shadowing.
- The provider test checks immediate and retained callbacks through source and interface-only imports. The reordered
  program returned 23 through both run paths and separate compilation followed by standalone linking. `toplet_init_main`
  also returned 23. The lifecycle observer verified ordered single execution. Traced startup preserved ARC balance and
  the compiler traces reported zero leaked objects or strings.
- The original reordered controls and a program reading a deferred integer directly and through a shared getter in a
  loop produced byte-identical C before and after the fix in default, basic and unchecked modes. For the loop program,
  `clang -std=c99 -Ibuild/dea/include -S` produced identical assembly at both `-O0` and `-O2` in each mode. The
  unoptimized getter still consists of a direct global load and return with the ordinary function prologue.
- To measure analysis cost, start with `let v0: int = 0;` and generate successive bindings `vi = step(v_previous)` with
  explicit `int` types and a shared helper returning its argument plus one. Alternate the prior and current development
  compiler executables on `--check` with the same project root. After two warmups, 21 runs per compiler gave median wall
  times of 16.71 and 18.02 ms for 32 deferred bindings and 73.07 and 83.41 ms for 256. These end-to-end measurements
  include process startup. The extra work occurs during compilation.

[catalog]: ../../../../../docs/specs/compiler/diagnostic-code-catalog.md
[separate]: ../../../../docs/reference/separate-compilation.md#startup-reentry
