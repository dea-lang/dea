# The L1 Standard Library

Version: 2026-12-31

The standard library provides ergonomic L1 modules (`std.*`) and low-level runtime bindings (`sys.*`).

For canonical ownership behavior around `new`/`drop`, ARC strings, and container-specific retain/release patterns, see
[l1/docs/reference/ownership.md](ownership.md).

## Architecture Overview

```
+---------------------------------------------------------+
|                      L1 User Code                       |
+---------------------------------------------------------+
                             |
                             v
+---------------------------------------------------------+
|                      std.* Modules                      |
| array, assert, bytes, dir, entropy, file, format, fs,   |
| hashmap, hashset, integer, io, linear_map, optional,    |
| os, path, pipe, process, rand, real, string, system,    |
| temp, text, time, types, unit, vector                   |
+---------------------------------------------------------+
                             |
                             v
+---------------------------------------------------------+
|                      sys.* Modules                      |
| fs, hash, memory, os, process, real, rt, time           |
+---------------------------------------------------------+
                             |
                             v
+------------------------------------------------------------------+
|          C Runtime (`dea_rt.h` + `libdea_rt*.a`)                 |
+------------------------------------------------------------------+
```

## Module Reference

### `std.assert`

**Imports:** `sys.rt`

| Function | Signature                               | Description                             |
| -------- | --------------------------------------- | --------------------------------------- |
| `assert` | `func(cond: bool, msg: string) -> void` | Aborts with `msg` when `cond` is false. |

### `std.array`

L1 also has a language-level fixed-size array primitive `T[N]` and a non-owning slice view `T[]` with the compiler-owned
`dea::len` and `dea::slice` intrinsics. The `std.array` module remains the low-level untyped runtime-backed storage
abstraction used by existing containers and raw-memory helpers; it is not the representation of `T[N]` or `T[]`.

**Imports:** `sys.rt`, `sys.memory`, `std.assert`, `std.string`

| Type/Function | Signature                                                             | Description                                        |
| ------------- | --------------------------------------------------------------------- | -------------------------------------------------- |
| `ArrayBase`   | `struct ArrayBase { capacity: int; element_size: int; data: void*; }` | Untyped fixed-size backing storage.                |
| `ByteArray`   | `struct ByteArray { storage: ArrayBase*; }`                           | Byte-specialized fixed-size array wrapper.         |
| `arr_create`  | `func(element_size: int, length: int) -> ArrayBase*`                  | Allocates and zero-initializes storage.            |
| `arr_check`   | `func(self: ArrayBase*, index: int) -> void`                          | Bounds-check helper (`0 <= index < capacity`).     |
| `arr_resize`  | `func(self: ArrayBase*, new_length: int) -> void`                     | Reallocates backing storage and zero-fills growth. |
| `arr_get`     | `func(self: ArrayBase*, index: int) -> void*`                         | Returns element pointer at index.                  |
| `arr_zap`     | `func(self: ArrayBase*, index: int) -> void`                          | Zeroes one element slot.                           |
| `arr_free`    | `func(self: ArrayBase*) -> void`                                      | Frees backing storage and drops container.         |
| `ba_create`   | `func(length: int) -> ByteArray*`                                     | Allocates a fixed-size byte array.                 |
| `ba_capacity` | `func(self: ByteArray*) -> int`                                       | Returns the number of byte slots.                  |
| `ba_get`      | `func(self: ByteArray*, index: int) -> byte`                          | Returns one byte with bounds checking.             |
| `ba_set`      | `func(self: ByteArray*, index: int, value: byte) -> void`             | Stores one byte with bounds checking.              |
| `ba_zap`      | `func(self: ByteArray*, index: int) -> void`                          | Zeroes one byte slot with bounds checking.         |
| `ba_free`     | `func(self: ByteArray*) -> void`                                      | Frees the wrapper and its backing storage.         |

### `std.bytes`

`ByteBuffer` is an opaque owned growable binary buffer. Lengths, capacities, indexes, and transfer counts are `int`. Use
`import std.bytes as bytes;` and qualified calls such as `bytes::size(buf)`. The size is the number of initialized
logical bytes, while capacity counts reserved byte slots. The name follows the existing container `size` convention.

| Type/Function   | Signature                                                                 | Contract                                                                                      |
| --------------- | ------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| `ByteBuffer`    | Opaque struct, used through `ByteBuffer*`                                 | No public layout or returned storage view; unsafe callbacks may borrow storage synchronously. |
| `create`        | `func() -> ByteBuffer*`                                                   | Empty buffer with zero logical capacity.                                                      |
| `with_capacity` | `func(initial_capacity: int) -> ByteBuffer*`                              | Empty buffer with exactly the requested nonnegative capacity.                                 |
| `free`          | `func(self: ByteBuffer*) -> void`                                         | Consume the buffer and its storage exactly once.                                              |
| `size`          | `func(self: ByteBuffer*) -> int`                                          | Number of initialized logical bytes.                                                          |
| `capacity`      | `func(self: ByteBuffer*) -> int`                                          | Reserved byte slots, at least the logical length.                                             |
| `reserve`       | `func(self: ByteBuffer*, total_capacity: int) -> void`                    | Ensure at least this total capacity; preserve length and contents.                            |
| `resize`        | `func(self: ByteBuffer*, new_length: int) -> void`                        | Zero every newly visible byte, including bytes discarded by earlier shrinking or clearing.    |
| `clear`         | `func(self: ByteBuffer*) -> void`                                         | Set length to zero and retain capacity; does not securely erase storage.                      |
| `get`           | `func(self: ByteBuffer*, index: int) -> byte`                             | Read a checked logical index.                                                                 |
| `set`           | `func(self: ByteBuffer*, index: int, value: byte) -> void`                | Write a checked logical index.                                                                |
| `append_byte`   | `func(self: ByteBuffer*, value: byte) -> void`                            | Append one byte with amortized capacity growth.                                               |
| `append_range`  | `func(self: ByteBuffer*, source: byte[], start: int, count: int) -> void` | Copy a checked source subrange synchronously; never retain the borrowed slice.                |
| `append_buffer` | `func(self: ByteBuffer*, source: ByteBuffer*) -> void`                    | Copy all source bytes; self-append is supported across growth.                                |
| `to_string`     | `func(self: ByteBuffer*) -> string`                                       | Return an independent ARC string copy of every logical byte.                                  |
| `from_string`   | `func(value: string) -> ByteBuffer*`                                      | Return a new owned buffer copying every string byte.                                          |

Negative sizes, invalid indexes/ranges, append length overflow, and allocation failure terminate execution. These
library checks also apply under `--unchecked`. A source range starts between zero and the source slice's length,
inclusive; its nonnegative count cannot exceed the remaining bytes from that start. Growth checks additions before
allocation, doubles capacity when possible, and saturates at the largest `int`. Shrinking and clearing retain capacity.
String conversions preserve embedded NUL and non-UTF-8 bytes without validation or implicit text conversion.

Each constructor returns one cleanup obligation. Pointer copies borrow the same resource; they do not create owners.
Call `bytes::free` exactly once, normally through `with`; all buffer aliases then expire. Returned string copies remain
valid independently. The buffer uses the existing checked allocation/runtime primitives privately, without exposing
`VectorBase`. `std.array::ByteArray` and its standard-stream helpers remain available.

`std.bytes` is independent of I/O. Its exported unsafe `with_raw_range(buffer, start, count, context, action)` validates
an initialized logical range and invokes the callback exactly once, including valid empty ranges. The callback has type
`ByteBufferRangeAction`, an `unsafe func(byte*, int, ByteBufferRangeActionContext) -> ByteBufferRangeActionResult`. The
transparent context carries borrowed `state: void*?` and `argument: long` by value; null state supports pure actions.
Neither context transport nor result transport allocates, and the helper preserves size and capacity.

The result variants are `RangeActionApplied(processed: int, value: long?)`,
`RangeActionStopped(processed: int, reason: ByteBufferRangeActionDiagnostic)`, and
`RangeActionFailed(processed: int, error: ByteBufferRangeActionDiagnostic)`. Every returned `processed` count must lie
between zero and the supplied count, enforced in all runtime modes. Applied may report partial or zero progress; stopped
and failed may also carry partial progress. Effects are not rolled back. Diagnostics contain `tag`, `code`, and `detail`
as `int`, plus `value: long`; the selected action defines their meanings. The caller pairs the action with its decoder;
there is no protocol-domain token or runtime schema-identity check.

This API requires an explicit unsafe contract. Buffer and context resources must remain live throughout the call. Access
only the supplied bytes; an empty range grants no access and its pointer identity is unspecified. No storage pointer or
derived view may escape through context, results, globals, retained objects, or asynchronous work. Do not free,
reallocate, structurally mutate, or reenter operations on the same buffer through any alias during the callback;
coordinate conflicting concurrent access externally. Pointer reinterpretation requires independent alignment, extent,
and representation proofs. Call `with_raw_range` inside an `unsafe` block or `unsafe func`. The helper does not pin
storage or enforce lifetime and no-escape obligations statically. Individual actions may allocate under their own
contracts.

```dea
import std.bytes as bytes;

with (let buf = bytes::create() => bytes::free(buf)) {
    let input: byte[3] = ['A', 0 as byte, 'B'];
    bytes::append_range(buf, input, 0, 3);
    bytes::append_buffer(buf, buf);
    let copied = bytes::to_string(buf); // Six bytes, including both NUL bytes.
}
```

See [l1/docs/decisions/0052-owned-dynamic-byte-buffers.md][byte-buffer-decision] for the ownership and copying decision.

### `std.entropy`

**Imports:** `sys.os`, `std.assert`, `std.bytes`, `std.os`

Secure operating-system bytes are distinct from deterministic `std.rand`. No host failure substitutes predictable bytes.

| Type/Function              | Signature or variants                                                   | Contract                                                                      |
| -------------------------- | ----------------------------------------------------------------------- | ----------------------------------------------------------------------------- |
| `EntropyResult`            | `EntropyFilled`, `EntropyFailed(count: int, error: OsError)`            | Complete fill or captured failure with the completed prefix length.           |
| `RandomBytesResult`        | `RandomBytes(buffer: ByteBuffer*)`, `RandomBytesFailed(error: OsError)` | One owned result buffer on success; no buffer on failure.                     |
| `fill`                     | `func(buffer: ByteBuffer*, start: int, count: int) -> EntropyResult`    | Fill an initialized logical range without changing its size or capacity.      |
| `random_bytes`             | `func(count: int) -> RandomBytesResult`                                 | Allocate a buffer and fill it; free partial storage before returning failure. |
| `free_random_bytes_result` | `func(result: RandomBytesResult) -> void`                               | Consume successful result ownership exactly once; failed results own nothing. |

`fill` validates logical bounds in every runtime mode, including empty requests. Reserved capacity grants no access. A
valid zero count succeeds without a host entropy call. A private unsafe callback borrows the range through
`std.bytes::with_raw_range`, passing null state and a zero argument by value. Native calls and result conversion belong
to `std.entropy`; `std.bytes` interprets no entropy payloads. Dispatch, context, and results add no Dea heap allocation
around a pre-sized buffer. `random_bytes` deliberately allocates its owned buffer; negative counts and allocation
failure terminate execution under the existing buffer policy.

The native operation stages at most 256 bytes per call and copies only successful chunks. Failure reports the exact
completed prefix, leaves the remaining requested bytes unchanged, and never modifies bytes outside the range, even when
a failing host call overwrites its staging area. Successful short transfers continue; interruption or unavailable
entropy returns immediately without an implicit retry. No storage pointer escapes and no buffer growth occurs during the
call.

Linux, FreeBSD, and NetBSD use `getrandom` with `GRND_NONBLOCK`; Apple and OpenBSD use `getentropy`. Windows resolves
`BCryptGenRandom` with the System32 loader policy and requests the system-preferred RNG. Unsupported hosts return
`Unsupported`; there is no device-path or pseudorandom fallback. BCrypt failures retain the `NtStatus` namespace with an
unsigned 32-bit code widened to positive `long`; loader failures retain `Win32`. Native loader resources are separate
from the Dea allocation guarantee.

A successful result and all its copies share one cleanup obligation. Register `free_random_bytes_result` with `with`
before extracting its buffer; extracted pointers borrow that owner and expire on cleanup. The API provides no entropy
quality estimate, immutable secret string, or secure erasure guarantee.

### `std.format`

`format(template: string, args: Value...) -> FormatResult` formats explicit `std.types::Value` arguments into an
ordinary ARC string. It performs no output. Pass the result to a concrete string-output or file API; existing `std.io`
print helpers remain supported.

| Type              | Definition                                                                |
| ----------------- | ------------------------------------------------------------------------- |
| `FormatResult`    | `FormatOk(value: string)` or `FormatErr(error: FormatError)`              |
| `FormatError`     | `struct { kind: FormatErrorKind; offset: int; argument_index: int; }`     |
| `FormatErrorKind` | `InvalidTemplate`, `MissingArgument`, `ExtraArgument`, `InvalidSpecifier` |

The grammar accepts only sequential fields and brace escapes. Every field consumes exactly one argument; `{{` and `}}`
emit literal braces without consuming an argument. Width, precision, positions, names, and implicit conversion into
`Value` are unsupported.

| Field           | Accepted `Value` payload                | Output                                                                                     |
| --------------- | --------------------------------------- | ------------------------------------------------------------------------------------------ |
| `{}`            | Every primitive or optional variant     | Integers in decimal, booleans as `true`/`false`, strings unchanged, reals in general form. |
| `{:d}`          | Every integer width, signed or unsigned | Decimal.                                                                                   |
| `{:x}` / `{:X}` | Every integer width, signed or unsigned | Lowercase / uppercase hexadecimal without a prefix.                                        |
| `{:b}`          | Every integer width, signed or unsigned | Binary without a prefix.                                                                   |
| `{:s}`          | String                                  | Original bytes, including embedded NUL.                                                    |
| `{:g}`          | Float or double                         | Locale-independent general form.                                                           |

Optional variants accept the same specifiers as their underlying type. A present optional formats its payload; an absent
compatible optional emits `null`. An incompatible specifier remains an error even when the optional is absent. Booleans
use `{}` only. Signed integers use a leading minus and the magnitude in every base, including signed minimum values;
radix formatting does not expose a two's-complement bit pattern.

Real formatting rounds the exact binary value to 9 significant decimal digits for `float` and 17 for `double`, with
nearest rounding and ties to even. It uses fixed notation when the rounded decimal exponent is at least -4 and less than
the precision; otherwise it uses scientific notation with lowercase `e`, an explicit exponent sign, and at least two
exponent digits. Trailing fractional zeros and an unnecessary decimal point are removed. Zero is `0`, negative zero is
`-0`, and special values are `nan`, `inf`, and `-inf`. This is round-trip precision, not a shortest-decimal contract,
and does not depend on the ambient locale or floating-point rounding mode.

Errors are returned without a partial output string. Processing is left to right. A malformed field, unsupported format
syntax, or unmatched brace yields `InvalidTemplate`; field syntax is checked before checking argument availability. A
valid field without a value yields `MissingArgument`; a valid specifier with the wrong value type is `InvalidSpecifier`.
After a valid template is consumed, leftover values yield `ExtraArgument`.

Both coordinates are zero-based. `offset` is the field's opening brace or the unmatched closing brace; for extra
arguments it is the template byte length. `argument_index` is the next argument to consume, or the first unused argument
for `ExtraArgument`. Offsets count bytes, including embedded NUL and multibyte text.

```dea
module format_doc_example;

import std.format;
import std.io;
import std.types;

func main() {
    match (format("{} {:X} {}", String("count"), Int(42), Bool(true))) {
        FormatOk(text) => { printl_s(text); } // count 2A true
        FormatErr(error) => { err_printl_s("format failed"); }
    }
}
```

Allocation failure follows the existing fatal stdlib allocation policy. Formatting errors are library results, not
compiler diagnostic codes. See [l1/docs/decisions/0054-typed-string-formatting.md][typed-formatting].

### `std.fs`

**Imports:** `sys.rt`, `sys.fs`, `std.os`, `std.unit`

| Type/Function | Signature                                                                                                         | Description                                             |
| ------------- | ----------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| `FileInfo`    | `struct FileInfo { exists: bool; is_file: bool; is_dir: bool; size: long?; mtime_sec: long?; mtime_nsec: int?; }` | Public file-metadata wrapper type.                      |
| `exists`      | `func(path: string) -> bool`                                                                                      | Returns whether any filesystem object exists at `path`. |
| `stat`        | `func(path: string) -> FileInfo`                                                                                  | Returns path metadata with nullable size/timestamps.    |
| `is_file`     | `func(path: string) -> bool`                                                                                      | Returns whether path exists and is a regular file.      |
| `is_dir`      | `func(path: string) -> bool`                                                                                      | Returns whether path exists and is a directory.         |
| `file_size`   | `func(path: string) -> long?`                                                                                     | Returns file size in bytes when available.              |
| `mtime_sec`   | `func(path: string) -> long?`                                                                                     | Returns modification time in Unix seconds if available. |
| `delete_file` | `func(path: string) -> Unit?`                                                                                     | Deletes a file; returns `null` on failure.              |
| `read_file`   | `func(path: string) -> string?`                                                                                   | Reads entire file; `null` on error.                     |
| `write_file`  | `func(path: string, data: string) -> Unit?`                                                                       | Writes entire file; `null` on error.                    |

File sizes and modification seconds use nullable signed 64-bit `long` values. Modification nanoseconds remain `int?` in
the normalized range 0 through 999,999,999 when supplied by the host. Whole-file reads remain bounded by `INT32_MAX`
bytes and return `null` for oversized files; string lengths and buffer transfer counts remain `int`.

Path-taking operations reject empty paths and embedded NUL before host filesystem calls. Windows uses UTF-8 to UTF-16
conversion and wide APIs, including the legacy whole-file helpers. POSIX passes filename bytes unchanged. Windows
metadata uses native handle information and FILETIME, including host-supported pre-epoch times and 100 ns precision. A
whole-file write succeeds only when both the write and stream close succeed.

The structured surface is additive:

| Type/Function                                                     | Result                                                             | Contract                                                                                                  |
| ----------------------------------------------------------------- | ------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------- |
| `FileType`                                                        | `Unknown`, `RegularFile`, `Directory`, `Symlink`, `OtherFile`      | Native classification or cheap directory hint.                                                            |
| `Metadata`                                                        | `file_type`, `size: long?`, `mtime_sec: long?`, `mtime_nsec: int?` | Existing-object metadata with persistent widths.                                                          |
| `metadata(path)` / `symlink_metadata(path)`                       | `MetadataResult`                                                   | `FoundMetadata(info)` or `MetadataFailed(error)`; follow the final link or inspect its entry.             |
| `same_file(left, right)`                                          | `SameFileResult`                                                   | `SameFile(bool)` or `SameFileFailed(error)`; compare followed native identities.                          |
| `absolute(path)` / `canonicalize(path)` / `current_dir()`         | `PathResult`                                                       | `ResolvedPath(string)` or `PathFailed(error)`; anchoring, existing-path resolution, or current directory. |
| `create_dir(path)` / `create_dir_all(path)`                       | `FsResult`                                                         | Create one directory or missing parents.                                                                  |
| `remove_file(path)` / `remove_dir(path)` / `remove_dir_all(path)` | `FsResult`                                                         | Unlink an entry, remove an empty directory, or remove a tree without following links.                     |
| `rename(source, destination)` / `replace(source, destination)`    | `FsResult`                                                         | Native entry rename or non-directory replacement; no cross-filesystem copy fallback.                      |
| `copy_file(source, destination)`                                  | `FsResult`                                                         | Copy regular-file bytes into a new, exclusively created destination.                                      |
| `set_current_dir(path)`                                           | `FsResult`                                                         | Change process-global current directory.                                                                  |

`FsResult` is `FsOk` or `FsFailed(OsError)`. Every path argument is a `string`. Failure is returned with its saved
native domain/code; missing identity inputs never become a successful `false`. See
[l1/docs/reference/filesystem.md][filesystem] for link policies, Windows root rules, replacement and failure behavior.

### `std.temp`

Use `create_file(parent: string?)` or `create_dir(parent: string?)` when a tool needs a private temporary object. Pass
`null` for the host default. An explicit parent takes precedence and a relative spelling is anchored at call time.
`system_temp_dir() -> fs::PathResult` inspects the default without creating anything. Creation validates its own parent.
POSIX selects nonempty `TMPDIR`, then `/tmp` when the variable is absent or empty. Windows uses `GetTempPath2W`
(including SYSTEM-specific selection) or `GetTempPathW` when the newer API is unavailable. For ordinary Windows
processes, selection follows `TMP`, `TEMP`, `USERPROFILE`, then the Windows directory. A selected invalid parent
produces an inspection error. Filesystem path encoding follows `std.fs`.

| Result           | Success                          | Failure                             | Consume exactly once       |
| ---------------- | -------------------------------- | ----------------------------------- | -------------------------- |
| `TempFileResult` | `CreatedFile(path, file, owner)` | `TempFileFailed(primary, rollback)` | `close_and_remove(result)` |
| `TempDirResult`  | `CreatedDir(path, owner)`        | `TempDirFailed(primary, rollback)`  | `remove_tree(result)`      |

Copies share one obligation. Retain the result before inspecting its variant. The read/write `std.file::File*` borrows
from the opaque owner and supports normal close, positioning, transfer and metadata operations. Both cleanup helpers
accept failed results. A scoped `with` cleanup may discard its return value; call the helper explicitly when the caller
must report cleanup alongside a primary application error.

Creation pins the parent, obtains 16 bytes from the OS entropy provider per attempt, and creates a single child
exclusively. After 32 name collisions it returns `AlreadyExists`. Entropy and other host failures return immediately.
Native handles are non-inheritable. The returned path is absolute and may retain a trusted alias spelling. Protection
requires a trusted filesystem, host administrator, and cooperating processes running as the effective user.

- POSIX walks every directory and symlink target from pinned descriptors. Components must be owned by root or the
  effective UID. A group- or world-writable directory must have the sticky bit, and alias ownership is checked before
  following its target. Creation requests mode `0600` for files and `0700` for directories, subject to the umask.
  Reviewed mode-enforcing volumes include Linux ext-family, Btrfs, XFS, tmpfs, ramfs and OverlayFS, and macOS APFS and
  HFS with ownership enabled. Other volumes return `Unsupported`. Darwin extended allow ACLs on a traversed directory or
  alias fail the trust check because they can change effective permissions or be inherited.
- Windows checks component owners and DACLs, including junction and symbolic-link targets. Trusted principals are the
  effective user, LocalSystem, built-in Administrators and TrustedInstaller. An `OWNER RIGHTS` grant applies to the
  verified owner of that component. Untrusted namespace-changing grants and unrecognized effective ACEs fail validation.
  The volume must support persistent ACLs. Exclusive handle-relative creation applies a protected DACL granting the
  effective user full access. A directory grants inheritable rights to that user. Creation reads back the owner and DACL
  before returning. If the filesystem drops the required protection, creation rolls back and reports `Unsupported`.
  Unknown reparse tags in parent paths also return `Unsupported`.

Cleanup consumes ownership even on failure. It checks the original entry against a retained identity. An absent entry
succeeds with zero removals, allowing `file::close` followed by publication through `fs::replace`. A replacement at the
original name survives and yields `VerifyIdentity` with `InvalidInput`. Recursive cleanup enumerates opened directories,
removes links and reparse points as leaves, and stops at the first failed operation. Descending past 256 nested
directories reports `ResourceExhausted` with the removal count so far. Coordinate changes by the same principal and
prevent mount or namespace changes during cleanup. Keep externally mounted trees outside the owned directory.

`Failure(operation, path, error)` carries the failing operation, diagnostic spelling and captured `OsError`. A creation
failure preserves a separate optional rollback failure. `CleanupResult(removed, close_failure, removal_failure)` reports
completed entry deletions (including the root) and preserves the ordinary file's first close failure independently of
tree or entry removal. On Windows a successful disposition may await other open handles for physical deletion. After a
partial failure the affected path helps the caller inspect residual entries. Process exit and crashes do not run this
cleanup contract. See [l1/docs/decisions/0065-secure-temporary-files-and-directories.md][temp-adr].

### `std.file`

Opaque `File` handles provide direct native I/O without library buffering. Import the module with an alias, such as
`import std.file as file;`, to distinguish its operations from path and buffer helpers. `FileOffset` aliases `long`;
buffer starts, lengths, and individual transfer counts remain `int`.

`OpenOptions(access, create, append)` selects `ReadOnly`, `WriteOnly`, or `ReadWrite`; `OpenExisting`, `OpenOrCreate`,
`CreateNew`, or `CreateOrTruncate`; and native append behavior. Creation and truncation require write access. Paths use
the same encoding and validation rules as `std.fs`, follow symbolic links, and open without child-process inheritance.

| Function                                                                                  | Result                   | Contract                                                                                                                |
| ----------------------------------------------------------------------------------------- | ------------------------ | ----------------------------------------------------------------------------------------------------------------------- |
| `open(path: string, options: OpenOptions)`                                                | `OpenFileResult`         | `OpenedFile(File*)` or `OpenFileFailed(OsError)`; a successful result owns one cleanup obligation.                      |
| `close(file: File*)`                                                                      | `CloseResult`            | `Closed` or `CloseFailed(OsError)`; retire the handle and save the first outcome, preserving the wrapper.               |
| `free_open_file_result(result: OpenFileResult)`                                           | `CloseResult`            | Close if necessary, destroy the wrapper exactly once, and return the saved close outcome; failed opens return `Closed`. |
| `read_some(file, buffer, start, count)` / `read_at(file, buffer, start, count, offset)`   | `std.os::ReadResult`     | One native attempt; positive partial progress succeeds, EOF is distinct, and positional reads preserve the cursor.      |
| `write_some(file, buffer, start, count)` / `write_at(file, buffer, start, count, offset)` | `std.os::WriteResult`    | One native attempt; positional writes preserve the cursor and reject append handles before transferring bytes.          |
| `read_exact(file, buffer, start, count)`                                                  | `ReadExactResult`        | Loop over successful partial reads, retaining total progress on EOF, timeout, or failure.                               |
| `write_all(file, buffer, start, count)`                                                   | `WriteAllResult`         | Loop over successful partial writes, retaining total progress on timeout or failure; zero progress is an error.         |
| `seek(file, offset, origin)` / `position(file)` / `size(file)`                            | `OffsetResult`           | `FileOffsetValue(long)` or `FileOffsetFailed(OsError)`; `origin` is `FromStart`, `FromCurrent`, or `FromEnd`.           |
| `truncate(file, size: long)`                                                              | `std.fs::FsResult`       | Set the extent without changing the cursor.                                                                             |
| `metadata(file)`                                                                          | `std.fs::MetadataResult` | Query the opened object even after its original path is renamed or replaced.                                            |
| `flush(file)`                                                                             | `std.os::FlushResult`    | Validate the live handle; no library buffer exists and no durability request is made.                                   |
| `sync_data(file)` / `sync_all(file)`                                                      | `std.fs::FsResult`       | Request data synchronization or data plus associated metadata; stronger host synchronization is permitted.              |

Transfer parameters are `File*`, `std.bytes::ByteBuffer*`, `start: int`, and `count: int`; positional offsets are
`FileOffset`. Callers resize read destinations first. Bounds are checked against logical size, including zero-length
ranges, and invalid ranges terminate execution in every runtime mode. Reads preserve buffer size on every outcome; only
the reported prefix contains transferred bytes. No operation exposes buffer storage or retains it after return.

`ReadExactResult` is `ReadComplete(count)`, `ReadExactEof(count)`, `ReadExactTimedOut(count, error)`, or
`ReadExactFailed(count, error)`. `WriteAllResult` is `WriteComplete(count)`, `WriteAllTimedOut(count, error)`, or
`WriteAllFailed(count, error)`. Counts include all completed attempts. Interruptions return immediately with accumulated
progress; helpers do not implicitly retry them. Valid zero-length sequential transfers on live handles succeed without
probing EOF. Positional transfers still check offsets, seekability, and append restrictions.

Register cleanup on the result before inspecting its variant:

```dea
with (let result = file::open(path, file::OpenOptions(file::ReadOnly, file::OpenExisting, false))
      => file::free_open_file_result(result)) {
    match (result) {
        OpenedFile(handle) => { /* Use the borrowed handle. */ }
        OpenFileFailed(error) => { /* Inspect the captured error. */ }
    }
}
```

Result copies share one cleanup obligation. Repeated `close` calls return the first outcome, including failures, without
another native close attempt. Other operations on a closed but live wrapper return `InvalidHandle`; after cleanup every
borrowed alias expires. Cleanup does not automatically propagate its result. Explicitly close and inspect the outcome
when successful completion depends on closing. See [l1/docs/reference/filesystem.md][filesystem] for native append,
synchronization, and close-failure limits.

### `std.dir`

`open` returns an owning `OpenDirResult`; its `Dir*` payload accesses a streaming cursor with host-defined entry order
and no implicit full metadata query. `DirEntry { name: string; file_type: std.fs::FileType; }` owns its name
independently of the cursor.

| Function                                                                        | Result          | Contract                                                                                                                                                |
| ------------------------------------------------------------------------------- | --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `open(path: string)`                                                            | `OpenDirResult` | `OpenedDir(Dir*)` or `OpenDirFailed(OsError)`; follows the directory path.                                                                              |
| `next(dir: Dir*)`                                                               | `NextResult`    | `Entry(DirEntry)`, `End`, or `NextFailed(OsError)`; excludes dot entries.                                                                               |
| `free_open_dir_result(result: OpenDirResult)`                                   | `FsResult`      | Close and destroy a successful cursor, including on close failure; return its captured close result. Failed opens require no cleanup and return `FsOk`. |
| `read_all(path: string)`                                                        | `EntriesResult` | `Entries(DirEntries*)` or `EntriesFailed(OsError)`; collect in host order and close before returning.                                                   |
| `entries_sort(result: EntriesResult, compare: func(DirEntry, DirEntry) -> int)` | `EntriesResult` | Sort a successful collection in place and return the same pointer; pass failures through without comparisons.                                           |
| `entries_sort_default(result: EntriesResult)`                                   | `EntriesResult` | Use `std.string::cmp_s` on entry names, ordering unsigned bytes without locale/case folding.                                                            |
| `entries_size(entries: DirEntries*)`                                            | `int`           | Logical count.                                                                                                                                          |
| `entries_get(entries: DirEntries*, index: int)`                                 | `DirEntry`      | Owning copy, with asserted logical bounds.                                                                                                              |
| `free_entries_result(result: EntriesResult)`                                    | `void`          | Release a successful collection and its names; failure variants require no cleanup.                                                                     |

Use `with (let result = entries_sort_default(read_all(path)) => free_entries_result(result))` for composable sorted
materialization. Result copies alias one resource: schedule exactly one cleanup across all aliases. Cleanup is not
idempotent; cursor and collection pointers expire afterward, while owning entry copies and saved names survive. The
lower-level `close`, `free_dir`, and `free_entries` functions are private; `read_all_sorted` is removed.

`End` and iteration failure repeat until cleanup. Materialization discards partial results on iteration/close failure;
allocation failure follows the stdlib's existing fatal managed-allocation policy. Sorting uses iterative in-place
heapsort with `O(n log n)` worst-case comparisons, constant auxiliary entry storage, and unspecified equal-key order.
Comparators return negative/zero/positive and must not mutate or free the collection. See
[l1/docs/reference/filesystem.md][filesystem] for error-aware cursor cleanup and ownership examples.

### `std.vector`

**Imports:** `sys.rt`, `sys.memory`, `std.assert`, `std.string`, `std.array`

| Type/Function                | Signature                                                        | Description                                     |
| ---------------------------- | ---------------------------------------------------------------- | ----------------------------------------------- |
| `VectorBase`                 | `struct VectorBase { arr: ArrayBase*; length: int; }`            | Untyped growable vector.                        |
| `vec_create`                 | `func(element_size: int, initial_capacity: int) -> VectorBase*`  | Creates vector storage.                         |
| `vec_grow`                   | `func(self: VectorBase*) -> void`                                | Ensures capacity and increments length.         |
| `vec_reserve`                | `func(self: VectorBase*, total_capacity: int) -> void`           | Ensures at least requested capacity.            |
| `vec_get`                    | `func(self: VectorBase*, index: int) -> void*`                   | Returns element pointer.                        |
| `vec_push`                   | `func(self: VectorBase*) -> void*`                               | Grows and returns pointer to new slot.          |
| `vec_size`                   | `func(self: VectorBase*) -> int`                                 | Returns logical length.                         |
| `vec_capacity`               | `func(self: VectorBase*) -> int`                                 | Returns current capacity.                       |
| `vec_clear`                  | `func(self: VectorBase*) -> void`                                | Clears vector and resets backing capacity to 1. |
| `vec_free`                   | `func(self: VectorBase*) -> void`                                | Frees vector storage.                           |
| `vec_push_bytes`             | `unsafe func(self: VectorBase*, src: byte*, count: int) -> void` | Bulk-appends bytes, including logical aliases.  |
| `vec_push_int/byte/bool/ptr` | typed push helpers                                               | Push typed scalar/pointer values.               |
| `vi_sort`                    | `func(self: VectorBase*) -> void`                                | Insertion sort for `int` vectors (ascending).   |
| `StringVector`               | `struct StringVector { storage: VectorBase*; }`                  | Owns the backing vector and its strings.        |
| `sv_create`                  | `func(initial_capacity: int) -> StringVector*`                   | Creates an empty string vector.                 |
| `sv_push`                    | `func(self: StringVector*, val: string) -> void`                 | Appends and retains a string.                   |
| `sv_get`                     | `func(self: StringVector*, index: int) -> string`                | Returns the indexed string.                     |
| `sv_size`                    | `func(self: StringVector*) -> int`                               | Returns the number of strings.                  |
| `sv_capacity`                | `func(self: StringVector*) -> int`                               | Returns the current capacity.                   |
| `sv_reserve`                 | `func(self: StringVector*, total_capacity: int) -> void`         | Reserves slots without changing the size.       |
| `sv_remove_last`             | `func(self: StringVector*) -> void`                              | Releases the last string. Fails if empty.       |
| `sv_sort`                    | `func(self: StringVector*) -> void`                              | Sorts strings lexicographically.                |
| `sv_clear`                   | `func(self: StringVector*) -> void`                              | Releases strings and resets capacity to one.    |
| `sv_free`                    | `func(self: StringVector*) -> void`                              | Releases all strings, storage and the wrapper.  |

`StringVector` is a distinct type. Migrate calls that relied on its former `VectorBase` alias to the corresponding
`sv_*` operations, including `sv_size`, `sv_reserve`, `sv_clear` and `sv_free`. Use `sv_remove_last` to discard an entry
instead of editing the length. Rebuild dependent modules after this representation change.

`vec_get` and the typed/string get helpers validate against logical length, never merely reserved capacity.
`vec_push_bytes` requires an unsafe context. For a positive count, provide that many readable source bytes. It accepts a
source range wholly within the vector's current logical bytes, including base and interior aliases when growth moves the
backing allocation. A backing-derived range that includes reserved but non-logical bytes is rejected before reserve,
copy, or length mutation. A positive source range that starts below but crosses into the backing storage is also
rejected defensively. Non-positive counts remain no-ops.

### `std.hashmap`

**Imports:** `sys.rt`, `sys.memory`, `std.assert`, `std.string`, `sys.hash`, `std.array`, `std.vector`

| Type/Function                     | Signature                                                                                                                                           | Description                                  |
| --------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------- |
| `StringPtrMap`                    | `struct StringPtrMap { capacity: int; count: int; tomb_count: int; states: ArrayBase*; hashes: ArrayBase*; keys: ArrayBase*; values: ArrayBase*; }` | Open-addressed `string -> void*` map.        |
| `spm_create/create_with_capacity` | constructors                                                                                                                                        | Create map with default or minimum capacity. |
| `spm_put/get/has/remove`          | map ops                                                                                                                                             | Insert/update/lookup/presence/remove.        |
| `spm_size/capacity/clear/free`    | management                                                                                                                                          | Size, capacity, clear entries, free map.     |
| `spm_keys`                        | `func(self: StringPtrMap*) -> StringVector*`                                                                                                        | Returns keys as new string vector.           |
| `spm_slot_occupied/key/value`     | iteration helpers                                                                                                                                   | Slot-level iteration support.                |
| `StringIntMap`                    | `struct StringIntMap { capacity: int; count: int; tomb_count: int; states: ArrayBase*; hashes: ArrayBase*; keys: ArrayBase*; values: ArrayBase*; }` | Open-addressed `string -> int` map.          |
| `sim_create/create_with_capacity` | constructors                                                                                                                                        | Create map with default or minimum capacity. |
| `sim_put/get/has/remove`          | map ops                                                                                                                                             | Insert/update/lookup/presence/remove.        |
| `sim_size/capacity/clear/free`    | management                                                                                                                                          | Size, capacity, clear entries, free map.     |
| `sim_keys`                        | `func(self: StringIntMap*) -> StringVector*`                                                                                                        | Returns keys as new string vector.           |
| `sim_slot_occupied/key/value`     | iteration helpers                                                                                                                                   | Slot-level iteration support.                |

### `std.hashset`

**Imports:** `sys.rt`, `sys.memory`, `std.assert`, `std.string`, `sys.hash`, `std.array`, `std.vector`

| Type/Function                    | Signature                                                                                                                    | Description                                  |
| -------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------- |
| `StringSet`                      | `struct StringSet { capacity: int; count: int; tomb_count: int; states: ArrayBase*; hashes: ArrayBase*; keys: ArrayBase*; }` | Open-addressed set of strings.               |
| `ss_create/create_with_capacity` | constructors                                                                                                                 | Create set with default or minimum capacity. |
| `ss_add`                         | `func(self: StringSet*, key: string) -> bool`                                                                                | Adds key; returns false if already present.  |
| `ss_has/remove`                  | set ops                                                                                                                      | Presence check and removal.                  |
| `ss_size/capacity/clear/free`    | management                                                                                                                   | Size, capacity, clear entries, free set.     |
| `ss_to_vector`                   | `func(self: StringSet*) -> StringVector*`                                                                                    | Returns elements as new vector.              |
| `ss_slot_occupied/key`           | iteration helpers                                                                                                            | Slot-level iteration support.                |

### `std.linear_map`

**Imports:** `sys.rt`, `sys.memory`, `std.assert`, `std.string`, `sys.hash`, `std.vector`, `std.integer`

| Type/Function           | Signature                                                                        | Description                                 |
| ----------------------- | -------------------------------------------------------------------------------- | ------------------------------------------- |
| `LinearMapBase`         | `struct LinearMapBase { entries: VectorBase*; key_size: int; value_size: int; }` | Generic byte-comparison linear map storage. |
| `lm_create/free/len`    | base lifecycle                                                                   | Create, free, and query length.             |
| `lm_set/get/remove`     | unsafe base ops                                                                  | Set/get/remove key-value by raw key bytes.  |
| `lm_contains_key/value` | unsafe base queries                                                              | Presence checks by key/value bytes.         |
| `StringStringLinearMap` | `struct StringStringLinearMap { base: LinearMapBase*; }`                         | `string -> string` specialization.          |
| `sslm_*`                | `create/free/len/set/get/contains/remove/key_at/value_at`                        | ARC-aware string map API.                   |
| `IntStringLinearMap`    | `struct IntStringLinearMap { base: LinearMapBase*; }`                            | `int -> string` specialization.             |
| `islm_*`                | `create/free/len/set/get/contains/remove/key_at/value_at`                        | ARC-aware int/string map API.               |

The raw `lm_set`, `lm_get`, `lm_remove`, `lm_contains_key` and `lm_contains_value` operations require an unsafe context.
Supply readable key and value storage of the sizes used to create the map. Inputs to `lm_set` must stay valid through
growth and must not overlap the destination. The typed string and integer specializations retain ordinary signatures.

Raw entries use an aligned header stride with packed key and value byte ranges. Negative sizes and unrepresentable
allocation sizes fail before allocation. Zero-length payloads remain valid, with backing storage for an addressable
empty value. Padding is excluded from hashes and comparisons. A payload address returned by `lm_get` has no arbitrary
typed alignment guarantee. Copy bytes or establish alignment and representation before recovery as `T*`. String/string
and int/string specializations retain their separate typed layouts. Rebuild consumers that inspect the raw map backing
stride.

### `std.io`

**Imports:** `sys.rt`, `sys.memory`, `sys.os`, `std.array`, `std.assert`, `std.os`, `std.string`, `std.text`, `std.unit`

The additive result helpers use the structured errors and concrete result enums from `std.os`. Existing
optional/boolean/sentinel signatures retain their behavior. Wide numeric helpers use `_ui`, `_l`, `_ul`, `_f`, and `_d`
suffixes for `uint`, `long`, `ulong`, `float`, and `double`.

| Result helper              | Signature                                                      | Description                                                         |
| -------------------------- | -------------------------------------------------------------- | ------------------------------------------------------------------- |
| `read_stdin_some_result`   | `func(buf: ByteArray*, start: int, count: int) -> ReadResult`  | Returns transferred bytes, clean EOF, timeout, or captured failure. |
| `write_stdout_some_result` | `func(buf: ByteArray*, start: int, count: int) -> WriteResult` | Returns bytes accepted by stdout, timeout, or captured failure.     |
| `write_stderr_some_result` | `func(buf: ByteArray*, start: int, count: int) -> WriteResult` | Returns bytes accepted by stderr, timeout, or captured failure.     |
| `flush_stdout_result`      | `func() -> FlushResult`                                        | Flushes stdout's C stdio buffer and reports its result.             |
| `flush_stderr_result`      | `func() -> FlushResult`                                        | Flushes stderr's C stdio buffer and reports its result.             |

The byte helpers assert the same valid `ByteArray` range as the legacy helpers, including for zero counts. A valid zero
count succeeds with zero transferred bytes without touching the host stream or observing EOF. Positive partial reads and
writes are successful; interruptions are returned without an implicit retry. Writes count bytes accepted by C stdio, so
a later explicit flush may report a delayed failure. Flush does not request durable storage. These helpers do not change
the host or application's `SIGPIPE` disposition, configure timeouts, or introduce an exact/all result API.

| Function            | Signature                                                | Description                                                                         |
| ------------------- | -------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| `read_line`         | `func() -> string?`                                      | Reads line from stdin; `null` on EOF/error.                                         |
| `read_char`         | `func() -> int?`                                         | Reads one byte as int; `null` on EOF/error.                                         |
| `read_char_or_eof`  | `func() -> int`                                          | Reads one byte; returns `-1` on EOF/error.                                          |
| `read_delim`        | `func(delim: byte) -> string?`                           | Reads through one delimiter byte; excludes and consumes it.                         |
| `read_delim_any`    | `func(delims: string) -> string?`                        | Reads through any byte in a non-empty delimiter set.                                |
| `read_delim_ws`     | `func() -> string?`                                      | Skips leading ASCII whitespace, then reads one whitespace-delimited token.          |
| `read_i`            | `func() -> int?`                                         | Parses the next whitespace token as `int`; `null` on EOF, invalid text, or range.   |
| `read_ui`           | `func() -> uint?`                                        | Parses the next whitespace token as `uint`; `null` on EOF, invalid text, or range.  |
| `read_l`            | `func() -> long?`                                        | Parses the next whitespace token as `long`; `null` on EOF, invalid text, or range.  |
| `read_ul`           | `func() -> ulong?`                                       | Parses the next whitespace token as `ulong`; `null` on EOF, invalid text, or range. |
| `read_stdin_some`   | `func(buf: ByteArray*, start: int, count: int) -> int?`  | Reads raw bytes into one checked subrange; `0` means EOF and `null` means error.    |
| `write_stdout_some` | `func(buf: ByteArray*, start: int, count: int) -> int?`  | Writes bytes from one checked subrange to stdout.                                   |
| `write_stderr_some` | `func(buf: ByteArray*, start: int, count: int) -> int?`  | Writes bytes from one checked subrange to stderr.                                   |
| `write_stdout_all`  | `func(buf: ByteArray*, start: int, count: int) -> Unit?` | Writes exactly `count` bytes from one checked subrange to stdout or returns `null`. |
| `write_stderr_all`  | `func(buf: ByteArray*, start: int, count: int) -> Unit?` | Writes exactly `count` bytes from one checked subrange to stderr or returns `null`. |
| `flush_stdout`      | `func() -> void`                                         | Flushes stdout.                                                                     |
| `flush_stderr`      | `func() -> void`                                         | Flushes stderr.                                                                     |
| `printl`            | `func() -> void`                                         | Prints newline to stdout.                                                           |
| `print_s`           | `func(s: string) -> void`                                | Prints string to stdout.                                                            |
| `print_i`           | `func(x: int) -> void`                                   | Prints int to stdout.                                                               |
| `print_ui`          | `func(x: uint) -> void`                                  | Prints uint to stdout.                                                              |
| `print_l`           | `func(x: long) -> void`                                  | Prints long to stdout.                                                              |
| `print_ul`          | `func(x: ulong) -> void`                                 | Prints ulong to stdout.                                                             |
| `print_f`           | `func(x: float) -> void`                                 | Prints float to stdout.                                                             |
| `print_d`           | `func(x: double) -> void`                                | Prints double to stdout.                                                            |
| `print_b`           | `func(x: bool) -> void`                                  | Prints bool to stdout.                                                              |
| `printl_s`          | `func(s: string) -> void`                                | Prints string + newline to stdout.                                                  |
| `printl_i`          | `func(x: int) -> void`                                   | Prints int + newline to stdout.                                                     |
| `printl_ui`         | `func(x: uint) -> void`                                  | Prints uint + newline to stdout.                                                    |
| `printl_l`          | `func(x: long) -> void`                                  | Prints long + newline to stdout.                                                    |
| `printl_ul`         | `func(x: ulong) -> void`                                 | Prints ulong + newline to stdout.                                                   |
| `printl_f`          | `func(x: float) -> void`                                 | Prints float + newline to stdout.                                                   |
| `printl_d`          | `func(x: double) -> void`                                | Prints double + newline to stdout.                                                  |
| `printl_b`          | `func(x: bool) -> void`                                  | Prints bool + newline to stdout.                                                    |
| `print_ss`          | `func(s1: string, s2: string) -> void`                   | Prints two values separated by space.                                               |
| `print_si`          | `func(s: string, x: int) -> void`                        | Prints two values separated by space.                                               |
| `print_sb`          | `func(s: string, b: bool) -> void`                       | Prints two values separated by space.                                               |
| `print_is`          | `func(x: int, s: string) -> void`                        | Prints two values separated by space.                                               |
| `print_ii`          | `func(x1: int, x2: int) -> void`                         | Prints two values separated by space.                                               |
| `print_ib`          | `func(x: int, b: bool) -> void`                          | Prints two values separated by space.                                               |
| `print_bs`          | `func(b: bool, s: string) -> void`                       | Prints two values separated by space.                                               |
| `print_bi`          | `func(b: bool, x: int) -> void`                          | Prints two values separated by space.                                               |
| `print_bb`          | `func(b1: bool, b2: bool) -> void`                       | Prints two values separated by space.                                               |
| `printl_ss`         | `func(s1: string, s2: string) -> void`                   | `print_ss` + newline.                                                               |
| `printl_si`         | `func(s: string, x: int) -> void`                        | `print_si` + newline.                                                               |
| `printl_sb`         | `func(s: string, b: bool) -> void`                       | `print_sb` + newline.                                                               |
| `printl_is`         | `func(x: int, s: string) -> void`                        | `print_is` + newline.                                                               |
| `printl_ii`         | `func(x1: int, x2: int) -> void`                         | `print_ii` + newline.                                                               |
| `printl_ib`         | `func(x: int, b: bool) -> void`                          | `print_ib` + newline.                                                               |
| `printl_bs`         | `func(b: bool, s: string) -> void`                       | `print_bs` + newline.                                                               |
| `printl_bi`         | `func(b: bool, x: int) -> void`                          | `print_bi` + newline.                                                               |
| `printl_bb`         | `func(b1: bool, b2: bool) -> void`                       | `print_bb` + newline.                                                               |
| `err_printl`        | `func() -> void`                                         | Prints newline to stderr.                                                           |
| `err_print_s`       | `func(s: string) -> void`                                | Prints string to stderr.                                                            |
| `err_print_i`       | `func(x: int) -> void`                                   | Prints int to stderr.                                                               |
| `err_print_ui`      | `func(x: uint) -> void`                                  | Prints uint to stderr.                                                              |
| `err_print_l`       | `func(x: long) -> void`                                  | Prints long to stderr.                                                              |
| `err_print_ul`      | `func(x: ulong) -> void`                                 | Prints ulong to stderr.                                                             |
| `err_print_f`       | `func(x: float) -> void`                                 | Prints float to stderr.                                                             |
| `err_print_d`       | `func(x: double) -> void`                                | Prints double to stderr.                                                            |
| `err_print_b`       | `func(x: bool) -> void`                                  | Prints bool to stderr.                                                              |
| `err_printl_s`      | `func(s: string) -> void`                                | Prints string + newline to stderr.                                                  |
| `err_printl_i`      | `func(x: int) -> void`                                   | Prints int + newline to stderr.                                                     |
| `err_printl_ui`     | `func(x: uint) -> void`                                  | Prints uint + newline to stderr.                                                    |
| `err_printl_l`      | `func(x: long) -> void`                                  | Prints long + newline to stderr.                                                    |
| `err_printl_ul`     | `func(x: ulong) -> void`                                 | Prints ulong + newline to stderr.                                                   |
| `err_printl_f`      | `func(x: float) -> void`                                 | Prints float + newline to stderr.                                                   |
| `err_printl_d`      | `func(x: double) -> void`                                | Prints double + newline to stderr.                                                  |
| `err_printl_b`      | `func(x: bool) -> void`                                  | Prints bool + newline to stderr.                                                    |
| `err_print_ss`      | `func(s1: string, s2: string) -> void`                   | Prints two values separated by space.                                               |
| `err_print_si`      | `func(s: string, x: int) -> void`                        | Prints two values separated by space.                                               |
| `err_print_sb`      | `func(s: string, b: bool) -> void`                       | Prints two values separated by space.                                               |
| `err_print_is`      | `func(x: int, s: string) -> void`                        | Prints two values separated by space.                                               |
| `err_print_ii`      | `func(x1: int, x2: int) -> void`                         | Prints two values separated by space.                                               |
| `err_print_ib`      | `func(x: int, b: bool) -> void`                          | Prints two values separated by space.                                               |
| `err_print_bs`      | `func(b: bool, s: string) -> void`                       | Prints two values separated by space.                                               |
| `err_print_bi`      | `func(b: bool, x: int) -> void`                          | Prints two values separated by space.                                               |
| `err_print_bb`      | `func(b1: bool, b2: bool) -> void`                       | Prints two values separated by space.                                               |

### `std.integer`

**Imports:** `std.assert`

Integer helper module. The unsuffixed surface is the shared `int` API; L1-only fixed-width helpers use explicit `_ui`,
`_l`, and `_ul` suffixes for `uint`, `long`, and `ulong`. Floating-point helpers stay out of `std.integer`.

| Function      | Signature                               | Description                                                                                               |
| ------------- | --------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| `emod`        | `func(a: int, b: int) -> int`           | Euclidean modulo. Requires `b > 0`; always returns a result in `[0, b)`.                                  |
| `ediv`        | `func(a: int, b: int) -> int`           | Euclidean quotient paired with `emod`. Requires `b > 0`.                                                  |
| `div_floor`   | `func(a: int, b: int) -> int`           | Mathematical floor quotient. Requires `b != 0` and a representable result (excluding `int_min() / -1`).   |
| `div_ceil`    | `func(a: int, b: int) -> int`           | Mathematical ceiling quotient. Requires `b != 0` and a representable result (excluding `int_min() / -1`). |
| `min`         | `func(a: int, b: int) -> int`           | Returns the smaller operand.                                                                              |
| `max`         | `func(a: int, b: int) -> int`           | Returns the larger operand.                                                                               |
| `clamp`       | `func(x: int, lo: int, hi: int) -> int` | Clamps `x` into `[lo, hi]`. Requires `lo <= hi`.                                                          |
| `sign`        | `func(x: int) -> int`                   | Returns `-1`, `0`, or `1` based on the sign of `x`.                                                       |
| `is_even`     | `func(x: int) -> bool`                  | Returns whether `x` is evenly divisible by 2.                                                             |
| `is_odd`      | `func(x: int) -> bool`                  | Returns whether `x` is not evenly divisible by 2.                                                         |
| `is_multiple` | `func(a: int, b: int) -> bool`          | Returns whether `a` is evenly divisible by `b`. Requires `b != 0`.                                        |
| `abs`         | `func(x: int) -> int?`                  | Absolute value. Returns `null` when the mathematical result is not representable as `int`.                |
| `gcd`         | `func(a: int, b: int) -> int?`          | Non-negative greatest common divisor. Returns `null` when the mathematical result is not representable.   |
| `lcm`         | `func(a: int, b: int) -> int?`          | Non-negative least common multiple. Returns `null` on overflow or non-representable results.              |
| `pow`         | `func(base: int, exp: int) -> int?`     | Integer exponentiation. Returns `null` for `exp < 0` or overflow.                                         |
| `isqrt`       | `func(x: int) -> int?`                  | Floor integer square root. Returns `null` when `x < 0`.                                                   |
| `align_down`  | `func(x: int, align: int) -> int?`      | Rounds `x` down to the nearest multiple of `align`. Requires `align > 0`; returns `null` on overflow.     |
| `align_up`    | `func(x: int, align: int) -> int?`      | Rounds `x` up to the nearest multiple of `align`. Requires `align > 0`; returns `null` on overflow.       |
| `is_aligned`  | `func(x: int, align: int) -> bool`      | Returns whether `x` is already aligned to `align`. Requires `align > 0`.                                  |

Unsigned `uint` helpers use ordinary unsigned division names because Euclidean and ordinary unsigned division coincide.

| Function         | Signature                                   | Description                                                                                         |
| ---------------- | ------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| `div_ui`         | `func(a: uint, b: uint) -> uint`            | Unsigned quotient. Requires `b != 0`.                                                               |
| `mod_ui`         | `func(a: uint, b: uint) -> uint`            | Unsigned remainder. Requires `b != 0`.                                                              |
| `div_ceil_ui`    | `func(a: uint, b: uint) -> uint`            | Unsigned ceiling quotient. Requires `b != 0`.                                                       |
| `min_ui`         | `func(a: uint, b: uint) -> uint`            | Returns the smaller operand.                                                                        |
| `max_ui`         | `func(a: uint, b: uint) -> uint`            | Returns the larger operand.                                                                         |
| `clamp_ui`       | `func(x: uint, lo: uint, hi: uint) -> uint` | Clamps `x` into `[lo, hi]`. Requires `lo <= hi`.                                                    |
| `is_even_ui`     | `func(x: uint) -> bool`                     | Returns whether `x` is evenly divisible by 2.                                                       |
| `is_odd_ui`      | `func(x: uint) -> bool`                     | Returns whether `x` is not evenly divisible by 2.                                                   |
| `is_multiple_ui` | `func(a: uint, b: uint) -> bool`            | Returns whether `a` is evenly divisible by `b`. Requires `b != 0`.                                  |
| `gcd_ui`         | `func(a: uint, b: uint) -> uint`            | Greatest common divisor.                                                                            |
| `lcm_ui`         | `func(a: uint, b: uint) -> uint?`           | Least common multiple. Returns `null` on overflow.                                                  |
| `pow_ui`         | `func(base: uint, exp: int) -> uint?`       | Integer exponentiation. Returns `null` for `exp < 0` or overflow.                                   |
| `isqrt_ui`       | `func(x: uint) -> uint`                     | Floor integer square root.                                                                          |
| `align_down_ui`  | `func(x: uint, align: uint) -> uint`        | Rounds `x` down to the nearest multiple of `align`. Requires `align > 0`.                           |
| `align_up_ui`    | `func(x: uint, align: uint) -> uint?`       | Rounds `x` up to the nearest multiple of `align`. Requires `align > 0`; returns `null` on overflow. |
| `is_aligned_ui`  | `func(x: uint, align: uint) -> bool`        | Returns whether `x` is already aligned to `align`. Requires `align > 0`.                            |

Signed `long` helpers mirror the shared signed policy, including nullable results for `LONG_MIN` representability and
overflow edges.

| Function        | Signature                                   | Description                                                                                                |
| --------------- | ------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| `emod_l`        | `func(a: long, b: long) -> long`            | Euclidean modulo. Requires `b > 0`; always returns a result in `[0, b)`.                                   |
| `ediv_l`        | `func(a: long, b: long) -> long`            | Euclidean quotient paired with `emod_l`. Requires `b > 0`.                                                 |
| `div_floor_l`   | `func(a: long, b: long) -> long`            | Mathematical floor quotient. Requires `b != 0` and a representable result (excluding `long_min() / -1`).   |
| `div_ceil_l`    | `func(a: long, b: long) -> long`            | Mathematical ceiling quotient. Requires `b != 0` and a representable result (excluding `long_min() / -1`). |
| `min_l`         | `func(a: long, b: long) -> long`            | Returns the smaller operand.                                                                               |
| `max_l`         | `func(a: long, b: long) -> long`            | Returns the larger operand.                                                                                |
| `clamp_l`       | `func(x: long, lo: long, hi: long) -> long` | Clamps `x` into `[lo, hi]`. Requires `lo <= hi`.                                                           |
| `sign_l`        | `func(x: long) -> int`                      | Returns `-1`, `0`, or `1` based on the sign of `x`.                                                        |
| `is_even_l`     | `func(x: long) -> bool`                     | Returns whether `x` is evenly divisible by 2.                                                              |
| `is_odd_l`      | `func(x: long) -> bool`                     | Returns whether `x` is not evenly divisible by 2.                                                          |
| `is_multiple_l` | `func(a: long, b: long) -> bool`            | Returns whether `a` is evenly divisible by `b`. Requires `b != 0`.                                         |
| `abs_l`         | `func(x: long) -> long?`                    | Absolute value. Returns `null` when the mathematical result is not representable as `long`.                |
| `gcd_l`         | `func(a: long, b: long) -> long?`           | Non-negative greatest common divisor. Returns `null` when the mathematical result is not representable.    |
| `lcm_l`         | `func(a: long, b: long) -> long?`           | Non-negative least common multiple. Returns `null` on overflow or non-representable results.               |
| `pow_l`         | `func(base: long, exp: int) -> long?`       | Integer exponentiation. Returns `null` for `exp < 0` or overflow.                                          |
| `isqrt_l`       | `func(x: long) -> long?`                    | Floor integer square root. Returns `null` when `x < 0`.                                                    |
| `align_down_l`  | `func(x: long, align: long) -> long?`       | Rounds `x` down to the nearest multiple of `align`. Requires `align > 0`; returns `null` on overflow.      |
| `align_up_l`    | `func(x: long, align: long) -> long?`       | Rounds `x` up to the nearest multiple of `align`. Requires `align > 0`; returns `null` on overflow.        |
| `is_aligned_l`  | `func(x: long, align: long) -> bool`        | Returns whether `x` is already aligned to `align`. Requires `align > 0`.                                   |

Unsigned `ulong` helpers intentionally omit signed-only concepts such as `sign_ul`, `abs_ul`, `ediv_ul`, and `emod_ul`.

| Function         | Signature                                       | Description                                                                                         |
| ---------------- | ----------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| `div_ul`         | `func(a: ulong, b: ulong) -> ulong`             | Unsigned quotient. Requires `b != 0`.                                                               |
| `mod_ul`         | `func(a: ulong, b: ulong) -> ulong`             | Unsigned remainder. Requires `b != 0`.                                                              |
| `div_ceil_ul`    | `func(a: ulong, b: ulong) -> ulong`             | Unsigned ceiling quotient. Requires `b != 0`.                                                       |
| `min_ul`         | `func(a: ulong, b: ulong) -> ulong`             | Returns the smaller operand.                                                                        |
| `max_ul`         | `func(a: ulong, b: ulong) -> ulong`             | Returns the larger operand.                                                                         |
| `clamp_ul`       | `func(x: ulong, lo: ulong, hi: ulong) -> ulong` | Clamps `x` into `[lo, hi]`. Requires `lo <= hi`.                                                    |
| `is_even_ul`     | `func(x: ulong) -> bool`                        | Returns whether `x` is evenly divisible by 2.                                                       |
| `is_odd_ul`      | `func(x: ulong) -> bool`                        | Returns whether `x` is not evenly divisible by 2.                                                   |
| `is_multiple_ul` | `func(a: ulong, b: ulong) -> bool`              | Returns whether `a` is evenly divisible by `b`. Requires `b != 0`.                                  |
| `gcd_ul`         | `func(a: ulong, b: ulong) -> ulong`             | Greatest common divisor.                                                                            |
| `lcm_ul`         | `func(a: ulong, b: ulong) -> ulong?`            | Least common multiple. Returns `null` on overflow.                                                  |
| `pow_ul`         | `func(base: ulong, exp: int) -> ulong?`         | Integer exponentiation. Returns `null` for `exp < 0` or overflow.                                   |
| `isqrt_ul`       | `func(x: ulong) -> ulong`                       | Floor integer square root.                                                                          |
| `align_down_ul`  | `func(x: ulong, align: ulong) -> ulong`         | Rounds `x` down to the nearest multiple of `align`. Requires `align > 0`.                           |
| `align_up_ul`    | `func(x: ulong, align: ulong) -> ulong?`        | Rounds `x` up to the nearest multiple of `align`. Requires `align > 0`; returns `null` on overflow. |
| `is_aligned_ul`  | `func(x: ulong, align: ulong) -> bool`          | Returns whether `x` is already aligned to `align`. Requires `align > 0`.                            |

### `std.real`

**Imports:** `sys.real`

Floating-point helper module for classification, basic operations, rounding, remainder/decomposition, and transcendental
math.

`PI_F`, `PI`, `E_F`, `E`, `NAN_F`, `NAN`, `INFINITY_F`, and `INFINITY` are module-level `let` values. The compiler
lowers runtime-initialized top-level `let` bindings through hidden module-init functions that run before user `main`.

The `modf_*` and `frexp_*` helpers return small named result structs:

| Type          | Definition                                                   | Description                                            |
| ------------- | ------------------------------------------------------------ | ------------------------------------------------------ |
| `FracPartsF`  | `struct FracPartsF { int_part: float; frac_part: float; }`   | Result of `modf_f`: integral and fractional parts.     |
| `FracPartsD`  | `struct FracPartsD { int_part: double; frac_part: double; }` | Result of `modf_d`: integral and fractional parts.     |
| `FrexpPartsF` | `struct FrexpPartsF { significand: float; exp: int; }`       | Result of `frexp_f`: normalized fraction and exponent. |
| `FrexpPartsD` | `struct FrexpPartsD { significand: double; exp: int; }`      | Result of `frexp_d`: normalized fraction and exponent. |

| Member         | Signature / Type                                                  | Description                                                           |
| -------------- | ----------------------------------------------------------------- | --------------------------------------------------------------------- |
| `PI_F`         | `float`                                                           | Single-precision approximation of pi.                                 |
| `PI`           | `double`                                                          | Double-precision approximation of pi.                                 |
| `E_F`          | `float`                                                           | Single-precision approximation of Euler's number.                     |
| `E`            | `double`                                                          | Double-precision approximation of Euler's number.                     |
| `NAN_F`        | `float`                                                           | Single-precision NaN value.                                           |
| `NAN`          | `double`                                                          | Double-precision NaN value.                                           |
| `INFINITY_F`   | `float`                                                           | Single-precision positive infinity.                                   |
| `INFINITY`     | `double`                                                          | Double-precision positive infinity.                                   |
| `is_nan_*`     | `func(x: float) -> bool`, `func(x: double) -> bool`               | Returns true if `x` is NaN.                                           |
| `is_inf_*`     | `func(x: float) -> bool`, `func(x: double) -> bool`               | Returns true if `x` is positive or negative infinity.                 |
| `is_finite_*`  | `func(x: float) -> bool`, `func(x: double) -> bool`               | Returns true if `x` is neither NaN nor infinite.                      |
| `signbit_*`    | `func(x: float) -> bool`, `func(x: double) -> bool`               | Returns true if the sign bit of `x` is set.                           |
| `abs_*`        | `func(x: float) -> float`, `func(x: double) -> double`            | Returns the absolute value of `x`.                                    |
| `sqrt_*`       | `func(x: float) -> float`, `func(x: double) -> double`            | Returns the square root of `x`.                                       |
| `cbrt_*`       | `func(x: float) -> float`, `func(x: double) -> double`            | Returns the cube root of `x`.                                         |
| `hypot_*`      | `func(x: float, y: float) -> float`, `...`                        | Returns the hypotenuse without intermediate overflow or underflow.    |
| `floor_*`      | `func(x: float) -> float`, `func(x: double) -> double`            | Returns the largest integral value not greater than `x`.              |
| `ceil_*`       | `func(x: float) -> float`, `func(x: double) -> double`            | Returns the smallest integral value not less than `x`.                |
| `trunc_*`      | `func(x: float) -> float`, `func(x: double) -> double`            | Rounds `x` toward zero to an integral value.                          |
| `round_*`      | `func(x: float) -> float`, `func(x: double) -> double`            | Rounds `x` to the nearest integral value.                             |
| `fmod_*`       | `func(x: float, y: float) -> float`, `...`                        | Returns the floating-point remainder of `x/y`.                        |
| `remainder_*`  | `func(x: float, y: float) -> float`, `...`                        | Returns the IEEE 754 floating-point remainder.                        |
| `modf_*`       | `func(x: float) -> FracPartsF`, `func(x: double) -> FracPartsD`   | Decomposes `x` into integral and fractional parts.                    |
| `frexp_*`      | `func(x: float) -> FrexpPartsF`, `func(x: double) -> FrexpPartsD` | Decomposes `x` into a normalized fraction and an integral power of 2. |
| `ldexp_*`      | `func(x: float, exp: int) -> float`, `...`                        | Multiplies `x` by 2 raised to the power `exp`.                        |
| `copy_sign_*`  | `func(x: float, y: float) -> float`, `...`                        | Returns a value with the magnitude of `x` and the sign of `y`.        |
| `next_after_*` | `func(x: float, y: float) -> float`, `...`                        | Returns the next representable value of `x` in the direction of `y`.  |
| `exp_*`        | `func(x: float) -> float`, `func(x: double) -> double`            | Returns e raised to the power of `x`.                                 |
| `exp2_*`       | `func(x: float) -> float`, `func(x: double) -> double`            | Returns 2 raised to the power of `x`.                                 |
| `log_*`        | `func(x: float) -> float`, `func(x: double) -> double`            | Returns the natural logarithm of `x`.                                 |
| `log10_*`      | `func(x: float) -> float`, `func(x: double) -> double`            | Returns the base-10 logarithm of `x`.                                 |
| `log2_*`       | `func(x: float) -> float`, `func(x: double) -> double`            | Returns the base-2 logarithm of `x`.                                  |
| `pow_*`        | `func(x: float, y: float) -> float`, `...`                        | Returns `x` raised to the power `y`.                                  |
| `sin_*`        | `func(x: float) -> float`, `func(x: double) -> double`            | Returns the sine of `x`.                                              |
| `cos_*`        | `func(x: float) -> float`, `func(x: double) -> double`            | Returns the cosine of `x`.                                            |
| `tan_*`        | `func(x: float) -> float`, `func(x: double) -> double`            | Returns the tangent of `x`.                                           |
| `asin_*`       | `func(x: float) -> float`, `func(x: double) -> double`            | Returns the arc-sine of `x`.                                          |
| `acos_*`       | `func(x: float) -> float`, `func(x: double) -> double`            | Returns the arc-cosine of `x`.                                        |
| `atan_*`       | `func(x: float) -> float`, `func(x: double) -> double`            | Returns the arc-tangent of `x`.                                       |
| `atan2_*`      | `func(x: float, y: float) -> float`, `...`                        | Returns the quadrant-aware arc-tangent for the pair `(x, y)`.         |

### `std.optional`

**Imports:** `std.assert`

| Function      | Signature                                       | Description                           |
| ------------- | ----------------------------------------------- | ------------------------------------- |
| `unwrap_or_s` | `func(opt: string?, default: string) -> string` | Returns value or default.             |
| `unwrap_or_i` | `func(opt: int?, default: int) -> int`          | Returns value or default.             |
| `unwrap_or_b` | `func(opt: bool?, default: bool) -> bool`       | Returns value or default.             |
| `expect_s`    | `func(opt: string?, msg: string) -> string`     | Returns value or aborts with message. |
| `expect_i`    | `func(opt: int?, msg: string) -> int`           | Returns value or aborts with message. |
| `expect_b`    | `func(opt: bool?, msg: string) -> bool`         | Returns value or aborts with message. |

### `std.os`

**Imports:** `sys.os`

| Type/Function   | Definition or signature                                                                                                                                                                                                                                                                                      | Description                                           |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------- |
| `ErrorKind`     | `Other`, `NotFound`, `PermissionDenied`, `AlreadyExists`, `InvalidInput`, `InvalidHandle`, `Interrupted`, `WouldBlock`, `BrokenPipe`, `TimedOut`, `Unsupported`, `NotSeekable`, `OutOfMemory`, `ResourceExhausted`, `IoError`, `IsDirectory`, `NotDirectory`, `DirectoryNotEmpty`, `NoSpace`, `FileTooLarge` | Portable normalized error categories.                 |
| `ErrorDomain`   | `Runtime`, `Errno`, `Win32`, `NtStatus`                                                                                                                                                                                                                                                                      | Identifies the native error namespace.                |
| `OsError`       | `struct OsError { kind: ErrorKind; domain: ErrorDomain; native_code: long; }`                                                                                                                                                                                                                                | Captured failure with its original native code.       |
| `ReadResult`    | `Read(count: int)`, `Eof`, `ReadTimedOut(error: OsError)`, `ReadFailed(error: OsError)`                                                                                                                                                                                                                      | One read outcome; positive partial transfers succeed. |
| `WriteResult`   | `Written(count: int)`, `WriteTimedOut(error: OsError)`, `WriteFailed(error: OsError)`                                                                                                                                                                                                                        | One write outcome, including successful short writes. |
| `FlushResult`   | `Flushed`, `FlushTimedOut(error: OsError)`, `FlushFailed(error: OsError)`                                                                                                                                                                                                                                    | One output-flush outcome.                             |
| `error_message` | `func(error: OsError) -> string`                                                                                                                                                                                                                                                                             | Renders a diagnostic message from captured data.      |

Portable code branches on `ErrorKind`; `ErrorDomain` and signed `long` `native_code` retain host diagnostics without
narrowing a Windows native code through `int`. Windows CRT stdio failures use `Errno`, while native Windows APIs use
`Win32`; BCrypt provider and handle-relative temporary-file system calls retain failures in `NtStatus`. NTSTATUS
preserves its unsigned 32-bit value in a positive `long`. Unknown native codes normalize to `Other` and retain their
domain and value. Runtime argument validation uses `Runtime` / `InvalidInput` with code zero; an I/O failure without a
host code uses `Runtime` / `IoError` with code zero. No error is inferred from ambient `std.system::errno()` after the
operation.

Timeout variants retain the captured `TimedOut` error but remain distinct operation states. The result helpers do not
configure a deadline or timeout. Error messages may depend on the host and locale and are unsuitable for portable
branching or exact string assertions; fallback diagnostics include the category, domain, and code. Provider-specific
operation results and additional native domains belong to their consumers.

See [l1/docs/decisions/0045-direct-os-errors-and-io-results.md][os-results].

### `std.path`

**Imports:** `std.string`, `std.text`

| Function        | Signature                                   | Description                                                    |
| --------------- | ------------------------------------------- | -------------------------------------------------------------- |
| `is_sep`        | `func(c: byte) -> bool`                     | Returns whether byte is `/` or `\\`.                           |
| `is_absolute`   | `func(path: string) -> bool`                | Supports POSIX absolute paths and Windows drive roots.         |
| `has_parent`    | `func(path: string) -> bool`                | Returns whether the path contains a separator.                 |
| `basename`      | `func(path: string) -> string`              | Returns final path component with trailing separators trimmed. |
| `parent`        | `func(path: string) -> string`              | Returns parent directory or `.` when no parent exists.         |
| `stem`          | `func(path: string) -> string`              | Removes the final extension from the basename when present.    |
| `join`          | `func(root: string, rel: string) -> string` | Appends one path separator between `root` and `rel`.           |
| `has_extension` | `func(path: string, ext: string) -> bool`   | Matches the final basename extension, with or without `.`.     |

### `std.rand`

**Imports:** `sys.rt`

| Function         | Signature                             | Description                                           |
| ---------------- | ------------------------------------- | ----------------------------------------------------- |
| `rand_seed`      | `func(seed: int) -> void`             | Seeds RNG. `0` selects time-based seed.               |
| `rand_int`       | `func(max: int) -> int`               | Returns random int in `[0, max)`.                     |
| `rand_int_range` | `func(min: int, max: int) -> int`     | Returns random int in `[min, max)`.                   |
| `rand_bool`      | `func() -> bool`                      | Returns random bool.                                  |
| `rand_dice`      | `func(sides: int, rolls: int) -> int` | Rolls `rolls` dice of `sides` sides and sums results. |

### `std.string`

**Imports:** `sys.rt`, `std.assert`

| Function        | Signature                                                 | Description                                                              |
| --------------- | --------------------------------------------------------- | ------------------------------------------------------------------------ |
| `len_s`         | `func(s: string) -> int`                                  | Returns string byte length.                                              |
| `is_empty_s`    | `func(s: string) -> bool`                                 | Returns whether string length is zero.                                   |
| `char_at_s`     | `func(s: string, index: int) -> byte`                     | Returns byte at index.                                                   |
| `eq_s`          | `func(a: string, b: string) -> bool`                      | Compares strings for equality.                                           |
| `cmp_s`         | `func(a: string, b: string) -> int`                       | Compares strings lexicographically (`<0`, `0`, `>0`).                    |
| `concat_s`      | `func(a: string, b: string) -> string`                    | Concatenates strings (equivalent to `+`).                                |
| `slice_s`       | `func(s: string, start: int, end: int) -> string`         | Returns substring `[start, end)`.                                        |
| `byte_to_s`     | `func(b: byte) -> string`                                 | Creates one-character string from a byte value.                          |
| `bytes_to_s`    | `unsafe func(bytes: byte*, len: int) -> string`           | Creates string from byte buffer.                                         |
| `find_s`        | `func(haystack: string, needle: string) -> int`           | Returns first match index or `-1`.                                       |
| `find_last_s`   | `func(haystack: string, needle: string) -> int`           | Returns last match index or `-1` (`len_s(haystack)` for empty needle).   |
| `find_from_s`   | `func(haystack: string, needle: string, pos: int) -> int` | Returns first match index at/after `pos`, or `-1`. Requires `pos >= 0`.  |
| `contains_s`    | `func(haystack: string, needle: string) -> bool`          | Returns whether `needle` occurs in `haystack`.                           |
| `starts_with_s` | `func(s: string, prefix: string) -> bool`                 | Returns whether `s` starts with `prefix`.                                |
| `ends_with_s`   | `func(s: string, suffix: string) -> bool`                 | Returns whether `s` ends with `suffix`.                                  |
| `is_space`      | `func(c: byte) -> bool`                                   | Whitespace check (`' '`, `'\n'`, `'\t'`, `'\r'`).                        |
| `is_digit`      | `func(c: byte) -> bool`                                   | Decimal digit check (`'0'..'9'`).                                        |
| `is_digit_base` | `func(c: byte, base: int) -> bool`                        | Valid digit check for base `2..16`.                                      |
| `is_alpha`      | `func(c: byte) -> bool`                                   | ASCII alphabetic check.                                                  |
| `is_alnum`      | `func(c: byte) -> bool`                                   | ASCII alphanumeric check.                                                |
| `to_digit`      | `func(c: byte) -> int`                                    | Converts decimal ASCII digit byte to integer value.                      |
| `to_digit_base` | `func(c: byte, base: int) -> int?`                        | Converts base `2..16` digit byte to integer value or `null`.             |
| `to_upper`      | `func(c: byte) -> byte`                                   | Uppercases ASCII letter; returns input otherwise.                        |
| `to_lower`      | `func(c: byte) -> byte`                                   | Lowercases ASCII letter; returns input otherwise.                        |
| `trim_s`        | `func(s: string) -> string`                               | Trims leading/trailing ASCII whitespace (`' '`, `'\n'`, `'\t'`, `'\r'`). |

### `std.process`

`spawn(program, options)` starts one direct child. It passes each argument literally, including empty strings, spaces,
quotes and shell metacharacters. A successful `Spawned(child)` owns one cleanup obligation, shared by copies of the
result. `SpawnFailed(error)` carries an `os::OsError`.

Start with `defaults()` and set fields on the returned `SpawnOptions`.

| Field                       | Contract                                                                                  |
| --------------------------- | ----------------------------------------------------------------------------------------- |
| `args`                      | Optional borrowed `std.vector::StringVector*` of arguments after the executable name.     |
| `env`                       | Optional borrowed string vector of `name=value` entries.                                  |
| `replace_env`               | Start with an empty environment when true or the parent environment when false.           |
| `cwd`                       | Optional child working directory. Relative paths start at the parent's working directory. |
| `input`, `output`, `errout` | Independent `Stdio` selections. Each defaults to `Null`.                                  |

Environment names must be nonempty and contain no equals sign. Values may be empty or contain equals signs. The last
entry for a name wins. POSIX names are case-sensitive and Windows names are case-insensitive.

Select `Inherit` for the corresponding open parent standard stream, `UseFile(f)` for a compatible open file, or `Piped`
for a new parent endpoint. On POSIX, a child writing to a closed `Piped` output follows its own `SIGPIPE` disposition.
`UseReader(r)` feeds stdin from an existing pipe. `UseWriter(w)` routes stdout or stderr to an existing pipe and shares
that writer's native settings. On macOS a supplied Dea pipe writer suppresses `SIGPIPE`, so a native child writing after
the last reader closes receives `EPIPE`.

Options borrow their inputs for the duration of `spawn`. NUL inside an argument, path or environment entry fails
validation. POSIX transports native bytes. Windows uses UTF-16 for the image path, CRT-quoted arguments and environment
block and requires valid UTF-8 input. L1 programs using UCRT read startup arguments as UTF-8. Only selected child
standard streams cross the spawn boundary. The caller retains its original file or pipe owners. A file route shares the
open file's cursor.

`pid(child)` returns a `long` process identifier. For `Piped`, `stdin(child)` borrows a parent-side `PipeWriter*`, and
`stdout(child)` and `stderr(child)` borrow parent-side `PipeReader*` values. Other routes return `null`. Close the stdin
writer to send EOF. Read piped output while the child can still make progress. Waiting first can deadlock if a child
fills a pipe. For independent binary captures of arbitrary size, route stdout and stderr to two `std.temp` files, wait,
rewind and read each file.

`wait(child)` blocks and `try_wait(child)` polls. Both return `Finished(Exited(code))` for an ordinary exit,
`Finished(Signaled(signal))` for POSIX signal termination, or `WaitFailed(error)`. A poll also returns `Running`. Both
replay the first observed terminal status. Windows reports its unsigned 32-bit exit code widened to `long`.
`terminate(child)` sends SIGTERM on POSIX and `kill(child)` sends SIGKILL. Both call `TerminateProcess` with code 1 on
Windows. Success acknowledges the request. Call `wait` to observe completion. A child already observed to have exited
returns `InvalidHandle` on either request.

Consume a successful result exactly once with `free_spawn_result(result)`. It closes owned pipe ends, waits, reaps the
direct child and releases its wrapper. This operation can block. Its return value reports the final wait outcome. Call
`pipe::close` before cleanup to inspect an endpoint's close result. A failed spawn owns nothing and cleanup returns its
original error. Serialize operations on a process owner and leave reaping to that owner. POSIX spawn returns
`Unsupported` when SIGCHLD is ignored or automatic reaping is enabled with `SA_NOCLDWAIT`. Keep children waitable until
cleanup.

`find_executable(name)` returns an `fs::PathResult`. An explicit path bypasses search. A bare name searches the parent
`PATH` in order, even when the child replaces its environment. Empty components select the current directory, relative
components start there, and an unset `PATH` yields `NotFound`. POSIX checks execute access to a regular file using the
effective credentials of the launching process. Windows follows file links, checks execute access and recognizes App
Execution Aliases. It appends `.exe` to a suffixless name and accepts explicit `.exe` or `.com` case-insensitively.
Shell scripts requiring a Windows command interpreter must be launched by explicitly selecting that interpreter. Search
continues past missing or inaccessible candidates, retaining a permission failure if no candidate succeeds. Other
inspection errors propagate. The selected absolute spelling preserves the final alias and becomes the child's first
argument before applying `cwd`.

`current_executable()` queries the host image path through `/proc/self/exe`, `_NSGetExecutablePath` or
`GetModuleFileNameW`. The host may return a different alias or spelling from the original invocation. Unavailable image
information returns a captured error. A returned path can be renamed, replaced or deleted before a later launch.

### `std.pipe`

`create()` returns `CreatedPipe(reader, writer)` or `PipeFailed(error)`. Each successful endpoint has its own cleanup
obligation. `read_some` and `read_exact` take a `PipeReader*`, a pre-sized `std.bytes::ByteBuffer*`, a start and a
count. `write_some` and `write_all` take a `PipeWriter*` and the same buffer range. The operations reuse the byte
counts, bounds checks and partial-progress results from `std.file`. Reads report EOF after the last writer closes and
all buffered bytes have been consumed. A write with no readers returns `BrokenPipe`. If the last reader closes during a
Linux write, `write_some` reports any bytes already accepted. POSIX pipe writes preserve the caller's signal
disposition.

`close(Reader(r))` and `close(Writer(w))` retire only the selected endpoint and replay its first close outcome.
`free_end(Reader(r))` and `free_end(Writer(w))` consume the independent owners returned by `create()`, including
already-closed ones. Endpoints borrowed from a spawned process support `close` and are freed by process cleanup.

### `std.system`

**Imports:** `sys.rt`

| Function  | Signature                           | Description                                                         |
| --------- | ----------------------------------- | ------------------------------------------------------------------- |
| `exit`    | `func(code: int) -> void`           | Exits program with status code.                                     |
| `env_get` | `func(var_name: string) -> string?` | Returns environment variable or `null`.                             |
| `argc`    | `func() -> int`                     | Returns command-line argument count.                                |
| `get_pid` | `func() -> int`                     | Returns the current process identifier.                             |
| `argv`    | `func(index: int) -> string`        | Returns command-line argument string at index.                      |
| `abort`   | `func(message: string) -> void`     | Aborts program with message.                                        |
| `errno`   | `func() -> int`                     | Returns runtime error number.                                       |
| `system`  | `func(cmd: string) -> int`          | Executes command in shell and returns normalized child exit status. |

### `std.text`

**Imports:** `std.string`, `std.integer`, `std.assert`, `std.vector`

| Type/Function                                       | Signature                                                                                           | Description                                                                                               |
| --------------------------------------------------- | --------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| `StringBuffer`                                      | `struct StringBuffer { parts: StringVector*; size: int; }`                                          | String-part buffer with cached total size.                                                                |
| `sb_*`                                              | `create/append/append_int/append_byte/to_string/size/free`                                          | String buffer API.                                                                                        |
| `CharBuffer`                                        | `struct CharBuffer { chars: VectorBase*; }`                                                         | Byte-backed buffer for incremental string assembly.                                                       |
| `cb_*`                                              | `create/capacity/size/reserve/append/append_s/append_slice/append_int/reverse/to_string/clear/free` | Char buffer API.                                                                                          |
| `to_upper_s/to_lower_s`                             | case helpers                                                                                        | Convert full string case.                                                                                 |
| `repeat_s/reverse_s`                                | string helpers                                                                                      | Repeat or reverse string content.                                                                         |
| `split_s`                                           | `func(s: string, sep: string) -> StringVector*`                                                     | Splits by non-empty separator and keeps empty tokens. Caller owns result (`sv_free`).                     |
| `lines_s`                                           | `func(s: string) -> StringVector*`                                                                  | Splits on `\n`, strips trailing `\r` per line. Caller owns result (`sv_free`).                            |
| `join_s`                                            | `func(parts: StringVector*, sep: string) -> string`                                                 | Joins vector elements with separator.                                                                     |
| `replace_s`                                         | `func(s: string, old: string, replacement: string) -> string`                                       | Replaces all non-overlapping matches of non-empty `old` with `replacement`.                               |
| `int_to_string_base`                                | `func(value: int, base: int) -> string`                                                             | Base conversion for signed ints (`2..16`).                                                                |
| `int_to_string/int_to_hex_string/int_to_bin_string` | format helpers                                                                                      | Decimal, hex, and binary formatting helpers.                                                              |
| `bool_to_string/string_to_bool`                     | `func(bool) -> string`, `func(string) -> bool?`                                                     | Converts booleans to `"true"`/`"false"` and parses strict lowercase boolean text.                         |
| `byte_to_string/byte_to_string_base`                | `func(byte) -> string`, `func(byte, base: int) -> string`                                           | Numeric byte formatting (decimal or base `2..16`).                                                        |
| `uint_to_string/uint_to_string_base`                | `func(uint) -> string`, `func(uint, base: int) -> string`                                           | Numeric uint formatting (decimal or base `2..16`).                                                        |
| `long_to_string/long_to_string_base`                | `func(long) -> string`, `func(long, base: int) -> string`                                           | Numeric long formatting (decimal or base `2..16`).                                                        |
| `ulong_to_string/ulong_to_string_base`              | `func(ulong) -> string`, `func(ulong, base: int) -> string`                                         | Numeric ulong formatting (decimal or base `2..16`).                                                       |
| `string_to_int`                                     | `func(s: string) -> int?`                                                                           | Parses decimal signed integer text; returns `null` on invalid input or 32-bit overflow/underflow.         |
| `string_to_int_base`                                | `func(s: string, base: int) -> int?`                                                                | Parses signed integer text in base `2..16`; returns `null` on invalid input or 32-bit overflow/underflow. |
| `string_to_byte/string_to_byte_base`                | `func(s: string) -> byte?`, `func(s: string, base: int) -> byte?`                                   | Parses numeric byte text; returns `null` on invalid input or out-of-range values (`0..255`).              |
| `string_to_uint/string_to_uint_base`                | `func(s: string) -> uint?`, `func(s: string, base: int) -> uint?`                                   | Parses unsigned integer text; rejects negative or out-of-range values.                                    |
| `string_to_long/string_to_long_base`                | `func(s: string) -> long?`, `func(s: string, base: int) -> long?`                                   | Parses signed 64-bit integer text; returns `null` on invalid input or overflow/underflow.                 |
| `string_to_ulong/string_to_ulong_base`              | `func(s: string) -> ulong?`, `func(s: string, base: int) -> ulong?`                                 | Parses unsigned 64-bit integer text; rejects negative or out-of-range values.                             |

### `std.time`

**Imports:** `sys.rt`, `sys.time`, `std.integer`, `std.os`

| Type/Function                            | Signature                                                                                                                                                                   | Description                                                                                 |
| ---------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| `WallTime`                               | `struct WallTime { sec: long; nsec: int; }`                                                                                                                                 | Signed Unix seconds with a normalized nanosecond fraction.                                  |
| `MonotonicTime`                          | `struct MonotonicTime { sec: long; nsec: int; }`                                                                                                                            | Nonnegative monotonic seconds and normalized nanoseconds.                                   |
| `Duration`                               | `struct Duration { sec: long; nsec: int; }`                                                                                                                                 | Nonnegative seconds and `0 <= nsec < 1000000000`.                                           |
| `DateTime`                               | `struct DateTime { year: int; month: int; day: int; hour: int; minute: int; second: int; nanosecond: int; weekday: int; yearday: int; utc_offset_sec: int; is_dst: bool; }` | Calendar breakdown, offset, and DST.                                                        |
| `CivilDate`                              | `struct CivilDate { year: int; month: int; day: int; weekday: int; yearday: int; }`                                                                                         | Calendar range remains narrower than the timestamp range.                                   |
| `wall_now`                               | `func() -> WallTime?`                                                                                                                                                       | Captures wall time; `null` on failure.                                                      |
| `monotonic_supported`                    | `func() -> bool`                                                                                                                                                            | Reports monotonic-clock capability.                                                         |
| `monotonic_now`                          | `func() -> MonotonicTime?`                                                                                                                                                  | Captures monotonic time; `null` on unsupported clock or failure.                            |
| `monotonic_diff`                         | `func(start: MonotonicTime, end: MonotonicTime) -> Duration?`                                                                                                               | Checked difference; `null` for invalid/reversed inputs or overflow.                         |
| `civil_from_unix_days`                   | `func(days: long) -> CivilDate?`                                                                                                                                            | Checked civil conversion; rejects unrepresentable years.                                    |
| `datetime_from_unix_sec`                 | `func(unix_sec: long, nsec: int, utc_offset_sec: int, is_dst: bool) -> DateTime?`                                                                                           | Calendar conversion; offset is recorded metadata.                                           |
| `wall_to_utc_datetime`                   | `func(t: WallTime) -> DateTime?`                                                                                                                                            | Converts signed wall time to UTC.                                                           |
| `wall_to_local_datetime`                 | `func(t: WallTime) -> DateTime?`                                                                                                                                            | Uses host local-time support; `null` for unsupported ranges.                                |
| `utc_now_datetime`, `local_now_datetime` | `func() -> DateTime?`                                                                                                                                                       | Current UTC/local calendar time.                                                            |
| `TimeError`                              | `InvalidValue`, `Overflow`, `UnsupportedClock`, `Host(error: OsError)`                                                                                                      | Library validation/arithmetic failures stay distinct from captured host errors.             |
| `DeadlineResult`                         | `Ready(deadline: MonotonicTime)`, `DeadlineFailed(error: TimeError)`                                                                                                        | Result of `deadline_after`.                                                                 |
| `RemainingResult`                        | `Remaining(duration: Duration)`, `Expired`, `RemainingFailed(error: TimeError)`                                                                                             | Positive remaining duration, expiry, or failure.                                            |
| `SleepResult`                            | `Completed`, `Interrupted(deadline: MonotonicTime, error: OsError)`, `SleepFailed(error: TimeError)`                                                                        | Completion, explicit interruption, or failure.                                              |
| `deadline_after`                         | `func(delay: Duration) -> DeadlineResult`                                                                                                                                   | Validates, samples once, and adds with checked `long` arithmetic. Zero delay still samples. |
| `remaining`                              | `func(deadline: MonotonicTime) -> RemainingResult`                                                                                                                          | Validates and samples once; equal/past deadlines are expired.                               |
| `sleep`                                  | `func(delay: Duration) -> SleepResult`                                                                                                                                      | Zero completes without allocation or host calls; positive delays compute one deadline.      |
| `sleep_until`                            | `func(deadline: MonotonicTime) -> SleepResult`                                                                                                                              | Rechecks one absolute deadline after successful wakes.                                      |

Public values must already be normalized. Negative durations/monotonic seconds and invalid nanoseconds fail explicitly;
arbitrary inputs are not silently normalized. Arithmetic keeps seconds and nanoseconds separate, preserving the full
signed `long` seconds range without flattening it to a nanosecond count. Extreme calendar timestamps return `null`.

Deadlines belong to the current host clock epoch. Do not persist or transfer them across unrelated hosts or boots.
Wall-clock adjustments do not affect deadlines. A host wait interruption returns immediately, carrying the original
deadline and captured `OsError`, even if the deadline simultaneously expires. Resume explicitly with `sleep_until` and
that deadline; retrying the original duration would extend the budget. Sleep expiry is `Completed`; a future process or
network consumer reports its own timeout and retains positive partial progress independently. Native timer cleanup
preserves a primary failure; cleanup failure after an otherwise successful wait returns `SleepFailed(Host(error))`.

Linux uses `CLOCK_MONOTONIC` and absolute `clock_nanosleep` where available; the relative fallback rechecks bounded
chunks. Other POSIX paths use `CLOCK_MONOTONIC` with relative `nanosleep`, capped at one second when suspend accounting
is not established. Windows uses QPC and a private non-inheritable one-shot relative waitable timer, rounded up to
100-nanosecond units and capped at one second per wait. QPC includes suspension while modern Windows relative timers
exclude it; the cap bounds extra countdown after resuming past the deadline to one second plus timer-resolution and
scheduling latency. Linux `CLOCK_MONOTONIC` excludes suspension; suspend inclusion on other hosts follows their selected
monotonic source. No wall-clock fallback, busy wait, hard real-time bound, timer-resolution change, or wake-from-suspend
request is made.

The time ABI changed: rebuild runtime archives, semantic interfaces, and dependent native objects together. L0 time
remains unchanged. See [l1/docs/decisions/0050-wide-time-and-monotonic-deadlines.md][time-width] and
[l1/docs/decisions/0051-explicit-sleep-interruption-and-restart.md][time-sleep].

### `std.types`

Provides a type-erased `Value` enum representing any built-in primitive value (and its optional counterpart), useful for
generic argument or return passing across types of unknown type, plus matching predicates and unwrapping helpers.

The `Value` enum (rendered here in full, since it has 24 variants):

```
enum Value {
    Bool(b: bool);
    Tiny(t: tiny);
    Byte(b: byte);
    Short(sh: short);
    UShort(us: ushort);
    Int(i: int);
    UInt(ui: uint);
    Long(l: long);
    ULong(ul: ulong);
    Float(f: float);
    Double(d: double);
    String(s: string);
    OptBool(b: bool?);
    OptTiny(t: tiny?);
    OptByte(b: byte?);
    OptShort(sh: short?);
    OptUShort(us: ushort?);
    OptInt(i: int?);
    OptUInt(ui: uint?);
    OptLong(l: long?);
    OptULong(ul: ulong?);
    OptFloat(f: float?);
    OptDouble(d: double?);
    OptString(s: string?);
}
```

| Function                                                                                                                                                                                              | Signature                  | Description                                                                                                                                                        |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `is_optional`                                                                                                                                                                                         | `func(v: Value) -> bool`   | Returns whether `v` is an optional variant.                                                                                                                        |
| `is_null`                                                                                                                                                                                             | `func(v: Value) -> bool`   | Returns whether `v` is an optional variant carrying `null`.                                                                                                        |
| `get_opt_value`                                                                                                                                                                                       | `func(v: Value) -> Value?` | Unwraps an optional variant: returns the matching non-optional variant when present, `null` when the optional is null, or `v` unchanged for non-optional variants. |
| `is_bool`                                                                                                                                                                                             | `func(v: Value) -> bool`   | Returns whether `v` is a `Bool` variant.                                                                                                                           |
| `is_tiny`                                                                                                                                                                                             | `func(v: Value) -> bool`   | Returns whether `v` is a `Tiny` variant.                                                                                                                           |
| `is_byte`                                                                                                                                                                                             | `func(v: Value) -> bool`   | Returns whether `v` is a `Byte` variant.                                                                                                                           |
| `is_short`                                                                                                                                                                                            | `func(v: Value) -> bool`   | Returns whether `v` is a `Short` variant.                                                                                                                          |
| `is_ushort`                                                                                                                                                                                           | `func(v: Value) -> bool`   | Returns whether `v` is a `UShort` variant.                                                                                                                         |
| `is_int`                                                                                                                                                                                              | `func(v: Value) -> bool`   | Returns whether `v` is an `Int` variant.                                                                                                                           |
| `is_uint`                                                                                                                                                                                             | `func(v: Value) -> bool`   | Returns whether `v` is a `UInt` variant.                                                                                                                           |
| `is_long`                                                                                                                                                                                             | `func(v: Value) -> bool`   | Returns whether `v` is a `Long` variant.                                                                                                                           |
| `is_ulong`                                                                                                                                                                                            | `func(v: Value) -> bool`   | Returns whether `v` is a `ULong` variant.                                                                                                                          |
| `is_float`                                                                                                                                                                                            | `func(v: Value) -> bool`   | Returns whether `v` is a `Float` variant.                                                                                                                          |
| `is_double`                                                                                                                                                                                           | `func(v: Value) -> bool`   | Returns whether `v` is a `Double` variant.                                                                                                                         |
| `is_string`                                                                                                                                                                                           | `func(v: Value) -> bool`   | Returns whether `v` is a `String` variant.                                                                                                                         |
| `is_opt_bool` / `is_opt_tiny` / `is_opt_byte` / `is_opt_short` / `is_opt_ushort` / `is_opt_int` / `is_opt_uint` / `is_opt_long` / `is_opt_ulong` / `is_opt_float` / `is_opt_double` / `is_opt_string` | `func(v: Value) -> bool`   | Per-type optional-variant predicates.                                                                                                                              |

### `std.unit`

| Type/Function | Signature         | Description                     |
| ------------- | ----------------- | ------------------------------- |
| `Unit`        | `struct Unit {}`  | Unit type.                      |
| `unit`        | `func() -> Unit`  | Returns unit value.             |
| `present`     | `func() -> Unit?` | Returns non-null optional unit. |

### `sys.hash`

Low-level runtime FFI for hashing raw values and pointers. Uses the SipHash-1-3 algorithm. Used by `std.hashmap` and
`std.hashset` for hash calculations. Equal optional scalar values hash identically across the C ABI: inactive payload
bytes and wrapper padding do not contribute. Type tags and optional-state tags are intentional semantic inputs.
Optional-string absence uses a distinct input domain from every present optional-string value, including `""`. Raw-data
hashes require a non-null pointer even for a zero-byte extent, but a zero-byte hash reads no payload. Pointer hashing
rejects null, including an empty optional pointer. Equal semantic values produce equal hashes, and repeated calls are
deterministic within one runtime process. Ordinary 32-bit collisions remain possible and do not imply equality. Exact
runtime hash values are not stable identifiers and must not be persisted or used as compatibility fingerprints; hash
values and accidental collisions are not API guarantees across runtime versions, implementations, keys, or process
executions.

### `sys.os`

Low-level error, entropy, and standard-stream result transport used by `std.os`, `std.entropy`, and `std.io`.
`RtOsError` contains integer `kind` and `domain` fields plus `native_code: long`; `RtIoResult` contains `state: int`,
`count: int`, and `error: RtOsError`. Calls return these records directly with captured data, so callers do not consult
ambient `errno` afterward. Result states distinguish success, EOF, failure, and timeout. Negative raw counts and null
raw buffers with positive counts return `Runtime` / `InvalidInput` with code zero; the public byte-array helpers retain
their asserted range contract.

### `sys.rt`

Low-level runtime FFI for strings, I/O, process/system, time, and errors. Also defines `RtTimeParts`
(`struct RtTimeParts { sec: long; nsec: int; }`) and `RtFileInfo`
(`struct RtFileInfo { exists: bool; is_file: bool; is_dir: bool; size: long?; mtime_sec: long?; mtime_nsec: int?; }`).

### `sys.time`

Scheduling transport reuses `sys.os::RtOsError`. `RtTimeResult` contains `state: int`, `sec: long`, `nsec: int`, and
`error: RtOsError`. States are success (0), invalid value (1), overflow (2), unsupported monotonic clock (3), host
failure (4), and interruption (5). `rt_time_monotonic_result() -> RtTimeResult` returns a validated clock sample;
`rt_time_sleep_until(sec: long, nsec: int) -> RtTimeResult` waits against the supplied absolute deadline. Records are
initialized on every path; successful clock samples carry validated time, and interruptions carry the original deadline.
These transport tags are independent of public enum layout. Deterministic clock/wait injection is private test
infrastructure, with no production environment switch.

### `sys.real`

Low-level runtime FFI for floating-point math helpers. Used by `std.real` for classification, roots,
remainder/decomposition, rounding, and transcendental math.

### `sys.memory`

Low-level raw memory FFI. Misuse can cause undefined behavior.

In checked runtime builds (the default), allocations are tracked with distinct raw, `new`, ARC, static, and foreign
provenance, and pointer accesses are validated. `drop` accepts only `new` allocations; `rt_free` and `rt_realloc` accept
only raw allocations. Dropped and freed owned blocks pass through a bounded quarantine before returning to the C
allocator. AddressSanitizer builds poison retained user payloads until eviction so direct stale C accesses remain
sanitizer-visible. The quarantine limits default to 16 MiB and 4096 records and can be retuned per process through the
`DEA_RT_QUARANTINE_MAX_BYTES` and `DEA_RT_QUARANTINE_MAX_COUNT` environment variables, read once at first tracker use,
or baked into the archives with the `make` variables `L1_RT_QUARANTINE_MAX_BYTES`/`L1_RT_QUARANTINE_MAX_COUNT`. Smaller
retention (including `0`) speeds allocation-heavy code at the cost of a shorter use-after-drop detection window. The
default record limit (4096) is detection-first and right for development; `256` is the suggested setting for
performance-sensitive checked deployments, per the corrected monotonic `make bench-runtime` matrix. Smaller caps
generally reduce allocation-heavy costs, but the magnitude and the value of intermediate settings vary by compiler and
workload, so deployments that need more temporal depth should measure their own 1024-or-higher tradeoff. Record-pool and
tracker-table metadata have different retention: record-pool memory is peak-driven, while table capacity follows the
current live record count with resize hysteresis. Quarantined payload memory is bounded by the byte/count caps, so lower
caps can reduce both the retained live tracker set and freed payload memory. The `l1c --check-basic` flag selects the
prebuilt `libdea_rt_check_basic.a` archive variant and defines `DEA_RT_CHECK_BASIC` in generated C; this keeps
exact-base hash validation, quarantine, generation caches, null checks, double-drop and untracked-drop diagnostics,
exact-base ARC/static string read-only protection, and alignment checks for hash-miss accesses while compiling out the
interior-pointer treap. The `l1c --unchecked` flag selects the prebuilt `libdea_rt_unchecked.a` archive variant and
defines `DEA_RT_UNCHECKED` in generated C, compiling pointer tracking and access validation out; neither mode can be
combined with the trace flags. Basic runtime API argument checks still apply. Externally owned storage can be registered
for checked access through `rt_register_foreign(ptr, bytes, read_only)` and unregistered without freeing through
`rt_unregister_foreign(ptr)`; unchecked mode validates basic arguments but keeps no registration state.

## FFI Inventory (`extern func` / `unsafe extern func`)

All `extern func` and `unsafe extern func` symbols exposed to L1 from `sys.*` modules are listed here. Call an
`unsafe extern func` only inside an `unsafe` block or `unsafe func`. The same rule applies to explicit `as T*` recovery
from `void*`, including raw allocation, array and vector results. Verify the actual storage type, alignment, extent,
lifetime and permitted access before using a recovered pointer.

The portable C runtime subset with L0 contains only explicitly identical signatures and common type representations. L1
owns its compatibility checks against that predecessor baseline. In particular, `rt_time_local_offset_sec` and
`rt_time_local_is_dst` accept `long` seconds in L1 and `int` seconds in L0, so those functions require level-specific C
declarations. Runtime binaries and level-mangled records are not interchangeable.

### Declared in `sys.os` (9)

The normal and traced runtime symbol manifests contain the same direct-error surface.

| Function                 | Signature                                               | Description                                                  |
| ------------------------ | ------------------------------------------------------- | ------------------------------------------------------------ |
| `rt_entropy_fill`        | `unsafe func(buf: void*?, count: int) -> RtIoResult`    | Complete secure fill or failure with a completed prefix.     |
| `rt_os_error_from_errno` | `func(native_code: int) -> RtOsError`                   | Normalizes a saved C runtime/POSIX code.                     |
| `rt_os_error_from_win32` | `func(native_code: long) -> RtOsError`                  | Normalizes a saved Windows native code.                      |
| `rt_os_error_message`    | `func(error: RtOsError) -> string`                      | Renders captured error data into an owned diagnostic string. |
| `rt_stdin_read_result`   | `unsafe func(buf: byte*?, capacity: int) -> RtIoResult` | Returns one direct stdin read result.                        |
| `rt_stdout_write_result` | `unsafe func(buf: byte*?, count: int) -> RtIoResult`    | Returns one direct stdout write result.                      |
| `rt_stderr_write_result` | `unsafe func(buf: byte*?, count: int) -> RtIoResult`    | Returns one direct stderr write result.                      |
| `rt_flush_stdout_result` | `func() -> RtIoResult`                                  | Returns one direct stdout stdio flush result.                |
| `rt_flush_stderr_result` | `func() -> RtIoResult`                                  | Returns one direct stderr stdio flush result.                |

### Declared in `sys.process` (7)

| Functions                               | Native transport                                                                           |
| --------------------------------------- | ------------------------------------------------------------------------------------------ |
| `rt_process_find`, `rt_process_current` | Owned `sys.fs::RtFsPath` with the selected spelling or an error.                           |
| `rt_pipe_create`                        | `RtPipe` with two independently owned native file wrappers.                                |
| `rt_process_spawn`                      | `RtChild` with a native child owner, widened PID, and optional parent-side endpoints.      |
| `rt_process_wait`, `rt_process_free`    | `RtExit` with the observed state and native exit or signal value. Free consumes the owner. |
| `rt_process_signal`                     | `sys.fs::RtFsStatus` after requesting ordinary or forced termination.                      |

### Declared in `sys.rt` (52)

| Function                      | Signature                                         | Description                                                                                                |
| ----------------------------- | ------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| `rt_string_get`               | `func(s: string, index: int) -> byte`             | Returns one byte from a string.                                                                            |
| `rt_string_bytes_ptr`         | `func(s: string) -> byte*`                        | Returns a pointer to runtime-managed string bytes; checked reads are valid, checked writes and drops fail. |
| `rt_strlen`                   | `func(str: string) -> int`                        | Returns string byte length.                                                                                |
| `rt_string_equals`            | `func(a: string, b: string) -> bool`              | Compares strings for equality.                                                                             |
| `rt_string_compare`           | `func(a: string, b: string) -> int`               | Compares strings lexicographically.                                                                        |
| `rt_string_concat`            | `func(a: string, b: string) -> string`            | Concatenates two strings.                                                                                  |
| `rt_string_slice`             | `func(s: string, start: int, end: int) -> string` | Returns a string slice by byte range.                                                                      |
| `rt_string_from_byte_array`   | `unsafe func(bytes: byte*, len: int) -> string`   | Creates a string from raw bytes.                                                                           |
| `rt_string_from_byte`         | `func(b: byte) -> string`                         | Creates a one-byte string.                                                                                 |
| `rt_string_retain`            | `func(s: string) -> void`                         | Increments heap-string refcount.                                                                           |
| `rt_string_release`           | `func(s: string) -> void`                         | Decrements heap-string refcount.                                                                           |
| `rt_read_file_all`            | `func(path: string) -> string?`                   | Reads a nonempty path; returns `null` on failure.                                                          |
| `rt_write_file_all`           | `func(path: string, data: string) -> bool`        | Writes a nonempty path; returns false on write or close failure.                                           |
| `rt_flush_stdout`             | `func() -> void`                                  | Flushes standard output.                                                                                   |
| `rt_flush_stderr`             | `func() -> void`                                  | Flushes standard error.                                                                                    |
| `rt_print`                    | `func(s: string) -> void`                         | Prints a string to stdout.                                                                                 |
| `rt_print_stderr`             | `func(s: string) -> void`                         | Prints a string to stderr.                                                                                 |
| `rt_println`                  | `func() -> void`                                  | Prints a newline to stdout.                                                                                |
| `rt_println_stderr`           | `func() -> void`                                  | Prints a newline to stderr.                                                                                |
| `rt_print_int`                | `func(x: int) -> void`                            | Prints an int to stdout.                                                                                   |
| `rt_print_int_stderr`         | `func(x: int) -> void`                            | Prints an int to stderr.                                                                                   |
| `rt_print_uint`               | `func(x: uint) -> void`                           | Prints a uint to stdout.                                                                                   |
| `rt_print_uint_stderr`        | `func(x: uint) -> void`                           | Prints a uint to stderr.                                                                                   |
| `rt_print_long`               | `func(x: long) -> void`                           | Prints a long to stdout.                                                                                   |
| `rt_print_long_stderr`        | `func(x: long) -> void`                           | Prints a long to stderr.                                                                                   |
| `rt_print_ulong`              | `func(x: ulong) -> void`                          | Prints a ulong to stdout.                                                                                  |
| `rt_print_ulong_stderr`       | `func(x: ulong) -> void`                          | Prints a ulong to stderr.                                                                                  |
| `rt_print_float`              | `func(x: float) -> void`                          | Prints a float to stdout.                                                                                  |
| `rt_print_float_stderr`       | `func(x: float) -> void`                          | Prints a float to stderr.                                                                                  |
| `rt_print_double`             | `func(x: double) -> void`                         | Prints a double to stdout.                                                                                 |
| `rt_print_double_stderr`      | `func(x: double) -> void`                         | Prints a double to stderr.                                                                                 |
| `rt_print_bool`               | `func(x: bool) -> void`                           | Prints a bool to stdout.                                                                                   |
| `rt_print_bool_stderr`        | `func(x: bool) -> void`                           | Prints a bool to stderr.                                                                                   |
| `rt_read_line`                | `func() -> string?`                               | Reads one line from stdin.                                                                                 |
| `rt_read_char`                | `func() -> int`                                   | Reads one byte from stdin.                                                                                 |
| `rt_abort`                    | `func(message: string) -> void`                   | Aborts execution with a message.                                                                           |
| `rt_exit`                     | `func(code: int) -> void`                         | Exits the current process.                                                                                 |
| `rt_srand`                    | `func(seed: int) -> void`                         | Seeds the runtime RNG.                                                                                     |
| `rt_rand`                     | `func(max: int) -> int`                           | Returns a random int below `max`.                                                                          |
| `rt_errno`                    | `func() -> int`                                   | Returns the current errno value.                                                                           |
| `rt_get_env_var`              | `func(name: string) -> string?`                   | Reads an environment variable.                                                                             |
| `rt_get_argc`                 | `func() -> int`                                   | Returns process argument count.                                                                            |
| `rt_get_pid`                  | `func() -> int`                                   | Returns the current process id.                                                                            |
| `rt_get_argv`                 | `func(i: int) -> string`                          | Returns one process argument.                                                                              |
| `rt_time_unix`                | `func(out: RtTimeParts*) -> bool`                 | Captures wall-clock time.                                                                                  |
| `rt_time_monotonic`           | `func(out: RtTimeParts*) -> bool`                 | Captures monotonic time.                                                                                   |
| `rt_time_monotonic_supported` | `func() -> bool`                                  | Reports monotonic-clock availability.                                                                      |
| `rt_time_local_offset_sec`    | `func(unix_sec: long) -> int?`                    | Looks up local UTC offset.                                                                                 |
| `rt_time_local_is_dst`        | `func(unix_sec: long) -> bool?`                   | Looks up local DST state.                                                                                  |
| `rt_system`                   | `func(cmd: string) -> int`                        | Runs a shell command.                                                                                      |
| `rt_file_info`                | `func(path: string) -> RtFileInfo`                | Returns stat-like file metadata.                                                                           |
| `rt_delete_file`              | `func(path: string) -> bool`                      | Deletes a nonempty path; returns false on failure.                                                         |

### Declared in `sys.time` (2)

| Function                   | Signature                                    | Description                                                          |
| -------------------------- | -------------------------------------------- | -------------------------------------------------------------------- |
| `rt_time_monotonic_result` | `func() -> RtTimeResult`                     | Samples the monotonic clock with structured errors.                  |
| `rt_time_sleep_until`      | `func(sec: long, nsec: int) -> RtTimeResult` | Waits for an absolute monotonic deadline with explicit interruption. |

### Declared in `sys.real` (68)

These runtime-backed floating-point bindings are provided in matched `float` (`_f`) and `double` (`_d`) forms.

| Functions                                       | Signatures                                                                                     | Description                                     |
| ----------------------------------------------- | ---------------------------------------------------------------------------------------------- | ----------------------------------------------- |
| `rt_real_get_nan_f` / `rt_real_get_nan_d`       | `func() -> float` / `func() -> double`                                                         | Return quiet NaN values.                        |
| `rt_real_get_inf_f` / `rt_real_get_inf_d`       | `func() -> float` / `func() -> double`                                                         | Return positive infinity values.                |
| `rt_real_is_nan_f` / `rt_real_is_nan_d`         | `func(x: float) -> bool` / `func(x: double) -> bool`                                           | Test whether `x` is NaN.                        |
| `rt_real_is_inf_f` / `rt_real_is_inf_d`         | `func(x: float) -> bool` / `func(x: double) -> bool`                                           | Test whether `x` is infinite.                   |
| `rt_real_is_finite_f` / `rt_real_is_finite_d`   | `func(x: float) -> bool` / `func(x: double) -> bool`                                           | Test whether `x` is finite.                     |
| `rt_real_signbit_f` / `rt_real_signbit_d`       | `func(x: float) -> bool` / `func(x: double) -> bool`                                           | Test the sign bit of `x`.                       |
| `rt_real_abs_f` / `rt_real_abs_d`               | `func(x: float) -> float` / `func(x: double) -> double`                                        | Return the absolute value.                      |
| `rt_real_sqrt_f` / `rt_real_sqrt_d`             | `func(x: float) -> float` / `func(x: double) -> double`                                        | Return the square root.                         |
| `rt_real_cbrt_f` / `rt_real_cbrt_d`             | `func(x: float) -> float` / `func(x: double) -> double`                                        | Return the cube root.                           |
| `rt_real_hypot_f` / `rt_real_hypot_d`           | `func(x: float, y: float) -> float` / `func(x: double, y: double) -> double`                   | Return the Euclidean norm of `x` and `y`.       |
| `rt_real_floor_f` / `rt_real_floor_d`           | `func(x: float) -> float` / `func(x: double) -> double`                                        | Round toward negative infinity.                 |
| `rt_real_ceil_f` / `rt_real_ceil_d`             | `func(x: float) -> float` / `func(x: double) -> double`                                        | Round toward positive infinity.                 |
| `rt_real_trunc_f` / `rt_real_trunc_d`           | `func(x: float) -> float` / `func(x: double) -> double`                                        | Round toward zero.                              |
| `rt_real_round_f` / `rt_real_round_d`           | `func(x: float) -> float` / `func(x: double) -> double`                                        | Round to the nearest integral value.            |
| `rt_real_fmod_f` / `rt_real_fmod_d`             | `func(x: float, y: float) -> float` / `func(x: double, y: double) -> double`                   | Return the truncated-quotient remainder.        |
| `rt_real_remainder_f` / `rt_real_remainder_d`   | `func(x: float, y: float) -> float` / `func(x: double, y: double) -> double`                   | Return the IEEE remainder.                      |
| `rt_real_modf_f` / `rt_real_modf_d`             | `func(x: float, iptr: RtFloatOut*) -> float` / `func(x: double, iptr: RtDoubleOut*) -> double` | Split fractional and integral parts.            |
| `rt_real_frexp_f` / `rt_real_frexp_d`           | `func(x: float, exp: RtIntOut*) -> float` / `func(x: double, exp: RtIntOut*) -> double`        | Split into normalized fraction and exponent.    |
| `rt_real_ldexp_f` / `rt_real_ldexp_d`           | `func(x: float, exp: int) -> float` / `func(x: double, exp: int) -> double`                    | Scale `x` by an integral power of two.          |
| `rt_real_copy_sign_f` / `rt_real_copy_sign_d`   | `func(x: float, y: float) -> float` / `func(x: double, y: double) -> double`                   | Copy the sign of `y` onto `x`.                  |
| `rt_real_next_after_f` / `rt_real_next_after_d` | `func(x: float, y: float) -> float` / `func(x: double, y: double) -> double`                   | Return the next representable value toward `y`. |
| `rt_real_exp_f` / `rt_real_exp_d`               | `func(x: float) -> float` / `func(x: double) -> double`                                        | Return `e` raised to `x`.                       |
| `rt_real_exp2_f` / `rt_real_exp2_d`             | `func(x: float) -> float` / `func(x: double) -> double`                                        | Return 2 raised to `x`.                         |
| `rt_real_log_f` / `rt_real_log_d`               | `func(x: float) -> float` / `func(x: double) -> double`                                        | Return the natural logarithm.                   |
| `rt_real_log10_f` / `rt_real_log10_d`           | `func(x: float) -> float` / `func(x: double) -> double`                                        | Return the base-10 logarithm.                   |
| `rt_real_log2_f` / `rt_real_log2_d`             | `func(x: float) -> float` / `func(x: double) -> double`                                        | Return the base-2 logarithm.                    |
| `rt_real_pow_f` / `rt_real_pow_d`               | `func(x: float, y: float) -> float` / `func(x: double, y: double) -> double`                   | Return `x` raised to `y`.                       |
| `rt_real_sin_f` / `rt_real_sin_d`               | `func(x: float) -> float` / `func(x: double) -> double`                                        | Return the sine.                                |
| `rt_real_cos_f` / `rt_real_cos_d`               | `func(x: float) -> float` / `func(x: double) -> double`                                        | Return the cosine.                              |
| `rt_real_tan_f` / `rt_real_tan_d`               | `func(x: float) -> float` / `func(x: double) -> double`                                        | Return the tangent.                             |
| `rt_real_asin_f` / `rt_real_asin_d`             | `func(x: float) -> float` / `func(x: double) -> double`                                        | Return the arc sine.                            |
| `rt_real_acos_f` / `rt_real_acos_d`             | `func(x: float) -> float` / `func(x: double) -> double`                                        | Return the arc cosine.                          |
| `rt_real_atan_f` / `rt_real_atan_d`             | `func(x: float) -> float` / `func(x: double) -> double`                                        | Return the arc tangent.                         |
| `rt_real_atan2_f` / `rt_real_atan2_d`           | `func(x: float, y: float) -> float` / `func(x: double, y: double) -> double`                   | Return the quadrant-aware arc tangent.          |

### Declared in `sys.memory` (13)

These are unsafe raw-memory primitives. Foreign registration transfers no ownership and never authorizes runtime
release.

| Function                | Signature                                                                | Description                                      |
| ----------------------- | ------------------------------------------------------------------------ | ------------------------------------------------ |
| `rt_alloc`              | `func(bytes: int) -> void*?`                                             | Allocates raw heap memory.                       |
| `rt_calloc`             | `func(count: int, elem_size: int) -> void*?`                             | Allocates zeroed raw memory.                     |
| `rt_realloc`            | `unsafe func(ptr: void*?, new_bytes: int) -> void*?`                     | Resizes raw heap memory.                         |
| `rt_free`               | `unsafe func(ptr: void*?) -> void`                                       | Frees raw heap memory.                           |
| `rt_register_foreign`   | `unsafe func(ptr: void*, bytes: int, read_only: bool) -> void`           | Registers externally owned storage for checks.   |
| `rt_unregister_foreign` | `unsafe func(ptr: void*) -> void`                                        | Invalidates a foreign registration without free. |
| `rt_memcpy`             | `unsafe func(dest: void*, src: void*, bytes: int) -> void*`              | Copies raw bytes.                                |
| `rt_memset`             | `unsafe func(dest: void*, value: int, bytes: int) -> void*`              | Fills raw bytes.                                 |
| `rt_memcmp`             | `unsafe func(a: void*, b: void*, bytes: int) -> int`                     | Compares raw bytes.                              |
| `rt_array_element`      | `unsafe func(array_data: void*, element_size: int, index: int) -> void*` | Computes an element pointer.                     |
| `rt_stdin_read`         | `unsafe func(buf: byte*?, capacity: int) -> int`                         | Reads raw bytes from stdin.                      |
| `rt_stdout_write`       | `unsafe func(buf: byte*?, len: int) -> int`                              | Writes raw bytes to stdout.                      |
| `rt_stderr_write`       | `unsafe func(buf: byte*?, len: int) -> int`                              | Writes raw bytes to stderr.                      |

### Declared in `sys.hash` (11)

These are runtime-backed hash externs declared directly in `sys.hash`.

| Function             | Signature                                    | Description                                               |
| -------------------- | -------------------------------------------- | --------------------------------------------------------- |
| `rt_hash_bool`       | `func(value: bool) -> int`                   | Hashes a bool value.                                      |
| `rt_hash_byte`       | `func(value: byte) -> int`                   | Hashes a byte value.                                      |
| `rt_hash_int`        | `func(value: int) -> int`                    | Hashes an int value.                                      |
| `rt_hash_string`     | `func(value: string) -> int`                 | Hashes a string value.                                    |
| `rt_hash_data`       | `unsafe func(data: void*, size: int) -> int` | Hashes non-null raw byte data.                            |
| `rt_hash_opt_bool`   | `func(opt: bool?) -> int`                    | Hashes a canonical optional bool.                         |
| `rt_hash_opt_byte`   | `func(opt: byte?) -> int`                    | Hashes a canonical optional byte.                         |
| `rt_hash_opt_int`    | `func(opt: int?) -> int`                     | Hashes a canonical optional int.                          |
| `rt_hash_opt_string` | `func(opt: string?) -> int`                  | Hashes contents with optional-presence domain separation. |
| `rt_hash_ptr`        | `func(ptr: void*) -> int`                    | Hashes a non-null raw pointer value.                      |
| `rt_hash_opt_ptr`    | `func(opt: void*?) -> int`                   | Hashes a present optional raw pointer.                    |

### Raw byte range contracts

`std.string::bytes_to_s`, `sys.rt::rt_string_from_byte_array` and `sys.hash::rt_hash_data` require an unsafe context.
For positive counts, supply initialized readable storage for the complete range and keep it valid throughout the call.
Negative lengths retain their existing failures. `rt_hash_data` requires a non-null address even for an empty range. The
marker adds no dynamic extent proof. Bounded buffer/string wrappers establish the preconditions internally.

Rebuild bundled interfaces, prepared modules and dependent objects after these signature changes. The
`std.string::bytes_to_s` Dea symbol changes because its function type includes the unsafe marker. Runtime C extern names
and signatures remain unchanged. Checked slice companions are separate planned work.

[byte-buffer-decision]: ../decisions/0052-owned-dynamic-byte-buffers.md
[filesystem]: filesystem.md
[os-results]: ../decisions/0045-direct-os-errors-and-io-results.md
[temp-adr]: ../decisions/0065-secure-temporary-files-and-directories.md
[time-sleep]: ../decisions/0051-explicit-sleep-interruption-and-restart.md
[time-width]: ../decisions/0050-wide-time-and-monotonic-deadlines.md
[typed-formatting]: ../decisions/0054-typed-string-formatting.md
