# Refactor Plan

## Migrate compiler I/O helpers to the public L1 standard library

- Date: 2026-12-17
- Status: Draft
- Title: Replace private L2 compiler I/O helpers where public L1 APIs preserve behavior
- Kind: Refactor
- Priority: Low
- Subsystem: Compiler driver, filesystem, native support and preparation
- Modules:
  - `l2/compiler/src/compiler_filesystem.l1`
  - `l2/compiler/src/source_paths.l1`
  - `l2/compiler/src/compile_driver/transaction.l1`
  - `l2/compiler/src/link_driver/transaction.l1`
  - `l2/compiler/src/link_driver/workspace.l1`
  - `l2/compiler/src/preparation/frontend.l1`
  - `l2/compiler/support/compiler_support.c`
  - `l2/compiler/support/preparation/build.h`
- Test modules:
  - `l2/compiler/tests/compiler_filesystem_test.l1`
  - `l2/compiler/tests/compiler_filesystem_support_test.py`
  - `l2/compiler/tests/source_paths_test.l1`
  - `l2/compiler/tests/compile_driver_test.l1`
  - `l2/compiler/tests/link_driver_test.l1`
  - `l2/compiler/tests/l2c_build_run_multi_cu_test.py`
  - `l2/compiler/tests/l2c_build_run_workspace_test.py`
  - `l2/compiler/tests/l2c_compile_only_test.py`
  - `l2/compiler/tests/l2c_link_set_test.py`
  - `l2/compiler/tests/l2c_managed_preparation_test.py`
- Related:
  - [l1/work/plans/features/closed/2026-10-29-stabilization-acceptance-programs-noref.md][acceptance]
  - [l1/docs/decisions/0061-stdlib-first-io-delivery-boundary.md][boundary]
  - [l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md][catch-up]
  - [l2/docs/decisions/0001-independent-canonical-compiler.md][ownership]

## Summary and activation

Reduce duplicated native I/O in the L2 compiler's `.l1` implementation. The L1 acceptance programs demonstrate public
APIs for tool workloads. Each compiler caller still needs its own equivalence tests. Priority is low because this work
does not block L1 stability. Begin only after the project maintainer declares L1 stable, selects the baseline and
explicitly activates L2, and after the team completes
[l2/work/plans/features/2026-10-27-stable-l1-catch-up-noref.md][catch-up]. Recheck the helper inventory and contracts
against that baseline before editing.

## Candidates and regression coverage

### Run mode

`ld_run_built_program` calls `cfs_run_process`, which packs arguments for `l2c_process_run`. Try `std.process.spawn`
with the executable separate from the remaining arguments, then `wait` and `free_spawn_result`. Preserve the inherited
environment, working directory and standard streams. Use no shell. Check executable selection, quoting, empty arguments,
spaces, trailing backslashes and Unicode on each host.

Keep launch failure (0) distinct from invalid arguments or wait failure (-1) and successful launch and wait (1). Only
success supplies the child's status. Preserve POSIX signal mapping to 128 plus the signal and Windows conversion of the
native exit code to the compiler's signed status. In `link_driver_test.l1` and `l2c_build_run_multi_cu_test.py`, verify
launch failure returns 1 with `L2C-2133` while a real exit of 126 or 127 passes through without that diagnostic. Move
the relevant `compiler_filesystem_support_test.py` native probes to adapter tests before retiring the symbol. Check
handle release on every path.

### Filesystem identity and publication

- `sp_managed_eligible` and `ld_validate_output_alias` use `cfs_same_file` over `l2c_fs_same_file`. Adapt
  `std.fs.same_file` without collapsing errors into unequal paths. Compare `cfs_path_kind` and `cfs_path_kind_follow`
  with `std.fs.symlink_metadata` and `metadata` respectively. Preserve absent, inaccessible and non-regular cases.
  Extend `source_paths_test.l1` and `l2c_link_set_test.py` for root precedence, distinct paths, hard links and symlink
  aliases. An alias must never allow an output to overwrite an input.
- `cd_testable_rename` calls `cfs_rename_absent` over `l2c_fs_rename_absent`. The indexer's `std.fs.replace` permits
  replacement and `std.fs.rename` uses native overwrite rules. Retain the helper unless a public operation preserves the
  absent-destination requirement. Exercise collisions, injected rename failures and rollback of existing artifacts in
  `compile_driver_test.l1` and `l2c_compile_only_test.py`.

### Temporary workspaces

For link and preparation callers of `cfs_workspace_create` and `cfs_workspace_cleanup`, compare `std.temp.create_dir`
and `std.dir.read_all` with private parent inspection, `cfs_mkdir` and registered-entry removal. Preserve parent
selection, trust diagnostics and restricted creation. Blind recursive removal would delete unexpected children. Keep
private operations where the public owner cannot retain a substituted or contaminated workspace safely. Use
`compiler_filesystem_test.l1` and `l2c_build_run_workspace_test.py` to check aliases, unexpected entries, retained
paths, `L2C-9514` and cleanup failure changing only a successful primary status to 1.

### Bounded copying

- `ld_retain_build_run_c` calls `ld_copy_retained_c_file`, currently a whole-file read and write. Try the copier's
  reusable `std.bytes.ByteBuffer`, `std.file.read_some` and `write_all` loop. Check both closes. Preserve exact
  generated bytes, rollback registration and `L2C-2132`. Extend `l2c_build_run_multi_cu_test.py` and
  `link_driver_test.l1` with multi-buffer output, short transfers and terminal failures that leave no partial retained
  tree after successful rollback.
- `pr_frontend_prepare` calls `l2c_prep_copy_interfaces`. Retain the native operation until the same loop can preserve
  the 16 MiB limit, validate the digest of the bytes actually published, and use the preparation context's output and
  error handling. Extend `l2c_managed_preparation_test.py` for byte identity, changed or missing inputs, rejection of
  oversized interfaces and `L2C-2158`. Never regenerate the selected interfaces.

## Implementation and verification

1. Inventory native definitions, bindings, callers, direct test probes and build inputs after catch-up. Establish
   passing regressions on the old path first. Record each candidate as migrated or retained with the missing guarantee.

2. Change one caller group at a time behind its existing boundary. Remove a helper only after its last caller migrates
   and the replacement passes the relevant tests. Update support inventories, build inputs and documentation together.

3. From `l2/`, set `L2_BOOTSTRAP_L1C` to the selected installed compiler. Run the focused tests below. Require balanced
   ownership and independent byte, exit-status and diagnostic checks.

   ```sh
   make test-compiler TESTS="compiler_filesystem_test compiler_filesystem_support_test source_paths_test"
   make test-compiler TESTS="compile_driver_test link_driver_test l2c_compile_only_test l2c_link_set_test"
   make test-compiler TESTS="l2c_build_run_multi_cu_test l2c_build_run_workspace_test l2c_managed_preparation_test"
   make test-compiler-trace TESTS="compiler_filesystem_test link_driver_test"
   ```

4. Run `make test-ci` on Linux x86_64, macOS Intel, macOS ARM and Windows UCRT64. Separately run `make test-isolation`
   with an installed Bookworm-compatible `L2_ISOLATION_BOOTSTRAP_PREFIX` and sibling trees inaccessible.

## Non-goals

Preserve the CLI and existing diagnostic codes. No new codes or reservations are proposed. Keep the L1 dependency
confined to compiler construction and implementation tests. Leave L2 target sources, runtime and interface ownership
unchanged. Do not introduce new L1 APIs, migrate the L0-implemented L1 compiler or start a general stream abstraction.

## ADR Impact

- Decision: Substitute equivalent public library operations behind existing compiler contracts.
  - Scope: N/A
  - Disposition: ADR not warranted
  - ADR: None
  - Rationale: Local implementation changes preserve compiler ownership, bootstrap dependencies and observable behavior.
    A helper with incompatible semantics stays in place.

## References

[acceptance]: ../../../../l1/work/plans/features/closed/2026-10-29-stabilization-acceptance-programs-noref.md
[boundary]: ../../../../l1/docs/decisions/0061-stdlib-first-io-delivery-boundary.md
[catch-up]: ../features/2026-10-27-stable-l1-catch-up-noref.md
[ownership]: ../../../docs/decisions/0001-independent-canonical-compiler.md
