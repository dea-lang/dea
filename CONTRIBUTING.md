# Contributing to Dea

Thanks for contributing! This document provides shared contribution guidelines for the Dea programming language and its
levels, plus detailed development setup, coding conventions, and testing instructions for L0.

The monorepo contains the `l0/`, `l1/`, and `l2/` language subtrees. Unless a section says otherwise, run the commands
in this document from the `l0/` directory.

For canonical L1 and L2 development, use [l1/README.md](l1/README.md) and [l2/README.md](l2/README.md). Their compiler
workflows use `build`, `use-dev`, and `test-compiler`; the stage commands below belong to L0.

## Scope and status

- **L0** is stable; its current release is `2.2.0`.
- **L1** is under active development; `0.1.0` is its current development release and does not promise stable language,
  module-interface, or binary compatibility across future releases.
- **L2** has an independent canonical compiler implemented in L1. Sustained feature development and catch-up have not
  started; both await selection of a stable L1 baseline and explicit activation.

L1's finite stabilization target is recorded in [l1/docs/roadmap.md](l1/docs/roadmap.md). New capabilities require an
explicit scope amendment; correctness fixes within the selected contracts remain stabilization work.

Language, compiler CLI, and runtime changes must be documented and versioned within the affected level;
backward-incompatible changes are not introduced silently into an existing release line. L0 changes must preserve Stage
1/Stage 2 parity. L1 and L2 each have one canonical compiler and no intra-level stage-parity requirement.

The focus is on correctness, maintainability, and code quality over performance optimizations or feature completeness.

## Development setup

Prerequisites:

- A C99 compiler (e.g., GCC) for codegen tests and running compiled programs
- `make` (the primary developer workflow entrypoint)
- Python 3.14+
- [`uv`](https://github.com/astral-sh/uv) is recommended, but not required (the `make venv` target uses it automatically
  when available, and falls back to plain `pip`)

For day-to-day development, the `tcc` C compiler is sufficient and fast for codegen tests. Build it from the
[mob development branch](https://repo.or.cz/tinycc.git) (`./configure && make && make install`) if you want to use it,
as distribution packages tend to ship an outdated version.

### Setting up the development environment

For normal development, start with `make venv`: it validates the Python version, creates the shared monorepo virtual
environment at `./.venv`, and installs all dev + docs dependency groups declared in the root `pyproject.toml`. The
monorepo is a single `uv` workspace; level-local `make venv` targets delegate to the root, so any of `make venv`,
`cd l0 && make venv`, `cd l1 && make venv`, or `cd l2 && make venv` converges on the same `./.venv`. `uv` is preferred
when on `PATH`; when absent, `make venv` falls back to `python -m venv` plus `pip install` of the same dependency-group
specifiers.

On Windows, install native CPython and optionally native uv, then run Make from MSYS2 with the supported C toolchain.
The shared environment uses `.venv/Scripts/python.exe`. Set `HOST_PYTHON` to the native executable or pass an explicit
quoted `PYTHON` path to `make venv`; Make forwards that choice to uv. MSYS2 Python is confined to a separate temporary
full Stage 1 compatibility pass. See [MONOREPO.md](MONOREPO.md#windows-python-environments) for CI provisioning and
manual-lane policy.

### Pre-commit hooks

After running `make venv`, install the monorepo hooks once from the repository root:

```bash
uv run --group dev pre-commit install -c .pre-commit-config.yaml
```

The root pre-commit configuration defines four hooks, applied to the relevant staged files:

- **mdformat**: auto-formats maintained `.md` files (line wrap 120, numbered lists, GitHub Flavored Markdown). If it
  reformats a file, stage the changes and commit again.
- **copyright-headers**: checks that tracked `.c`, `.h`, `.l0`, `.l1`, `.l2`, `.py`, `.sh` files have a copyright notice
  in the first 80 lines.
- **adr-impact**: validates every active plan and initiative plus any added, renamed, or modified closed lifecycle
  document against the staged `## ADR Impact` contract. It also enforces same-change ADR and index evidence at closure.
- **c-function-docs**: validates maintained C function contracts, matching header briefs, comment spacing, and Javadoc
  autobrief when C sources or the checker change.

### Building the compiler(s)

Select the repo-local switchable `l0c` alias (either Stage 1 or Stage 2) so you can use `l0c` in your terminal to test
the intended compiler stage. Each `use-dev-stage*` target builds and installs the corresponding launcher automatically.
For example, to use the Stage 2 L0 compiler:

```bash
make venv
make use-dev-stage2       # use `make use-dev-stage1` to switch to the Stage 1 Python compiler
source build/dea/bin/l0-env.sh
```

If you need both launchers at once (without selecting one), run `make install-dev-stages`. You can override the build
location by setting `DEA_BUILD_DIR`. Dev launchers are built without optimization flags; `make install` and `make dist`
default to `L0_CFLAGS=-O2`.

Note that there is also an internal `./scripts/l0c` entrypoint, which is source-tree Stage 1 only and is used by the
bootstrap mechanics, internal tooling, and Stage 1-focused test scripts. Unless you are working on these specific areas,
prefer the `l0c` alias after `make use-dev-stage*` to ensure you are testing the intended compiler stage.

To override the automatic C compiler selection (e.g., to use `gcc` instead of `tcc` if you have both installed), set the
`L0_CC` environment variable at any time. For example:

```bash
L0_CC=gcc make test-stage2
```

### Running tests

From the `l0/` directory:

```bash
make test-stage1  # runs the Stage 1 test suite (Python compiler)
make test-stage2  # runs the Stage 2 test suite (L0 compiler)
```

For Stage 1 (`compiler/stage1_py`) changes, you can also run specific tests with `pytest`:

```bash
../.venv/bin/python -m pytest compiler/stage1_py/tests/lexer/test_lexer.py
../.venv/bin/python -m pytest -k "test_name" compiler/stage1_py/tests
```

For Stage 2 (`compiler/stage2_l0`) changes, run one of the following Make targets depending on your needs:

```bash
make test-stage2  # runs the standard Stage 2 test suite
make test-stage2 TESTS="driver_test l0c_build_run_test" # runs a specific subset of Stage 2 tests
make test-stage2-trace  # runs the Stage 2 L0-based tests with trace collection and leak triage
make triple-test  # runs only the triple-bootstrap test
make test  # runs normal L0 validation without the dedicated broad trace sweep
make test-extended  # runs normal validation plus the dedicated broad trace sweep
```

These Make targets are self-contained repo-local workflows: they ensure `../.venv`, prepare the Stage 2 artifact under
`DEA_BUILD_DIR` (defaults to `./build/dea`), and ignore any previously sourced installed-prefix `L0_*` env.

`make test-stage2-trace` is the required finalization gate when a Stage 2 change can affect runtime, ownership, emitted
lifetimes, trace infrastructure, or trace-eligible test inputs because it checks runtime trace health (including leak
triage) across the trace-eligible Stage 2 suite. Confidently trace-independent work can use `make test`; broader or
uncertain L0 validation uses `make test-extended`.

For L1 and L2, `make test` is the fast development gate and `make test-extended` runs the canonical compiler's normal
suite without CI-only cases. Use `make test-ci` for the exhaustive gate, which adds CI-only normal tests, applicable
environment/bootstrap integration, trace suites, and child fixtures. L2 requires an explicitly selected L1 bootstrap,
installed by default; `L2_BOOTSTRAP_MODE=development` permits explicit reuse of a generated L1 development toolchain.
For trace-, bootstrap-, preparation-, or environment-sensitive changes, run the relevant focused targets locally instead
of routinely running the entire CI suite. L2 isolation and L1 artifact acceptance are separate gates.

### Native fixture validation for L0 and L1

From `l0/` or `l1/`, use `make test-native-fixtures` to validate the entire inventory and compile the local sample. The
same sample runs in `make test`. The complete sweep runs in L0 `make test-extended` and L1 `make test-ci`. L1
`make test-extended` keeps the sample. The existing native CI jobs run the owning level's full gate.

```bash
make test-native-fixtures FULL=1
make test-native-fixtures FIXTURE=ok_main
make test-native-fixtures FIXTURE=runtime_checks
make test-native-fixtures FIXTURE=cleanup_matrix
make test-native-fixtures FIXTURE=cleanup_matrix/depth_inline_12
make test-native-fixtures FIXTURE=typing/slice_lifetime_ok.l1 FULL=1  # from l1/
```

Independent fixtures run in parallel. Each level defaults to one worker per CPU, up to 12 workers. Set `L0_TEST_JOBS` or
`L1_TEST_JOBS` to a positive integer to override the limit. For example, run
`L1_TEST_JOBS=1 make test-native-fixtures FULL=1` from `l1/` for a serial sweep. The two L0 stages run in turn. Each
target shares its worker limit across module checks and runtime modes. Consumers wait for their local providers, and
failures appear in inventory order. Each mode runs in a private directory.

Selectors on this standalone target accept a module name or a path relative to `fixtures/`. A focused run includes local
providers. Add `FULL=1` to run a selected executable in all three modes. To repeat just one L0 stage after building, run
`../.venv/bin/python compiler/stage2_l0/scripts/run_native_fixtures.py --target L0-stage2 --fixture ok_main` from `l0/`
(use `L0-stage1` for Python). Use `../.venv/Scripts/python.exe` on Windows. Set `L0_CC` or `L1_CC` to choose the C
compiler. For L1, keep `L1_RUNTIME_CC` compatible with the selected toolchain.

The unfiltered full sweep generates cleanup cases in temporary directories private to each compiler. It batches runnable
functions, checks the generated C for repeated return operands before compiling it, checks ownership traces and isolates
programs with expected errors. The sample and named inventory fixtures skip this sweep. Use `FIXTURE=cleanup_matrix` for
the whole group or append the reported case name after a slash. To repeat a failure on just one compiler, pass the
printed `--target` and `--fixture` arguments to that level's native fixture script.

The assignment cases check both present and absent candidates. L1 also checks startup dependencies in isolated modules
without running their initializers. Use `FIXTURE=cleanup_matrix/depth_case_12` to count calls, returns and range
warnings, or `FIXTURE=cleanup_matrix/replace_known` to exercise a proved return. Strict cases compile the generated C
with `-std=c99 -O0 -Werror=return-type -c`. The runner checks the selected host once with complete and incomplete
non-void functions. Clang and GCC must enforce the diagnostic. An unsupported host reports the limitation and still runs
the structural, execution and trace checks.

When adding or changing a typing or semantics fixture, update the matching inventory in
[l0/compiler/stage2_l0/tests/fixtures/native.toml](l0/compiler/stage2_l0/tests/fixtures/native.toml) or
[l1/compiler/tests/fixtures/native.toml](l1/compiler/tests/fixtures/native.toml). Each section names a project root. Use
a quoted dotted module name for a nested source. Record `"accept"` or a required error code. Expanded entries record
imports in source order, warning codes with multiplicity, provider roles (`support`), sample membership, optional
program exit codes and L1 separate compilation (`compile`). Review expectations against the source contract.

The runner checks each positive, generates C, then compiles a fresh C99 object even for a module without `main`.
Selected L1 cases also build provider interfaces first and compare retained C with generated C. A program's expected
exit status applies only after a successful build. The full sweep runs separate processes for the failure cases in each
level's `fixtures/native/failures.toml`. Each probe must report the expected `Software Failure` category and abort.
POSIX requires `SIGABRT`. On Windows, the C runtime can exit with status `3` or use fast fail (`0xC0000409`). Keep
invalid pointer probes confined to the modes that guarantee detection. The traced control runs separately from the abort
cases and sanitizer checks.

### Bootstrap and validation ownership

L0's `make triple-test` is a focused test for its triple-bootstrap process, validating the compiler's ability to build
itself and produce a stable artifact. L1 and L2 each have one canonical compiler and no triple-bootstrap target.

A level's suite validates that level without reading successor source or artifacts. L1 owns its explicit compatibility
checks against L0. Shared tooling tests run separately from the repository root:

```bash
.venv/bin/python -m pytest -q -n 0 scripts/tests
```

Use `.venv/Scripts/python.exe` on Windows. Root `make test` and `make test-extended` run these checks once before the
level gates; both require an explicit compatible `L2_BOOTSTRAP_L1C` when entering L2. Unified CI runs repository checks
separately and selects the changed level plus affected downstream consumers of compiler, runtime, and build inputs.
Successor-only changes do not select predecessor compiler suites. L2 remains disabled by default in Unified CI. See
[MONOREPO.md](MONOREPO.md#compiler-ci) for routing and manual controls.

### Smoke test

Verify the compiler works end-to-end:

```bash
l0c --version # ensure the expected version is printed
l0c -Rp examples --run hello    # build and run hello.l0
l0c -Rp examples --check hello  # parse and type-check only
```

### Debugging

Use verbose flags to see compilation stages:

```bash
l0c -v -Rp examples --check hello     # info-level
l0c -vvv -Rp examples --check hello   # debug-level
```

## Making changes

1. Fork and create a topic branch.
2. Keep commits small and focused.
3. Add or update tests for behavior changes.
4. Update docs when changing user-visible behavior (syntax, diagnostics, CLI flags).

## Project structure

- `compiler/stage1_py/`: Stage 1 compiler (Python). This is the bootstrap implementation.
- `compiler/stage2_l0/`: Stage 2 compiler (L0). This is the self-hosted implementation.
- `compiler/shared/runtime/`: Runtime library code written in C.
- `compiler/shared/l0/stdlib/`: Dea/L0 standard library code.
- `examples/`: Example L0 programs.
- `docs/`: Design documents, grammar specification, architecture notes, and other documentation.
- `scripts/`: Utility scripts for development, testing, and maintenance.
- `tests/`: End-to-end tests that may involve both compiler stages or external tools.

## Coding conventions

- Prefer explicit, simple implementations over cleverness.
- Preserve existing grammar/AST shapes unless the change is staged and justified.
- Error handling: return structured diagnostics (`Diagnostic` objects); avoid silent failures.
- See `docs/reference/design-decisions.md` for rationale behind key language and compiler choices.

### Documentation and styling standards

- **Python:** Use Google Style docstrings (include `Args`, `Returns`, `Raises` sections).
- **C (.h/.c) & Dea sources:**
  - **Doxygen:** Use Javadoc format (`/** ... */` with `@param`, `@return` tags) and autobrief. The first sentence is
    the brief description; omit explicit `@brief` and `\brief` commands. Use multiline blocks with `/**` on its own line
    and ` *` content lines.
  - **C functions:** Put the complete contract immediately before the definition, including private functions and
    functions defined in headers. Corresponding header prototypes use only an ordinary single-line `/* ... */` comment
    reproducing the definition's brief sentence exactly. Keep parameters, return values, ownership, failures, and other
    guarantees in the full definition comment. Header-only libraries remain header-only.
  - **Comment spacing:** Leave a blank source line before each ordinary or Doxygen block, except at the beginning of a
    file. Keep type, field, enum, macro, and file comments with their declarations. Vendored third-party and generated
    files are excluded from bulk rewrites and retain their existing documentation.
  - **Validation:** Run `python3 scripts/check_c_docs.py` from the root. Regenerate the affected level's references
    after changing contracts or source inventories; prototype and definition documentation must remain associated by
    signature and source identity, including distinct static functions and language bindings.
  - **License Headers:** Keep `SPDX-License-Identifier` and copyright headers in standard C block comments (`/* ... */`)
    at the top of the file, distinct from Doxygen blocks.
  - **Section Separators:**
    - **C/C++:** Banners must fit within a **79-character maximum line width**. For standard block comment separators,
      use exactly 73 equals signs (`=`):
      ```c
      /* =========================================================================
       * Section name
       * ========================================================================= */
      ```
    - **L0:** Use a shorter format to fit within a 40-character line width, with exactly 33 equals (`=`) or hyphen (
      `-`) signs. The title should stay within 33 characters (introduce a newline if longer).
      ```
      /* =================================
         Section Name
         ================================= */
      ```
      Notice the closing line has exactly 3 leading spaces and 33 signs before the `*/`.

### Commit messages

- Use sentence case with a period at the end (e.g., "Add `byte` type support.").
- For non-trivial changes, include a detailed body describing what changed.
- Use backticks for L0 code snippets and type names.
- AI tools and agents should not add Co-Authored-By lines to commits.

## Pull requests

A PR should include:

- What changed and why (1-3 paragraphs)
- Any relevant issue link(s)
- Tests: added/updated, and how to run them locally
- Notes on backward-compatibility (breaking vs non-breaking)

By submitting a contribution, you agree that it may be distributed under the project's dual license (MIT OR Apache-2.0),
consistent with the repository LICENSE files.

## AI-Assisted Contributions Policy

The use of AI or other automated tools to assist in writing code, documentation, or other project materials is
**encouraged** in order to experiment, iterate rapidly, and explore solutions more efficiently. Contributors remain
fully responsible for the correctness, rights to contribute and license, licensing compatibility, and security of their
contributions, regardless of the tools used.

**All contributions must comply with the project's licensing, contribution guidelines, and quality standards.**

## Code of Conduct

See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
