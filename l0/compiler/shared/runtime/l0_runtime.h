#ifndef L0_RUNTIME_H
#define L0_RUNTIME_H

/*
 * SPDX-License-Identifier: MIT OR Apache-2.0
 * Copyright (c) 2025-2026 gwz
 */

/**
 * @file l0_runtime.h
 * L0 Runtime Library (K0 - Kernel Layer)
 *
 * Header-only C99 runtime providing:
 * - Memory allocation and deallocation
 * - Whole-file I/O operations
 * - Basic printing to stdout/stderr
 * - Panic mechanism for defined runtime aborts
 * - UB-free integer operations
 * - String type and operations
 * - Optional type support
 * - Random number generation
 * - Wall/monotonic time snapshots and local-time metadata
 * - Support for L0 `new` and `drop` semantics
 * - Environment variable access
 * - Reading from stdin
 * - Errno access
 *
 * Design principles:
 * - All UB and platform quirks are confined to this file
 * - L0 programs use l0_int (int32_t); this layer handles size_t conversion
 * - Portable C99 code, no compiler-specific extensions
 */

#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <stdarg.h>
#include <errno.h>
#include <time.h>
#include <sys/types.h>
#include <sys/stat.h>

/* Keep retained quarantine payloads visible to AddressSanitizer as released
 * storage. The tracker metadata remains accessible; only the user payload is
 * poisoned until eviction hands it back to the C allocator. */
#if defined(__has_feature)
#if __has_feature(address_sanitizer)
#define _RT_HAS_ADDRESS_SANITIZER 1
#endif
#endif
#if defined(__SANITIZE_ADDRESS__)
#define _RT_HAS_ADDRESS_SANITIZER 1
#endif

#if defined(_RT_HAS_ADDRESS_SANITIZER)

/* Poison a released payload for AddressSanitizer. */
void __asan_poison_memory_region(void const volatile *addr, size_t size);

/* Unpoison a payload before returning it to the C allocator. */
void __asan_unpoison_memory_region(void const volatile *addr, size_t size);
#define _RT_ASAN_POISON(addr, size) __asan_poison_memory_region((addr), (size))
#define _RT_ASAN_UNPOISON(addr, size) __asan_unpoison_memory_region((addr), (size))
#else
#define _RT_ASAN_POISON(addr, size) ((void)0)
#define _RT_ASAN_UNPOISON(addr, size) ((void)0)
#endif

#ifndef DEA_RUNTIME_FCLOSE
#define DEA_RUNTIME_FCLOSE fclose
#endif

#ifndef DEA_RUNTIME_FILE_INFO_STAT
#if defined(_WIN32)
#define DEA_RUNTIME_FILE_INFO_STAT _stat64
#else
#define DEA_RUNTIME_FILE_INFO_STAT stat
#endif
#endif

#ifndef DEA_RUNTIME_REMOVE
#define DEA_RUNTIME_REMOVE remove
#endif

#if defined(_WIN32)
#include <process.h>
#else
#include <unistd.h>
#include <sys/wait.h>
#endif

#include "dea_rt.h"
#include "dea_siphash.h"

#ifndef _RT_ALIGNOF
#if defined(__clang__) || (defined(__GNUC__) && !defined(__TINYC__))
#define _RT_ALIGNOF(type) __alignof__(type)
#else
#define _RT_ALIGNOF(type) (sizeof(struct { char _rt_align_c; type _rt_align_v; }) - sizeof(type))
#endif
#endif

#if defined(L0_RT_CHECK_BASIC) && defined(L0_RT_UNCHECKED)
#error "L0_RT_CHECK_BASIC cannot be combined with L0_RT_UNCHECKED"
#endif

/* =========================================================================
 * Compiler-specific builtins and attributes
 * ========================================================================= */

#if defined(__TINYC__) && __TINYC__ >= 928

/* __builtin_unreachable added in mob branch post-0.9.27 */
#   define L0_UNREACHABLE(_s) __builtin_unreachable()
#elif defined(__GNUC__) || defined(__clang__)
#   define L0_UNREACHABLE(_s) __builtin_unreachable()
#else
#   define L0_UNREACHABLE(_s) rt_panic(_s)
#endif

/* =========================================================================
 * Optional tracing support (compile-time toggles)
 * ========================================================================= */

#if defined(L0_TRACE_ARC) || defined(L0_TRACE_MEMORY)
#define _RT_TRACE_STDERR_BUFFER_SIZE (64u * 1024u)

static int _rt_trace_flush_each_event = 1;
static int _rt_trace_output_started = 0;
static char _rt_trace_stderr_buffer[_RT_TRACE_STDERR_BUFFER_SIZE];

/**
 * Flush one completed trace event when the durable policy is active.
 */
static void _rt_trace_event_end(void) {
    _rt_trace_output_started = 1;
    if (_rt_trace_flush_each_event) {
        fflush(stderr);
    }
}

/**
 * Select the process-wide trace flush policy before user initialization.
 */
static void _rt_trace_init(void) {
    const char *policy = getenv("DEA_TRACE_FLUSH");

    if (_rt_trace_output_started) {
        return;
    }
    if (policy != NULL && strcmp(policy, "block") == 0) {
        if (setvbuf(
                stderr,
                _rt_trace_stderr_buffer,
                _IOFBF,
                sizeof(_rt_trace_stderr_buffer)
            ) == 0) {
            _rt_trace_flush_each_event = 0;
        }
    }
}
#endif

#ifdef L0_TRACE_ARC

/**
 * Trace reference counting operations to stderr.
 */
#define _RT_TRACE_ARC(...) \
    do { \
        fprintf(stderr, "[l0][arc] "); \
        fprintf(stderr, __VA_ARGS__); \
        fprintf(stderr, "\n"); \
        _rt_trace_event_end(); \
    } while (0)

/**
 * Trace reference counting operations with location info.
 */
#define _RT_TRACE_ARC_LOC(loc_file, loc_line, ...) \
    do { \
        fprintf(stderr, "[l0][arc] "); \
        fprintf(stderr, __VA_ARGS__); \
        fprintf(stderr, " loc=\"%s\":%d", loc_file, loc_line); \
        fprintf(stderr, "\n"); \
        _rt_trace_event_end(); \
    } while (0)
#else
#define _RT_TRACE_ARC(...) ((void)0)
#define _RT_TRACE_ARC_LOC(loc_file, loc_line, ...) ((void)0)
#endif

#ifdef L0_TRACE_MEMORY

/**
 * Trace memory allocation operations to stderr.
 */
#define _RT_TRACE_MEM(...) \
    do { \
        fprintf(stderr, "[l0][mem] "); \
        fprintf(stderr, __VA_ARGS__); \
        fprintf(stderr, "\n"); \
        _rt_trace_event_end(); \
    } while (0)

/**
 * Trace memory allocation operations with location info.
 */
#define _RT_TRACE_MEM_LOC(loc_file, loc_line, ...) \
    do { \
        fprintf(stderr, "[l0][mem] "); \
        fprintf(stderr, __VA_ARGS__); \
        fprintf(stderr, " loc=\"%s\":%d", loc_file, loc_line); \
        fprintf(stderr, "\n"); \
        _rt_trace_event_end(); \
    } while (0)
#else
#define _RT_TRACE_MEM(...) ((void)0)
#define _RT_TRACE_MEM_LOC(loc_file, loc_line, ...) ((void)0)
#endif

/* =========================================================================
 * Private runtime type helpers
 * ========================================================================= */

/**
 * Sentinel stored in released heap string headers.
 */
static const l0_int _RT_MEM_SENTINEL = 0xF00DB10C;

/**
 * Base structure used to inspect the `has_value` field of optional values.
 */
typedef struct { l0_bool has_value; } _l0_base_opt;

/* =========================================================================
 * Argument handling
 * ========================================================================= */

static int _rt_argc = 0;
static char** _rt_argv = NULL;

/**
 * Initialize command-line arguments.
 *
 * @param argc Number of arguments.
 * @param argv Argument vector.
 */
static void _rt_init_args(int argc, char** argv) {
#if defined(L0_TRACE_ARC) || defined(L0_TRACE_MEMORY)
    _rt_trace_init();
#endif
    _rt_argc = argc;
    _rt_argv = argv;
}

/* =========================================================================
 * Panic mechanism
 * ========================================================================= */

/**
 * Abort the program with a message.
 *
 * @param message The panic message.
 */
static void _rt_panic(const char* message) {
    if (message == NULL) {
        message = "Guru Meditation";
    }
    fflush(stdout);
#if defined(L0_TRACE_ARC) || defined(L0_TRACE_MEMORY)
    fflush(stderr);
#endif
    fprintf(stderr, "Software Failure: %s\n", message);
    fflush(stderr);
    abort();
}

/**
 * Abort the program with a formatted message.
 *
 * @param fmt Format string.
 */
static void _rt_panic_fmt(const char* fmt, ...) {
    va_list args;
    fflush(stdout);
#if defined(L0_TRACE_ARC) || defined(L0_TRACE_MEMORY)
    fflush(stderr);
#endif
    fprintf(stderr, "Software Failure: ");
    va_start(args, fmt);
    vfprintf(stderr, fmt, args);
    va_end(args);
    fprintf(stderr, "\n");
    fflush(stderr);
    abort();
}

/* =========================================================================
 * UB-free integer helpers
 * ========================================================================= */

/**
 * Safe integer division.
 *
 * @param a Dividend.
 * @param b Divisor.
 *
 * @return Quotient.
 */
static l0_int _rt_idiv(l0_int a, l0_int b) {
    if (b == 0) {
        _rt_panic("division by zero");
    }
    if (a == INT32_MIN && b == -1) {
        _rt_panic("division overflow: INT32_MIN / -1");
    }
    return a / b;
}

/**
 * Safe integer modulo.
 *
 * @param a Dividend.
 * @param b Divisor.
 *
 * @return Remainder.
 */
static l0_int _rt_imod(l0_int a, l0_int b) {
    if (b == 0) {
        _rt_panic("modulo by zero");
    }
    if (a == INT32_MIN && b == -1) {
        _rt_panic("modulo overflow: INT32_MIN % -1");
    }
    return a % b;
}

/**
 * Safe integer addition with overflow check.
 *
 * @param a First operand.
 * @param b Second operand.
 *
 * @return Sum.
 */
static l0_int _rt_iadd(l0_int a, l0_int b) {
    if ((b > 0 && a > INT32_MAX - b) || (b < 0 && a < INT32_MIN - b)) {
        _rt_panic("integer addition overflow");
    }
    return a + b;
}

/**
 * Safe integer subtraction with overflow check.
 *
 * @param a First operand.
 * @param b Second operand.
 *
 * @return Difference.
 */
static l0_int _rt_isub(l0_int a, l0_int b) {
    if ((b < 0 && a > INT32_MAX + b) || (b > 0 && a < INT32_MIN + b)) {
        _rt_panic("integer subtraction overflow");
    }
    return a - b;
}

/**
 * Safe integer multiplication with overflow check.
 *
 * @param a First operand.
 * @param b Second operand.
 *
 * @return Product.
 */
static l0_int _rt_imul(l0_int a, l0_int b) {

    /* Zero multiplication always succeeds */
    if (a == 0 || b == 0) {
        return 0;
    }

    /* Special case: -1 * INT32_MIN or INT32_MIN * -1 = 2147483648, which overflows int32_t */
    if ((a == -1 && b == INT32_MIN) || (b == -1 && a == INT32_MIN)) {
        _rt_panic("integer multiplication overflow");
    }

    /* Both operands positive: overflow if a > INT32_MAX / b */
    if (a > 0 && b > 0) {
        if (a > INT32_MAX / b) {
            _rt_panic("integer multiplication overflow");
        }
    }

    /* Both operands negative: result is positive, overflow if a < INT32_MAX / b
     * Note: We already handled the a=-1,b=INT32_MIN case above, so b != INT32_MIN here
     * and INT32_MAX / b is safe */
    else if (a < 0 && b < 0) {
        if (a < INT32_MAX / b) {
            _rt_panic("integer multiplication overflow");
        }
    }

    /* Mixed signs: result is negative or zero */
    else {

        /* We already handled the special cases where b=-1,a=INT32_MIN or a=-1,b=INT32_MIN
         * So all divisions below are safe from overflow */
        if (a > 0) {

            /* a > 0, b < 0: underflow if a > INT32_MIN / b
             * Since b != -1 (handled above), INT32_MIN / b is safe */
            if (b != -1 && a > INT32_MIN / b) {
                _rt_panic("integer multiplication overflow");
            }
        } else {

            /* a < 0, b > 0: underflow if a < INT32_MIN / b */
            if (a < INT32_MIN / b) {
                _rt_panic("integer multiplication overflow");
            }
        }
    }

    return a * b;
}

/**
 * Narrow l0_int to l0_byte with range check.
 *
 * @param value Integer value.
 *
 * @return Byte value.
 */
static l0_byte _rt_narrow_l0_byte(l0_int value) {
    if (value < 0 || value > 255) {
        _rt_panic("int to byte cast overflow");
    }
    return (l0_byte)value;
}

/* =========================================================================
 * UB-free optional type helpers
 * ========================================================================= */

/**
 * Unwrap a pointer, panicking if NULL.
 *
 * @param opt Pointer to unwrap.
 * @param type_name Name of the type for error reporting.
 *
 * @return Unwrapped pointer.
 */
static inline void *_unwrap_ptr(void *opt, const char *type_name) {
    if (opt == NULL) {
        _rt_panic_fmt("unwrap of empty optional: '%s'", type_name);
    }
    return opt;
}

/**
 * Unwrap an optional type structure, panicking if it has no value.
 *
 * @param opt_ptr Pointer to the optional structure.
 * @param type_name Name of the type for error reporting.
 *
 * @return Pointer to the optional structure.
 */
static inline void *_unwrap_opt(void *opt_ptr, const char *type_name) {
    _l0_base_opt *base = (_l0_base_opt*)opt_ptr;
    if (!base->has_value) {
        _rt_panic_fmt("unwrap of empty optional: '%s'", type_name);
    }
    return opt_ptr;
}

/* =========================================================================
 * Runtime pointer access validation: types, configuration, and fast path
 * -------------------------------------------------------------------------
 * Checked builds (the default) validate every generated pointer dereference
 * against the allocation tracker. Define L0_RT_UNCHECKED to compile all
 * pointer access validation and allocation tracking out; generated code is
 * identical in both modes.
 * ========================================================================= */

#ifndef _RT_ALLOC_INIT_CAP
#define _RT_ALLOC_INIT_CAP 256
#endif
#define _RT_ALLOC_LIVE 1
#define _RT_ALLOC_QUARANTINED 2
#define _RT_ALLOC_POOLED 3
#define _RT_MEM_RAW 0
#define _RT_MEM_NEW 1
#define _RT_MEM_ARC 2
#define _RT_MEM_STATIC 3
#define _RT_MEM_FOREIGN 4
#define _RT_ACCESS_READ 0
#define _RT_ACCESS_WRITE 1
#define _RT_ACCESS_UNTRACKED_OK 2
#ifndef _RT_QUARANTINE_MAX_BYTES
#define _RT_QUARANTINE_MAX_BYTES ((size_t)16 * 1024 * 1024)
#endif
#ifndef _RT_QUARANTINE_MAX_COUNT
#define _RT_QUARANTINE_MAX_COUNT ((size_t)4096)
#endif
#ifndef _RT_REC_POOL_CHUNK
#define _RT_REC_POOL_CHUNK 256
#endif

typedef struct _rt_alloc_record _rt_alloc_record;
typedef struct _rt_alloc_record_cold _rt_alloc_record_cold;
typedef struct _rt_ptr_site _rt_ptr_site;

/**
 * Hot allocation fields read by checked pointer cache hits and allocation
 * tracker mutation paths. Records are pool-allocated and never freed, so a
 * stale record pointer held by a call-site cache stays dereferenceable; the
 * generation counter rejects reuse.
 */
struct _rt_alloc_record {
    void *base;
    size_t size;
    uint64_t generation;
#ifdef L0_RT_CHECK_BASIC

    /* Sized from the pointer width so the hot layout matches the treap
     * fields of full checked mode on both 32-bit and 64-bit targets. */
    uint8_t tree_pad[2 * sizeof(_rt_alloc_record *)];
#else
    _rt_alloc_record *tree_left;
    _rt_alloc_record *tree_right;
#endif
    _rt_alloc_record *q_next;
#ifdef L0_RT_CHECK_BASIC
    uint32_t tree_prio_pad;
#else
    uint32_t tree_prio;
#endif
    uint32_t cold_index;
    uint8_t state;
    uint8_t read_only;
    uint8_t mem_kind;
#if UINTPTR_MAX == UINT32_MAX && SIZE_MAX == UINT32_MAX
    uint8_t hot_pad[25];
#else
    uint8_t hot_pad[5];
#endif
};

typedef char _rt_alloc_record_size_check[(sizeof(_rt_alloc_record) == 64) ? 1 : -1];

/**
 * Cold allocation fields used by diagnostics and rare metadata reads.
 */
struct _rt_alloc_record_cold {
    size_t align;

    /* Reserved for a future runtime type-identity initiative. */
    uint32_t type_id;
    int alloc_line;
    int drop_line;
    uint32_t reserved;
    const char *alloc_file;
    const char *drop_file;
};

/**
 * Per-call-site pointer check cache. Generated code declares one static
 * instance per checked access site; a hit validates with one generation
 * compare and one range check, without hashing.
 */
struct _rt_ptr_site {
    _rt_alloc_record *owner;
    uint64_t generation;
};

/* Register one raw runtime-owned allocation for checked pointer operations. */
static void _rt_track_alloc_record(
    void *ptr,
    size_t size,
    size_t align,
    uint32_t type_id,
    const char *loc_file,
    int loc_line
);

/* Reclassify a live tracked raw allocation as storage created by `new`. */
static void _rt_promote_new_alloc(void *ptr);

/* Release one tracked raw allocation. */
static void _rt_release_tracked_alloc(void *ptr, const char *loc_file, int loc_line, const char *op_name);

/* Reallocate tracked raw storage while preserving checked-runtime history. */
static void *_rt_realloc_tracked_alloc(void *ptr, size_t new_size, const char *loc_file, int loc_line);
#ifndef L0_RT_UNCHECKED

/* Validate a pointer access after the call-site cache fast path misses. */
static void *_rt_check_ptr_site_slow(_rt_ptr_site *site, void *ptr, l0_int required_size, l0_int required_align, int access_mode, const char *loc_file, int loc_line);

/* Validate an indexed pointer access before forming the target address. */
static void *_rt_check_index_ptr_site_slow(_rt_ptr_site *site, void *base_ptr, l0_int index, l0_int element_size, l0_int required_align, int access_mode, const char *loc_file, int loc_line);
#endif

/* Validate the allocation base, extent, and alignment before object cleanup. */
static void *_rt_drop_begin_impl(
    void *ptr,
    l0_int required_size,
    l0_int required_align,
    const char *loc_file,
    int loc_line
);

/* Complete object drop by quarantining or freeing its allocation. */
static void _rt_drop_finish_impl(void *ptr, const char *loc_file, int loc_line);

/* Validate a pointer derived from a tracked parent allocation. */
static void *_rt_validate_derived_ptr(void *derived, void *parent_base, l0_int size, l0_int align, const char *loc_file, int loc_line);

/* Lazily register ARC-managed string storage as a read-only tracked record. */
static void _rt_track_arc_bytes(void *ptr, size_t size);

/* Remove ARC allocation metadata without releasing the ARC payload. */
static void _rt_untrack_arc_alloc(void *ptr);

/* Lazily register one static byte span as read-only tracked storage. */
static void _rt_track_static_bytes(const void *ptr, size_t size);

/**
 * Validate one pointer access through a call-site cache.
 *
 * @param site Per-call-site cache slot owned by the generated access site.
 * @param ptr Pointer about to be dereferenced.
 * @param required_size Size in bytes of the access.
 * @param required_align Required alignment, or 0 for no alignment check.
 * @param access_mode `_RT_ACCESS_READ` or `_RT_ACCESS_WRITE`.
 * @param loc_file Source file of the access site.
 * @param loc_line Source line of the access site.
 *
 * @return `ptr` when the access is valid; panics otherwise.
 */
static inline void *_rt_check_ptr_site(_rt_ptr_site *site, void *ptr, l0_int required_size, l0_int required_align, int access_mode, const char *loc_file, int loc_line) {
#ifdef L0_RT_UNCHECKED
    (void)site; (void)required_size; (void)required_align; (void)access_mode; (void)loc_file; (void)loc_line;
    return ptr;
#else
    _rt_alloc_record *owner = site != NULL ? site->owner : NULL;
    if (owner != NULL && owner->generation == site->generation &&
        owner->state == _RT_ALLOC_LIVE && required_size > 0 &&
        required_align >= 0 &&
        (access_mode == _RT_ACCESS_READ || access_mode == _RT_ACCESS_WRITE) &&
        (access_mode != _RT_ACCESS_WRITE || !owner->read_only)) {
        uintptr_t base = (uintptr_t)owner->base;
        uintptr_t addr = (uintptr_t)ptr;
        if (addr >= base) {
            size_t offset = (size_t)(addr - base);
            if (offset <= owner->size && (size_t)required_size <= owner->size - offset &&
                (required_align <= 1 || (addr % (size_t)required_align) == 0)) {
                return ptr;
            }
        }
    }
    return _rt_check_ptr_site_slow(site, ptr, required_size, required_align, access_mode, loc_file, loc_line);
#endif
}

/**
 * Validate and derive one indexed pointer access through a call-site cache.
 *
 * The checked path validates the base pointer and target byte range before
 * forming the target pointer value, avoiding out-of-object C pointer
 * arithmetic in generated code.
 *
 * @param site Per-call-site cache slot owned by the generated access site.
 * @param base_ptr Base pointer expression before indexing.
 * @param index Element index.
 * @param element_size Size in bytes of one indexed element.
 * @param required_align Required target alignment, or 0 for no alignment check.
 * @param access_mode `_RT_ACCESS_READ` or `_RT_ACCESS_WRITE`.
 * @param loc_file Source file of the access site.
 * @param loc_line Source line of the access site.
 *
 * @return Target pointer when the access is valid; panics otherwise.
 */
static inline void *_rt_check_index_ptr_site(
    _rt_ptr_site *site,
    void *base_ptr,
    l0_int index,
    l0_int element_size,
    l0_int required_align,
    int access_mode,
    const char *loc_file,
    int loc_line
) {
#ifdef L0_RT_UNCHECKED
    uint64_t offset = (uint64_t)((int64_t)index * (int64_t)element_size);
    (void)site; (void)required_align; (void)access_mode; (void)loc_file; (void)loc_line;
    return (void *)((uintptr_t)base_ptr + (uintptr_t)offset);
#else
    _rt_alloc_record *owner = site != NULL ? site->owner : NULL;
    int index_mode = access_mode & _RT_ACCESS_WRITE;
    int index_flags = access_mode & ~_RT_ACCESS_WRITE;
    if (owner != NULL && owner->generation == site->generation &&
        owner->state == _RT_ALLOC_LIVE && index >= 0 && element_size > 0 &&
        required_align >= 0 &&
        (index_flags == 0 || index_flags == _RT_ACCESS_UNTRACKED_OK) &&
        (index_mode == _RT_ACCESS_READ || index_mode == _RT_ACCESS_WRITE) &&
        (index_mode != _RT_ACCESS_WRITE || !owner->read_only)) {

        /* `l0_int` is 32-bit, so the 64-bit product of two non-negative
         * operands cannot wrap and the SIZE_MAX comparison is exact. */
        uint64_t offset64 = (uint64_t)index * (uint64_t)element_size;
        if (offset64 <= SIZE_MAX) {
            uintptr_t owner_addr = (uintptr_t)owner->base;
            uintptr_t base_addr = (uintptr_t)base_ptr;
            if (base_addr >= owner_addr) {
                size_t base_offset = (size_t)(base_addr - owner_addr);
                if (base_offset < owner->size) {
                    size_t offset = (size_t)offset64;
                    size_t available = owner->size - base_offset;
                    if (offset <= available && (size_t)element_size <= available - offset) {
                        size_t target_offset = base_offset + offset;
                        if (target_offset <= UINTPTR_MAX - owner_addr) {
                            uintptr_t target_addr = owner_addr + target_offset;
                            if (required_align <= 1 || (target_addr % (size_t)required_align) == 0) {
                                return (void *)target_addr;
                            }
                        }
                    }
                }
            }
        }
    }
    return _rt_check_index_ptr_site_slow(site, base_ptr, index, element_size, required_align, access_mode, loc_file, loc_line);
#endif
}

/**
 * Per-evaluation evidence for a selected location. The tracker keeps record
 * storage stable across eviction. Only the matching live generation may
 * supply the payload address. An untracked base carries no such guarantee.
 */
typedef struct {
    _rt_alloc_record *owner;
    union {
        uint64_t generation;
        uintptr_t untracked_base;
    } key;
    uintptr_t offset;
} _rt_pending_access;

/**
 * Check that a previously observed allocation still exists before using its payload.
 *
 * @param access Active evaluation, independent of mutable call-site caches.
 * @param file Source file of the access.
 * @param line Source line of the access.
 */
static inline void _rt_confirm_access(const _rt_pending_access *access, const char *file, int line) {
#ifndef L0_RT_UNCHECKED
    const _rt_alloc_record *owner = access->owner;
    if (owner && (owner->state != _RT_ALLOC_LIVE || owner->generation != access->key.generation)) {
        _rt_panic_fmt("runtime error: assignment backing changed\n  accessed at: %s:%d", file, line);
    }
#else
    (void)access; (void)file; (void)line;
#endif
}

/**
 * Snapshot a successful lookup without weakening evidence from an enclosing projection.
 *
 * @param access Active evaluation updated in place.
 * @param site Cache immediately after checking the base.
 * @param base Original base for a possible late lookup on an untracked miss.
 */
static inline void _rt_save_access(_rt_pending_access *access, const _rt_ptr_site *site, const void *base) {
#ifndef L0_RT_UNCHECKED
    if (!access->owner) {
        access->owner = site->owner;
        if (site->owner) access->key.generation = site->generation;
        else access->key.untracked_base = (uintptr_t)base;
    }
#else
    (void)access; (void)site; (void)base;
#endif
}

/**
 * Validate a pointer and preserve its allocation identity across later effects.
 *
 * @param access Evidence local to this evaluation.
 * @param site Non-null cache for this source site.
 * @param ptr Pointer being projected.
 * @param size Required byte extent.
 * @param align Required alignment.
 * @param mode Access mode.
 * @param file Source file of the access.
 * @param line Source line of the access.
 * @return Validated pointer or the unchecked input.
 */
static inline void *_rt_capture_ptr_site(_rt_pending_access *access, _rt_ptr_site *site,
        void *ptr, l0_int size, l0_int align, int mode, const char *file, int line) {
    void *result = _rt_check_ptr_site(site, ptr, size, align, mode, file, line);
    _rt_save_access(access, site, ptr);
    return result;
}

/**
 * Check an indexed access and preserve any known enclosing allocation.
 *
 * @param access Evidence local to this evaluation.
 * @param site Non-null cache for this source site.
 * @param base Captured slice data or raw pointer.
 * @param index Checked element offset.
 * @param size Byte extent of each element.
 * @param align Required alignment.
 * @param mode Read or write with optional untracked backing.
 * @param file Source file of the access.
 * @param line Source line of the access.
 * @return Validated address of the element.
 */
static inline void *_rt_capture_index_ptr_site(_rt_pending_access *access, _rt_ptr_site *site,
        void *base, l0_int index, l0_int size, l0_int align, int mode, const char *file, int line) {
    void *result = _rt_check_index_ptr_site(site, base, index, size, align, mode, file, line);
    _rt_save_access(access, site, base);
    return result;
}

/**
 * Select the final slot before the right-hand side, without reading its contents.
 *
 * @param access Evidence accumulated along the selected projection.
 * @param slot Validated slot in live storage.
 * @param width Size of the selected value.
 * @param file Source file of the assignment.
 * @param line Source line of the assignment.
 */
static inline void _rt_select_slot(_rt_pending_access *access, void *slot, size_t width, const char *file, int line) {
#ifndef L0_RT_UNCHECKED
    const _rt_alloc_record *owner = access->owner;
    if (owner) {
        _rt_confirm_access(access, file, line);
        uintptr_t offset = (uintptr_t)slot - (uintptr_t)owner->base;
        if (offset > owner->size || width > owner->size - offset || owner->read_only) {
            _rt_panic_fmt("runtime error: invalid assignment slot\n  accessed at: %s:%d", file, line);
        }
        access->offset = offset;
        return;
    }
#else
    (void)width; (void)file; (void)line;
#endif
    access->offset = (uintptr_t)slot;
}

/**
 * Revalidate the selected slot before reading, releasing or replacing its current contents.
 *
 * @param access Evidence saved before evaluating the right-hand side.
 * @param width Size of the stored value in bytes.
 * @param align Alignment required by the stored type.
 * @param file Source file of the assignment.
 * @param line Source line of the assignment.
 * @return Address derived from the same live allocation or caller-managed storage.
 */
static inline void *_rt_resume_slot(const _rt_pending_access *access, l0_int width, l0_int align,
        const char *file, int line) {
#ifndef L0_RT_UNCHECKED
    _rt_confirm_access(access, file, line);
    const _rt_alloc_record *owner = access->owner;
    uintptr_t offset = access->offset;
    if (!owner && access->key.untracked_base) {

        /* A registration may have appeared during evaluation. Check the original
         * base as well as a projected slot that could itself be an exact base. */
        _rt_ptr_site site = {0};
        void *base = (void *)access->key.untracked_base;
        (void)_rt_check_index_ptr_site(&site, base, 0, 1, 1, _RT_ACCESS_WRITE | _RT_ACCESS_UNTRACKED_OK, file, line);
        if (!site.owner) {
            return _rt_check_index_ptr_site(NULL, (void *)offset, 0, width, align,
                    _RT_ACCESS_WRITE | _RT_ACCESS_UNTRACKED_OK, file, line);
        }
        owner = site.owner;
        offset -= (uintptr_t)owner->base;
    }
    if (owner) {
        if (owner->read_only || offset > owner->size || (size_t)width > owner->size - offset ||
            offset > UINTPTR_MAX - (uintptr_t)owner->base ||
            (align > 1 && ((uintptr_t)owner->base + offset) % (size_t)align != 0)) {
            _rt_panic_fmt("runtime error: invalid assignment slot\n  accessed at: %s:%d", file, line);
        }
        return (unsigned char *)owner->base + offset;
    }
#else
    (void)width; (void)align; (void)file; (void)line;
#endif
    return (void *)access->offset;
}

/* =========================================================================
 * String construction and operations
 * ========================================================================= */

/**
 * Create an L0 string from a constant C string.
 *
 * Returns a string with len=0 if c_str is NULL.
 *
 * Note: Does NOT allocate or copy - just wraps the existing C string.
 * Use only for string literals or static const data.
 *
 * @param c_str Constant C string.
 *
 * @return L0 string.
 */
static l0_string _rt_l0_string_from_const_literal(const char *c_str) {
    l0_string s;
    if (c_str == NULL) {
        return L0_STRING_EMPTY;
    } else {
        size_t len = strlen(c_str);
        if (len > INT32_MAX) {
            _rt_panic("_rt_l0_string_from_const_literal: string too long for l0_int");
        }
        s.kind = L0_STRING_K_STATIC;
        s.data.s_str.len = (l0_int)len;
        s.data.s_str.bytes = c_str;
    }
    return s;
}

/**
 * Initialize a heap-allocated L0_string in the given memory.
 *
 * Character data (bytes[]) is uninitialized; caller must fill it in.
 * Length is assumed to be already validated by the caller.
 * Size of mem MUST be at least sizeof(_l0_h_string) + s_len + 1.
 *
 * The returned string is of kind L0_STRING_K_HEAP and
 * its data is null-terminated in advance.
 *
 * @param mem Allocated memory block.
 * @param s_len Length of the string.
 *
 * @return Initialized L0 string.
 */
static l0_string _rt_init_heap_string(void *mem, l0_int s_len) {
    l0_string s;
    _l0_h_string *hs = (_l0_h_string *)mem;

    /* reference counted */
    hs->refcount = 1;
    hs->len = (l0_int)s_len;

    /* null-terminate */
    hs->bytes[s_len] = '\0';

    s.kind = L0_STRING_K_HEAP;
    s.data.h_str = hs;
    return s;
}

#ifdef L0_TRACE_MEMORY

/**
 * Allocate a new reference counted L0_string of the given length.
 *
 * Character data (bytes[]) is uninitialized; caller must fill it in.
 * Panics on allocation failure or negative length.
 * Size of allocated memory is: string header + len + 1 for null terminator.
 *
 * The returned string is of kind L0_STRING_K_HEAP and
 * its data is null-terminated in advance.
 *
 * @param len Length of the string.
 * @param _loc_file Source filename captured by the trace-enabled call site.
 * @param _loc_line Source line captured by the trace-enabled call site.
 *
 * @return Allocated L0 string.
 */
static l0_string _rt_alloc_string_impl(l0_int len, const char *_loc_file, int _loc_line) {
    if (len < 0) {
        _rt_panic("_rt_alloc_string: negative length");
    }
    void *mem = malloc(sizeof(_l0_h_string) + len + 1);
    if (mem == NULL) {
        _rt_panic("_rt_alloc_string: out of memory");
    }
    l0_string s = _rt_init_heap_string(mem, len);
    _RT_TRACE_MEM_LOC(_loc_file, _loc_line, "op=alloc_string len=%d ptr=%p", (int)len, (void*)s.data.h_str);
    return s;
}
#define _rt_alloc_string(len) _rt_alloc_string_impl((len), __FILE__, __LINE__)
#else

/**
 * Allocate a new reference counted L0_string of the given length.
 *
 * Character data (bytes[]) is uninitialized; caller must fill it in.
 * Panics on allocation failure or negative length.
 * Size of allocated memory is: string header + len + 1 for null terminator.
 *
 * The returned string is of kind L0_STRING_K_HEAP and
 * its data is null-terminated in advance.
 *
 * @param len Length of the string.
 *
 * @return Allocated L0 string.
 */
static l0_string _rt_alloc_string(l0_int len) {
    if (len < 0) {
        _rt_panic("_rt_alloc_string: negative length");
    }
    void *mem = malloc(sizeof(_l0_h_string) + len + 1);
    if (mem == NULL) {
        _rt_panic("_rt_alloc_string: out of memory");
    }
    l0_string s = _rt_init_heap_string(mem, len);
    _RT_TRACE_MEM("op=alloc_string len=%d ptr=%p", (int)len, (void*)s.data.h_str);
    return s;
}
#endif

#if defined(L0_TRACE_ARC) || defined(L0_TRACE_MEMORY)

/**
 * Free a string's allocated data, if applicable.
 *
 * If reference counted, decrements reference count and frees when it reaches zero.
 *
 * @param str L0 string to free.
 * @param _loc_file Source filename captured by the trace-enabled call site.
 * @param _loc_line Source line captured by the trace-enabled call site.
 */
static void _rt_free_string_impl(l0_string str, const char *_loc_file, int _loc_line) {
    if (str.kind == L0_STRING_K_STATIC) {

        /* Static string: do nothing */
        _RT_TRACE_ARC_LOC(_loc_file, _loc_line, "op=release kind=static ptr=%p rc_before=-1 rc_after=-1 action=noop", (void*)str.data.s_str.bytes);
        return;
    }
    _l0_h_string *hs = str.data.h_str;
    if (hs == NULL) {
        _RT_TRACE_ARC_LOC(_loc_file, _loc_line, "op=release kind=heap ptr=%p rc_before=-1 rc_after=-1 action=panic-null-ptr", (void*)hs);
        _RT_TRACE_MEM_LOC(_loc_file, _loc_line, "op=free_string ptr=%p action=panic-null-ptr", (void*)hs);
        _rt_panic("_rt_free_string: null heap string pointer");
    }
    l0_int rc_before = hs->refcount;
    if (rc_before > 0 && rc_before < INT32_MAX) {

        /* Reference counted string */
        hs->refcount--;
        if (hs->refcount == 0) {
            _RT_TRACE_ARC_LOC(
                _loc_file, _loc_line,
                "op=release kind=heap ptr=%p rc_before=%d rc_after=0 action=free",
                (void*)hs, (int)rc_before
            );
            _RT_TRACE_MEM_LOC(_loc_file, _loc_line, "op=free_string ptr=%p action=free", (void*)hs);

            /* prevent double free */
            hs->refcount = _RT_MEM_SENTINEL;
            _rt_untrack_arc_alloc((void*)hs->bytes);
            free((void*)hs);
        } else {
            _RT_TRACE_ARC_LOC(
                _loc_file, _loc_line,
                "op=release kind=heap ptr=%p rc_before=%d rc_after=%d action=keep",
                (void*)hs, (int)rc_before, (int)hs->refcount
            );
            _RT_TRACE_MEM_LOC(_loc_file, _loc_line, "op=free_string ptr=%p action=decrement-only", (void*)hs);
        }
        return;
    }
    if (rc_before == INT32_MAX) {

        /* Non-reference counted string: do nothing */
        _RT_TRACE_ARC_LOC(
            _loc_file, _loc_line,
            "op=release kind=heap ptr=%p rc_before=%d rc_after=%d action=noop-nonref",
            (void*)hs, (int)rc_before, (int)rc_before
        );
        _RT_TRACE_MEM_LOC(_loc_file, _loc_line, "op=free_string ptr=%p action=noop-nonref", (void*)hs);
        return;
    }
    if (rc_before == _RT_MEM_SENTINEL) {
        _RT_TRACE_ARC_LOC(
            _loc_file, _loc_line,
            "op=release kind=heap ptr=%p rc_before=%d rc_after=%d action=panic-double-free",
            (void*)hs, (int)rc_before, (int)rc_before
        );
        _RT_TRACE_MEM_LOC(_loc_file, _loc_line, "op=free_string ptr=%p action=panic-double-free", (void*)hs);
        _rt_panic("_rt_free_string: double free detected");
    }
    _RT_TRACE_ARC_LOC(
        _loc_file, _loc_line,
        "op=release kind=heap ptr=%p rc_before=%d rc_after=%d action=panic-invalid-state",
        (void*)hs, (int)rc_before, (int)rc_before
    );
    _RT_TRACE_MEM_LOC(_loc_file, _loc_line, "op=free_string ptr=%p action=panic-invalid-state", (void*)hs);
    _rt_panic_fmt("_rt_free_string: invalid string refcount state: %d", (int)hs->refcount);
}
#define _rt_free_string(str) _rt_free_string_impl((str), __FILE__, __LINE__)
#else

/**
 * Free a string's allocated data, if applicable.
 *
 * If reference counted, decrements reference count and frees when it reaches zero.
 *
 * @param str L0 string to free.
 */
static void _rt_free_string(l0_string str) {
    if (str.kind == L0_STRING_K_STATIC) {

        /* Static string: do nothing */
        _RT_TRACE_ARC("op=release kind=static ptr=%p rc_before=-1 rc_after=-1 action=noop", (void*)str.data.s_str.bytes);
        return;
    }
    _l0_h_string *hs = str.data.h_str;
    if (hs == NULL) {
        _RT_TRACE_ARC("op=release kind=heap ptr=%p rc_before=-1 rc_after=-1 action=panic-null-ptr", (void*)hs);
        _RT_TRACE_MEM("op=free_string ptr=%p action=panic-null-ptr", (void*)hs);
        _rt_panic("_rt_free_string: null heap string pointer");
    }
    l0_int rc_before = hs->refcount;
    if (rc_before > 0 && rc_before < INT32_MAX) {

        /* Reference counted string */
        hs->refcount--;
        if (hs->refcount == 0) {
            _RT_TRACE_ARC(
                "op=release kind=heap ptr=%p rc_before=%d rc_after=0 action=free",
                (void*)hs, (int)rc_before
            );
            _RT_TRACE_MEM("op=free_string ptr=%p action=free", (void*)hs);

            /* prevent double free */
            hs->refcount = _RT_MEM_SENTINEL;
            _rt_untrack_arc_alloc((void*)hs->bytes);
            free((void*)hs);
        } else {
            _RT_TRACE_ARC(
                "op=release kind=heap ptr=%p rc_before=%d rc_after=%d action=keep",
                (void*)hs, (int)rc_before, (int)hs->refcount
            );
            _RT_TRACE_MEM("op=free_string ptr=%p action=decrement-only", (void*)hs);
        }
        return;
    }
    if (rc_before == INT32_MAX) {

        /* Non-reference counted string: do nothing */
        _RT_TRACE_ARC(
            "op=release kind=heap ptr=%p rc_before=%d rc_after=%d action=noop-nonref",
            (void*)hs, (int)rc_before, (int)rc_before
        );
        _RT_TRACE_MEM("op=free_string ptr=%p action=noop-nonref", (void*)hs);
        return;
    }
    if (rc_before == _RT_MEM_SENTINEL) {
        _RT_TRACE_ARC(
            "op=release kind=heap ptr=%p rc_before=%d rc_after=%d action=panic-double-free",
            (void*)hs, (int)rc_before, (int)rc_before
        );
        _RT_TRACE_MEM("op=free_string ptr=%p action=panic-double-free", (void*)hs);
        _rt_panic("_rt_free_string: double free detected");
    }
    _RT_TRACE_ARC(
        "op=release kind=heap ptr=%p rc_before=%d rc_after=%d action=panic-invalid-state",
        (void*)hs, (int)rc_before, (int)rc_before
    );
    _RT_TRACE_MEM("op=free_string ptr=%p action=panic-invalid-state", (void*)hs);
    _rt_panic_fmt("_rt_free_string: invalid string refcount state: %d", (int)hs->refcount);
}
#endif

/**
 * Reallocate a heap string to a new length.
 *
 * @param s Current L0 string.
 * @param new_len New length.
 *
 * @return Updated L0 string.
 */
static l0_string _rt_realloc_string(l0_string s, l0_int new_len) {
    if (new_len < 0) {
        _rt_panic("_rt_realloc_string: negative length");
    }
    if (new_len == 0) {
        _rt_free_string(s);
        return L0_STRING_EMPTY;
    }
    if (s.kind == L0_STRING_K_STATIC && s.data.s_str.len == 0) {

        /* Reallocating empty static string: allocate new heap string */
        return _rt_alloc_string(new_len);
    }
    if (s.kind != L0_STRING_K_HEAP || s.data.h_str == NULL) {
        _RT_TRACE_MEM("op=realloc_string old_ptr=%p new_len=%d action=panic-invalid-string", (void*)s.data.h_str, (int)new_len);
        _rt_panic("_rt_realloc_string: string is not heap-allocated");
    }

    /* Use volatile to prevent the compiler from tracking the pointer across realloc
       and complaining about use-after-free when tracing the old pointer value. */
    volatile uintptr_t old_ptr_addr = (uintptr_t)s.data.h_str;
    size_t new_size = sizeof(_l0_h_string) + new_len + 1;
    _rt_untrack_arc_alloc(s.data.h_str->bytes);
    void *new_mem = realloc((void*)old_ptr_addr, new_size);
    if (new_mem == NULL) {
        _RT_TRACE_MEM("op=realloc_string old_ptr=%p new_len=%d action=panic-oom", (void*)old_ptr_addr, (int)new_len);
        _rt_panic("_rt_realloc_string: out of memory");
    }
    _l0_h_string *new_hs = (_l0_h_string *)new_mem;
    new_hs->len = new_len;

    /* null-terminate */
    new_hs->bytes[new_len] = '\0';
    s.data.h_str = new_hs;
    _RT_TRACE_MEM(
        "op=realloc_string old_ptr=%p new_ptr=%p new_len=%d action=ok",
        (void*)old_ptr_addr, (void*)new_hs, (int)new_len
    );
    return s;
}

/**
 * Create a new reference counted L0_string from a null-terminated C string.
 *
 * Allocates new memory and copies data.
 *
 * @param c_str Null-terminated C string.
 *
 * @return L0 string.
 */
static l0_string _rt_new_l0_string(const char *c_str) {
    if (c_str == NULL) {
        return L0_STRING_EMPTY;
    }
    size_t len = strlen(c_str);
    if ((uint64_t)len > INT32_MAX) {
        _rt_panic("_rt_new_l0_string: string too long for l0_int");
    }
    l0_string s = _rt_alloc_string((l0_int)len);
    _l0_h_string *hs = s.data.h_str;
    memcpy(hs->bytes, c_str, len + 1);

    return s;
}

/**
 * Gets the null-terminated C string underlying an L0 string.
 *
 * or NULL if not available, e.g. for static empty strings.
 * Useful when interfacing with C APIs that require null-terminated strings.
 *
 * Note: This is an internal helper, not exposed to L0 code.
 *
 * @param s L0 string.
 *
 * @return Pointer to character data.
 */
static char *_rt_string_bytes(l0_string s) {
    switch (s.kind) {
        case L0_STRING_K_STATIC:
            return (char*)s.data.s_str.bytes;
        case L0_STRING_K_HEAP:
            if (s.data.h_str != NULL) {
                return s.data.h_str->bytes;
            }

            /* fallthrough */
        default:
            _rt_panic_fmt("_rt_string_bytes: invalid string kind: %d or null data", (int)s.kind);

            /* Unreachable */
            return NULL;
    }
}

/* =========================================================================
 * User string operations
 * ========================================================================= */

/**
 * Return the length of a string in bytes.
 *
 * L0 signature: `extern func rt_strlen(str: string) -> int;`
 *
 * @param str L0 string.
 *
 * @return Length in bytes.
 */
l0_int rt_strlen(l0_string str) {
    switch(str.kind) {
    case L0_STRING_K_STATIC:
        return str.data.s_str.len;
    case L0_STRING_K_HEAP:
        if (str.data.h_str == NULL) {
            _rt_panic("rt_strlen: string data is null");

            /* Unreachable */
            return 0;
        }
        return str.data.h_str->len;
    default:
        _rt_panic_fmt("rt_strlen: invalid string kind: %d", (int)str.kind);

        /* Unreachable */
        return 0;
    }
}

/**
 * Return the byte at a string index.
 *
 * Returns the character at the given index, or panics if out of bounds.
 *
 * L0 signature: `extern func rt_string_get(s: string, index: int) -> byte;`
 *
 * @param a L0 string.
 * @param index Index.
 *
 * @return Byte value.
 */
l0_byte rt_string_get(l0_string a, l0_int index) {
    l0_int a_len = rt_strlen(a);
    if (index < 0 || index >= a_len) {
        _rt_panic_fmt("rt_string_get: index %d out of bounds for string of length %d",
                      (int)index, (int)a_len);
    }
    char *a_data = _rt_string_bytes(a);
    if (a_data == NULL) {
        _rt_panic("rt_string_get: string data is null");
    }
    return (l0_byte)a_data[index];
}

/**
 * Return a pointer to the raw byte data of a string.
 *
 * L0 signature: `extern func rt_string_bytes_ptr(s: string) -> byte*;`
 *
 * Heap and static string storage is registered with the pointer access
 * tracker lazily here, at first raw-byte exposure, so the returned pointer
 * stays dereferenceable by checked generated code while strings that never
 * hand out raw bytes stay out of the tracker. Both are runtime-managed:
 * passing the returned pointer to `drop` or `rt_free` is a runtime error.
 *
 * The returned storage is runtime-managed and read-only to checked generated
 * L0 code. It must not be passed to `drop` or `rt_free`.
 *
 * @param s L0 string.
 *
 * @return Pointer to the first byte.
 */
l0_byte *rt_string_bytes_ptr(l0_string s) {
    char *bytes = _rt_string_bytes(s);
    if (s.kind == L0_STRING_K_STATIC && bytes != NULL) {
        _rt_track_static_bytes(bytes, (size_t)s.data.s_str.len + 1);
    } else if (s.kind == L0_STRING_K_HEAP && s.data.h_str != NULL) {
        _l0_h_string *hs = s.data.h_str;
        _rt_track_arc_bytes((void*)hs->bytes, (size_t)hs->len + 1);
    }
    return (l0_byte*)bytes;
}

/**
 * Return whether two strings contain equal bytes.
 *
 * L0 signature: `extern func rt_string_equals(a: string, b: string) -> bool;`
 *
 * @param a First string.
 * @param b Second string.
 *
 * @return 1 if equal, 0 otherwise.
 */
l0_bool rt_string_equals(l0_string a, l0_string b) {
    l0_int a_len = rt_strlen(a);
    l0_int b_len = rt_strlen(b);
    if (a_len != b_len) {
        return 0;
    }
    if (a_len == 0) {

        /* Both empty */
        return 1;
    }
    char *a_data = _rt_string_bytes(a);
    char *b_data = _rt_string_bytes(b);
    if (a_data == NULL || b_data == NULL) {
        _rt_panic("rt_string_equals: invalid state - string data is null");
    }
    return memcmp(a_data, b_data, (size_t)a_len) == 0 ? 1 : 0;
}

/**
 * Compare two strings lexicographically by byte value.
 *
 * Returns 0 if equal, <0 if a < b, >0 if a > b.
 *
 * L0 signature: `extern func rt_string_compare(a: string, b: string) -> int;`
 *
 * @param a First string.
 * @param b Second string.
 *
 * @return Comparison result.
 */
l0_int rt_string_compare(l0_string a, l0_string b) {
    l0_int a_len = rt_strlen(a);
    l0_int b_len = rt_strlen(b);

    l0_int min_len = a_len;
    if (b_len < min_len) {
        min_len = b_len;
    }

    if (min_len > 0) {
        char *a_data = _rt_string_bytes(a);
        char *b_data = _rt_string_bytes(b);
        if (a_data == NULL || b_data == NULL) {
            _rt_panic("rt_string_compare: string data is null");
        }

        int result = memcmp(a_data, b_data, (size_t)min_len);
        if (result < 0) {
            return -1;
        }
        if (result > 0) {
            return 1;
        }
    }

    if (a_len < b_len) {
        return -1;
    }
    if (a_len > b_len) {
        return 1;
    }
    return 0;
}

#ifdef L0_TRACE_MEMORY

/**
 * Concatenate two strings.
 *
 * Returns the byte concatenation of a and b.
 *
 * The inputs remain borrowed. The result is owned and must be released with rt_string_release;
 * an empty result uses static storage. Length overflow and allocation failure panic.
 *
 * L0 signature: `extern func rt_string_concat(a: string, b: string) -> string;`
 *
 * @param a First string.
 * @param b Second string.
 * @param _loc_file Source filename captured by the trace-enabled call site.
 * @param _loc_line Source line captured by the trace-enabled call site.
 *
 * @return Concatenated string.
 */
static l0_string _rt_string_concat_impl(l0_string a, l0_string b, const char *_loc_file, int _loc_line) {
    l0_int a_len = rt_strlen(a);
    l0_int b_len = rt_strlen(b);

    /* Check for overflow in total length */
    if (a_len > INT32_MAX - b_len) {
        _rt_panic("rt_string_concat: combined length too large for l0_int");
    }

    l0_int total_len = a_len + b_len;

    if (total_len == 0) {
        return L0_STRING_EMPTY;
    }

    /* result string */
    l0_string s = _rt_alloc_string_impl(total_len, _loc_file, _loc_line);
    char *s_data = _rt_string_bytes(s);
    char *a_data = _rt_string_bytes(a);
    char *b_data = _rt_string_bytes(b);
    if (s_data == NULL) {
        _rt_panic("rt_string_concat: result string data is null");
    }
    if (a_data != NULL && a_len > 0) {
        memcpy(s_data, a_data, (size_t)a_len);
    }
    if (b_data != NULL && b_len > 0) {
        memcpy(s_data + a_len, b_data, (size_t)b_len);
    }

    /* null-terminate */
    s_data[total_len] = '\0';
    return s;
}

/**
 * Concatenate two strings.
 *
 * Returns the byte concatenation of a and b.
 *
 * The inputs remain borrowed. The result is owned and must be released with rt_string_release;
 * an empty result uses static storage. Length overflow and allocation failure panic.
 *
 * L0 signature: `extern func rt_string_concat(a: string, b: string) -> string;`
 *
 * @param a First string.
 * @param b Second string.
 *
 * @return Concatenated string.
 */
l0_string (rt_string_concat)(l0_string a, l0_string b) {
    return _rt_string_concat_impl(a, b, "<runtime>", 0);
}
#define rt_string_concat(a, b) _rt_string_concat_impl((a), (b), __FILE__, __LINE__)
#else

/**
 * Concatenate two strings.
 *
 * Returns the byte concatenation of a and b.
 *
 * The inputs remain borrowed. The result is owned and must be released with rt_string_release;
 * an empty result uses static storage. Length overflow and allocation failure panic.
 *
 * L0 signature: `extern func rt_string_concat(a: string, b: string) -> string;`
 *
 * @param a First string.
 * @param b Second string.
 *
 * @return Concatenated string.
 */
l0_string rt_string_concat(l0_string a, l0_string b) {
    l0_int a_len = rt_strlen(a);
    l0_int b_len = rt_strlen(b);

    /* Check for overflow in total length */
    if (a_len > INT32_MAX - b_len) {
        _rt_panic("rt_string_concat: combined length too large for l0_int");
    }

    l0_int total_len = a_len + b_len;

    if (total_len == 0) {
        return L0_STRING_EMPTY;
    }

    /* result string */
    l0_string s = _rt_alloc_string(total_len);
    char *s_data = _rt_string_bytes(s);
    char *a_data = _rt_string_bytes(a);
    char *b_data = _rt_string_bytes(b);
    if (s_data == NULL) {
        _rt_panic("rt_string_concat: result string data is null");
    }
    if (a_data != NULL && a_len > 0) {
        memcpy(s_data, a_data, (size_t)a_len);
    }
    if (b_data != NULL && b_len > 0) {
        memcpy(s_data + a_len, b_data, (size_t)b_len);
    }

    /* null-terminate */
    s_data[total_len] = '\0';
    return s;
}
#endif

/**
 * Return a byte slice of a string.
 *
 * Panics if start/end are out of bounds or start > end.
 *
 * The source remains borrowed. Release the result with rt_string_release; an empty slice uses
 * static storage. Allocation failure panics.
 *
 * L0 signature: `extern func rt_string_slice(s: string, start: int, end: int) -> string;`
 *
 * @param s Source string.
 * @param start Start index.
 * @param end End index.
 *
 * @return Slice string.
 */
l0_string rt_string_slice(l0_string s, l0_int start, l0_int end) {
    l0_int s_len = rt_strlen(s);
    if (start < 0 || start > s_len) {
        _rt_panic_fmt("rt_string_slice: start %d out of bounds for string of length %d",
                     (int)start, (int)s_len);
    }
    if (end < start || end > s_len) {
        _rt_panic_fmt("rt_string_slice: end %d invalid for start %d, string length %d",
                     (int)end, (int)start, (int)s_len);
    }

    l0_int slice_len = end - start;

    if (slice_len == 0) {
        return L0_STRING_EMPTY;
    }

    l0_string result = _rt_alloc_string(slice_len);
    char *s_data = _rt_string_bytes(s);
    char *d_data = _rt_string_bytes(result);
    memcpy(d_data, s_data + start, (size_t)slice_len);
    d_data[slice_len] = '\0';

    return result;
}

/**
 * Create a string from one byte.
 *
 * Allocates a new heap string of length 1.
 *
 * The byte is copied into owned storage. Release the result with rt_string_release. Allocation
 * failure panics.
 *
 * L0 signature: `extern func rt_string_from_byte(b: byte) -> string;`
 *
 * @param b Character.
 *
 * @return L0 string.
 */
l0_string rt_string_from_byte(l0_byte b) {
    l0_string s = _rt_alloc_string(1);
    char *s_data = _rt_string_bytes(s);
    s_data[0] = (char)b;

    /* null-terminate */
    s_data[1] = '\0';
    return s;
}

/**
 * Create a string from a byte array.
 *
 * Allocates a new heap string of the given length and copies data.
 * The array does not need to be a null-terminated C string: all bytes are copied and a null
 * terminator is added for C interoperability.
 * Panics if len is negative.
 *
 * The input bytes remain borrowed. Release the result with rt_string_release. Allocation failure
 * panics; even a zero length produces an owned heap string.
 *
 * L0 signature: `extern func rt_string_from_byte_array(bytes: byte*, len: int) -> string;`
 *
 * @param bytes Pointer to bytes.
 * @param len Length.
 *
 * @return L0 string.
 */
l0_string rt_string_from_byte_array(l0_byte* bytes, l0_int len) {
    if (len < 0) {
        _rt_panic("rt_string_from_byte_array: negative length");
    }
    l0_string s = _rt_alloc_string(len);
    char *s_data = _rt_string_bytes(s);
    memcpy(s_data, bytes, (size_t)len);
    return s;
}

#ifdef L0_TRACE_ARC

/**
 * Increment the reference count of a heap string.
 *
 * Panics if the string is heap-allocated but has an invalid refcount state (e.g. double free
 * detected).
 *
 * L0 signature: `extern func rt_string_retain(s: string) -> void;`
 *
 * This is a no-op for static or non-reference-counted strings.
 *
 * @param s L0 string.
 * @param _loc_file Source filename captured by the trace-enabled call site.
 * @param _loc_line Source line captured by the trace-enabled call site.
 */
static void _rt_string_retain_impl(l0_string s, const char *_loc_file, int _loc_line) {
    if (s.kind == L0_STRING_K_STATIC) {
        _RT_TRACE_ARC("op=retain kind=static ptr=%p rc_before=-1 rc_after=-1 action=noop loc=\"%s\":%d", (void*)s.data.s_str.bytes, _loc_file, _loc_line);

        /* Static strings are not reference counted */
        return;
    }
    _l0_h_string *hs = s.data.h_str;
    if (hs == NULL) {
        _RT_TRACE_ARC("op=retain kind=heap ptr=%p rc_before=-1 rc_after=-1 action=panic-null-ptr loc=\"%s\":%d", (void*)hs, _loc_file, _loc_line);
        _rt_panic("rt_string_retain: null heap string pointer");
    }
    l0_int rc_before = hs->refcount;
    if (rc_before == _RT_MEM_SENTINEL) {
        _RT_TRACE_ARC(
            "op=retain kind=heap ptr=%p rc_before=%d rc_after=%d action=panic-use-after-free loc=\"%s\":%d",
            (void*)hs, (int)rc_before, (int)rc_before, _loc_file, _loc_line
        );
        _rt_panic("rt_string_retain: use after free");
    }
    if (rc_before > 0 && rc_before < INT32_MAX - 1) {
        hs->refcount++;
        _RT_TRACE_ARC(
            "op=retain kind=heap ptr=%p rc_before=%d rc_after=%d action=retain loc=\"%s\":%d",
            (void*)hs, (int)rc_before, (int)hs->refcount, _loc_file, _loc_line
        );
    } else if (rc_before == INT32_MAX - 1) {
        _RT_TRACE_ARC(
            "op=retain kind=heap ptr=%p rc_before=%d rc_after=%d action=panic-overflow loc=\"%s\":%d",
            (void*)hs, (int)rc_before, (int)rc_before, _loc_file, _loc_line
        );
        _rt_panic_fmt("rt_string_retain: invalid refcount state: %d", (int)hs->refcount);
    } else if (hs->refcount == INT32_MAX) {

        /* Non-refcounted heap string: no-op */
        _RT_TRACE_ARC(
            "op=retain kind=heap ptr=%p rc_before=%d rc_after=%d action=noop-nonref loc=\"%s\":%d",
            (void*)hs, (int)rc_before, (int)rc_before, _loc_file, _loc_line
        );
    } else {
        _RT_TRACE_ARC(
            "op=retain kind=heap ptr=%p rc_before=%d rc_after=%d action=panic-invalid-state loc=\"%s\":%d",
            (void*)hs, (int)rc_before, (int)rc_before, _loc_file, _loc_line
        );
        _rt_panic_fmt("rt_string_retain: invalid refcount state: %d", (int)hs->refcount);
    }
}

/**
 * Increment the reference count of a heap string.
 *
 * Panics if the string is heap-allocated but has an invalid refcount state (e.g. double free
 * detected).
 *
 * L0 signature: `extern func rt_string_retain(s: string) -> void;`
 *
 * This is a no-op for static or non-reference-counted strings.
 *
 * @param s L0 string.
 */
void (rt_string_retain)(l0_string s) {
    _rt_string_retain_impl(s, "<runtime>", 0);
}
#define rt_string_retain(s) _rt_string_retain_impl((s), __FILE__, __LINE__)
#else

/**
 * Increment the reference count of a heap string.
 *
 * Panics if the string is heap-allocated but has an invalid refcount state (e.g. double free
 * detected).
 *
 * L0 signature: `extern func rt_string_retain(s: string) -> void;`
 *
 * This is a no-op for static or non-reference-counted strings.
 *
 * @param s L0 string.
 */
void rt_string_retain(l0_string s) {
    if (s.kind == L0_STRING_K_STATIC) {
        _RT_TRACE_ARC("op=retain kind=static ptr=%p rc_before=-1 rc_after=-1 action=noop", (void*)s.data.s_str.bytes);

        /* Static strings are not reference counted */
        return;
    }
    _l0_h_string *hs = s.data.h_str;
    if (hs == NULL) {
        _RT_TRACE_ARC("op=retain kind=heap ptr=%p rc_before=-1 rc_after=-1 action=panic-null-ptr", (void*)hs);
        _rt_panic("rt_string_retain: null heap string pointer");
    }
    l0_int rc_before = hs->refcount;
    if (rc_before == _RT_MEM_SENTINEL) {
        _RT_TRACE_ARC(
            "op=retain kind=heap ptr=%p rc_before=%d rc_after=%d action=panic-use-after-free",
            (void*)hs, (int)rc_before, (int)rc_before
        );
        _rt_panic("rt_string_retain: use after free");
    }
    if (rc_before > 0 && rc_before < INT32_MAX - 1) {
        hs->refcount++;
        _RT_TRACE_ARC(
            "op=retain kind=heap ptr=%p rc_before=%d rc_after=%d action=retain",
            (void*)hs, (int)rc_before, (int)hs->refcount
        );
    } else if (rc_before == INT32_MAX - 1) {
        _RT_TRACE_ARC(
            "op=retain kind=heap ptr=%p rc_before=%d rc_after=%d action=panic-overflow",
            (void*)hs, (int)rc_before, (int)rc_before
        );
        _rt_panic_fmt("rt_string_retain: invalid refcount state: %d", (int)hs->refcount);
    } else if (hs->refcount == INT32_MAX) {

        /* Non-refcounted heap string: no-op */
        _RT_TRACE_ARC(
            "op=retain kind=heap ptr=%p rc_before=%d rc_after=%d action=noop-nonref",
            (void*)hs, (int)rc_before, (int)rc_before
        );
    } else {
        _RT_TRACE_ARC(
            "op=retain kind=heap ptr=%p rc_before=%d rc_after=%d action=panic-invalid-state",
            (void*)hs, (int)rc_before, (int)rc_before
        );
        _rt_panic_fmt("rt_string_retain: invalid refcount state: %d", (int)hs->refcount);
    }
}
#endif

#ifdef L0_TRACE_ARC

/**
 * Decrement the reference count of a heap string and free it at zero.
 *
 * Releasing the last reference invalidates all borrowed views of that heap string. Invalid heap
 * state panics.
 *
 * L0 signature: `extern func rt_string_release(s: string) -> void;`
 *
 * This is a no-op for static or non-reference-counted strings.
 *
 * @param s L0 string.
 * @param _loc_file Source filename captured by the trace-enabled call site.
 * @param _loc_line Source line captured by the trace-enabled call site.
 */
static void _rt_string_release_impl(l0_string s, const char *_loc_file, int _loc_line) {
    _rt_free_string_impl(s, _loc_file, _loc_line);
}

/**
 * Decrement the reference count of a heap string and free it at zero.
 *
 * Releasing the last reference invalidates all borrowed views of that heap string. Invalid heap
 * state panics.
 *
 * L0 signature: `extern func rt_string_release(s: string) -> void;`
 *
 * This is a no-op for static or non-reference-counted strings.
 *
 * @param s L0 string.
 */
void (rt_string_release)(l0_string s) {
    _rt_string_release_impl(s, "<runtime>", 0);
}
#define rt_string_release(s) _rt_string_release_impl((s), __FILE__, __LINE__)
#else

/**
 * Decrement the reference count of a heap string and free it at zero.
 *
 * Releasing the last reference invalidates all borrowed views of that heap string. Invalid heap
 * state panics.
 *
 * L0 signature: `extern func rt_string_release(s: string) -> void;`
 *
 * This is a no-op for static or non-reference-counted strings.
 *
 * @param s L0 string.
 */
void rt_string_release(l0_string s) {
    _rt_free_string(s);
}
#endif

/* =========================================================================
 * System interaction and environment
 * ========================================================================= */

/**
 * Execute a system command and return its normalized status.
 *
 * Returns the command exit code, `128 + signal` when terminated by a signal,
 * or a negative value on error launching the shell.
 *
 * L0 signature: `extern func rt_system(cmd: string) -> int;`
 *
 * @param cmd Command string.
 *
 * @return Normalized status.
 */
l0_int rt_system(l0_string cmd) {
    char *c = _rt_string_bytes(cmd);
#if defined(L0_TRACE_ARC) || defined(L0_TRACE_MEMORY)
    fflush(stderr);
#endif
    int status = system(c);
#if defined(_WIN32)
    return (l0_int)status;
#else
    if (status < 0) {
        return (l0_int)status;
    }
    if (WIFEXITED(status)) {
        return (l0_int)WEXITSTATUS(status);
    }
    if (WIFSIGNALED(status)) {
        return (l0_int)(128 + WTERMSIG(status));
    }
    return (l0_int)status;
#endif
}

/**
 * Return the value of an environment variable.
 *
 * Returns null (empty optional) if the variable is not set.
 *
 * A present result owns a copied heap string that must be released with rt_string_release.
 * Allocation failure panics.
 *
 * L0 signature: `extern func rt_get_env_var(name: string) -> string?;`
 *
 * @param name Variable name.
 *
 * @return Optional string value.
 */
l0_opt_string rt_get_env_var(l0_string name) {
    if (rt_strlen(name) == 0) {
        return L0_OPT_STRING_NULL;
    }

    /* Get the underlying null-terminated char[] */
    char *c_name = _rt_string_bytes(name);
    if (c_name == NULL) {
        return L0_OPT_STRING_NULL;
    }

    /* Get environment variable */
    char *c_value = getenv(c_name);

    if (c_value == NULL) {
        return L0_OPT_STRING_NULL;
    }

    /* Convert value to L0 string*? */
    l0_string result = _rt_new_l0_string(c_value);
    return (l0_opt_string){ .has_value = 1, .value = result };
}

/**
 * Return the number of process arguments.
 *
 * L0 signature: `extern func rt_get_argc() -> int;`
 *
 * @return Argument count.
 */
l0_int rt_get_argc(void) {
    return (l0_int)_rt_argc;
}

/**
 * Convert a native process identifier into `l0_int`.
 *
 * @param value Native process identifier.
 * @param out Output location.
 *
 * @return 1 when `value` fits in `l0_int`, otherwise 0.
 */
static l0_bool _rt_pid_to_l0_int(intmax_t value, l0_int *out) {
    if (value < 0 || value > INT32_MAX) {
        return 0;
    }
    *out = (l0_int)value;
    return 1;
}

/**
 * Return the current process identifier.
 *
 * L0 signature: `extern func rt_get_pid() -> int;`
 *
 * Panics if the native process identifier does not fit in l0_int.
 *
 * @return Process identifier.
 */
l0_int rt_get_pid(void) {
    l0_int out = 0;
#if defined(_WIN32)
    if (!_rt_pid_to_l0_int((intmax_t)_getpid(), &out)) {
        _rt_panic("rt_get_pid: process identifier does not fit in l0_int");
    }
#else
    if (!_rt_pid_to_l0_int((intmax_t)getpid(), &out)) {
        _rt_panic("rt_get_pid: process identifier does not fit in l0_int");
    }
#endif
    return out;
}

/**
 * Return one process argument.
 *
 * Panics if index is out of bounds.
 *
 * The returned view borrows process argument storage and requires no deallocation.
 *
 * L0 signature: `extern func rt_get_argv(i: int) -> string;`
 *
 * @param i Index.
 *
 * @return Argument string.
 */
l0_string rt_get_argv(l0_int i) {
    if (i < 0 || i >= _rt_argc) {
        _rt_panic_fmt("rt_get_argv: index %d out of bounds (argc=%d)", (int)i, _rt_argc);
    }
    return _rt_l0_string_from_const_literal(_rt_argv[i]);
}

/* =========================================================================
 * Time APIs
 * ========================================================================= */

/**
 * Internal helper to convert time_t to l0_int seconds.
 *
 * @param value Native timestamp seconds.
 * @param out Destination written only when the value fits.
 *
 * @return Nonzero on successful conversion; zero when outside the L0 range.
 */
static l0_bool _rt_time_to_l0_int_sec(time_t value, l0_int *out) {
    long long sec = (long long)value;
    if (sec < INT32_MIN || sec > INT32_MAX) {
        return 0;
    }
    *out = (l0_int)sec;
    return 1;
}

/**
 * Internal helper to convert long to l0_int nanoseconds.
 *
 * @param value Native fraction, required to be in [0, 1000000000).
 * @param out Destination written only for a valid fraction.
 *
 * @return Nonzero when the fraction is valid.
 */
static l0_bool _rt_time_to_l0_int_nsec(long value, l0_int *out) {
    long long nsec = (long long)value;
    if (nsec < 0 || nsec > 999999999LL) {
        return 0;
    }
    *out = (l0_int)nsec;
    return 1;
}

/**
 * Internal helper to write time parts to struct.
 *
 * @param out Caller-owned destination; null is rejected.
 * @param sec Whole seconds.
 * @param nsec Nanosecond fraction.
 *
 * @return Nonzero after writing both fields, or zero for a null destination.
 */
static l0_bool _rt_time_write_parts(struct l0_sys_rt_RtTimeParts *out, l0_int sec, l0_int nsec) {
    if (out == NULL) {
        _rt_panic("_rt_time_write_parts: out-parameter is null");
    }
    out->sec = sec;
    out->nsec = nsec;
    return 1;
}

/**
 * Capture current Unix wall time.
 *
 * L0 signature: `extern func rt_time_unix(out: RtTimeParts*) -> bool;`
 *
 * @param out Pointer to RtTimeParts.
 *
 * @return 1 on success, 0 on failure.
 */
l0_bool rt_time_unix(struct l0_sys_rt_RtTimeParts *out) {
    if (out == NULL) {
        _rt_panic("rt_time_unix: out-parameter is null");
    }

#if defined(CLOCK_REALTIME)
    struct timespec ts;
    if (clock_gettime(CLOCK_REALTIME, &ts) == 0) {
        l0_int sec = 0;
        l0_int nsec = 0;
        if (!_rt_time_to_l0_int_sec(ts.tv_sec, &sec)) {
            return 0;
        }
        if (!_rt_time_to_l0_int_nsec(ts.tv_nsec, &nsec)) {
            return 0;
        }
        return _rt_time_write_parts(out, sec, nsec);
    }
#endif

    time_t now = time(NULL);
    if (now == (time_t)-1) {
        return 0;
    }

    l0_int sec = 0;
    if (!_rt_time_to_l0_int_sec(now, &sec)) {
        return 0;
    }
    return _rt_time_write_parts(out, sec, 0);
}

/**
 * Capture current monotonic time.
 *
 * L0 signature: `extern func rt_time_monotonic(out: RtTimeParts*) -> bool;`
 *
 * @param out Pointer to RtTimeParts.
 *
 * @return 1 on success, 0 on failure.
 */
l0_bool rt_time_monotonic(struct l0_sys_rt_RtTimeParts *out) {
    if (out == NULL) {
        _rt_panic("rt_time_monotonic: out-parameter is null");
    }

#if defined(CLOCK_MONOTONIC)
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) {
        return 0;
    }

    l0_int sec = 0;
    l0_int nsec = 0;
    if (!_rt_time_to_l0_int_sec(ts.tv_sec, &sec)) {
        return 0;
    }
    if (!_rt_time_to_l0_int_nsec(ts.tv_nsec, &nsec)) {
        return 0;
    }
    return _rt_time_write_parts(out, sec, nsec);
#else
    (void)out;
    return 0;
#endif
}

/**
 * Return whether the runtime supports a monotonic clock.
 *
 * L0 signature: `extern func rt_time_monotonic_supported() -> bool;`
 *
 * @return 1 if supported, 0 otherwise.
 */
l0_bool rt_time_monotonic_supported(void) {
#if defined(CLOCK_MONOTONIC)
    return 1;
#else
    return 0;
#endif
}

/**
 * Return the local UTC offset for a Unix timestamp.
 *
 * Computes the offset by comparing `gmtime` and `localtime` breakdowns
 * directly, avoiding `mktime` which rejects pre-epoch values on some platforms.
 *
 * L0 signature: `extern func rt_time_local_offset_sec(unix_sec: int) -> int?;`
 *
 * @param unix_sec Unix timestamp.
 *
 * @return Optional integer offset.
 */
l0_opt_int rt_time_local_offset_sec(l0_int unix_sec) {
    time_t t = (time_t)unix_sec;
    if ((l0_int)t != unix_sec) {
        return (l0_opt_int){ .has_value = 0 };
    }

    struct tm *utc_ptr = gmtime(&t);
    if (utc_ptr == NULL) {
        return (l0_opt_int){ .has_value = 0 };
    }
    struct tm utc_tm = *utc_ptr;

    struct tm *local_ptr = localtime(&t);
    if (local_ptr == NULL) {
        return (l0_opt_int){ .has_value = 0 };
    }
    struct tm local_tm = *local_ptr;

    /* Day difference: can only be -1, 0, or +1 for timezone offsets. */
    int day_diff;
    if (local_tm.tm_year > utc_tm.tm_year) {
        day_diff = 1;
    } else if (local_tm.tm_year < utc_tm.tm_year) {
        day_diff = -1;
    } else {
        day_diff = local_tm.tm_yday - utc_tm.tm_yday;
    }

    long long offset = (long long)day_diff * 86400
                     + (long long)(local_tm.tm_hour - utc_tm.tm_hour) * 3600
                     + (long long)(local_tm.tm_min - utc_tm.tm_min) * 60
                     + (long long)(local_tm.tm_sec - utc_tm.tm_sec);
    if (offset < INT32_MIN || offset > INT32_MAX) {
        return (l0_opt_int){ .has_value = 0 };
    }

    return (l0_opt_int){ .has_value = 1, .value = (l0_int)offset };
}

/**
 * Return whether local time is in daylight-saving time.
 *
 * L0 signature: `extern func rt_time_local_is_dst(unix_sec: int) -> bool?;`
 *
 * @param unix_sec Unix timestamp.
 *
 * @return Optional boolean.
 */
l0_opt_bool rt_time_local_is_dst(l0_int unix_sec) {
    time_t t = (time_t)unix_sec;
    if ((l0_int)t != unix_sec) {
        return (l0_opt_bool){ .has_value = 0 };
    }

    struct tm *local_ptr = localtime(&t);
    if (local_ptr == NULL) {
        return (l0_opt_bool){ .has_value = 0 };
    }

    if (local_ptr->tm_isdst < 0) {
        return (l0_opt_bool){ .has_value = 0 };
    }
    return (l0_opt_bool){ .has_value = 1, .value = local_ptr->tm_isdst > 0 ? 1 : 0 };
}

/* =========================================================================
 * I/O operations (whole-file)
 * ========================================================================= */

/**
 * Read an entire file into a string.
 *
 * Returns an empty optional on invalid paths or file I/O failure.
 * The returned present string is owned and must be released with rt_string_release.
 * String allocation failure panics.
 *
 * L0 signature: `extern func rt_read_file_all(path: string) -> string?;`
 *
 * @param path File path.
 *
 * @return Optional string containing file contents.
 */
l0_opt_string rt_read_file_all(l0_string path) {

    l0_int path_len = rt_strlen(path);

    if (path_len == 0) {
        return L0_OPT_STRING_NULL;
    }

    char *path_cstr = _rt_string_bytes(path);
    struct stat st;

    if (stat(path_cstr, &st) != 0) {
        return L0_OPT_STRING_NULL;
    }
    if (!S_ISREG(st.st_mode)) {
        return L0_OPT_STRING_NULL;
    }
    if (st.st_size < 0 || (uint64_t)st.st_size > INT32_MAX) {
        return L0_OPT_STRING_NULL;
    }

    FILE *file = fopen(path_cstr, "rb");
    if (file == NULL) {
        return L0_OPT_STRING_NULL;
    }

    size_t size = (size_t)st.st_size;

    l0_string result = _rt_alloc_string((l0_int)size);
    char *buffer = _rt_string_bytes(result);

    /* Read file contents */
    size_t bytes_read = fread(buffer, 1, size, file);
    fclose(file);

    if (bytes_read != size) {
        _rt_free_string(result);
        return L0_OPT_STRING_NULL;
    }

    return (l0_opt_string){ .has_value = 1, .value = result };
}

/**
 * Write a string completely to a file.
 *
 * Returns 1 (true) on success, 0 (false) on error.
 *
 * L0 signature: `extern func rt_write_file_all(path: string, data: string) -> bool;`
 *
 * @param path File path.
 * @param data Data string.
 *
 * @return 1 on success, 0 on failure.
 */
l0_bool rt_write_file_all(l0_string path, l0_string data) {
    l0_int path_len = rt_strlen(path);
    if (path_len == 0) {
        return 0;
    }

    /* Ensure path is null-terminated for fopen */
    char *path_cstr = _rt_string_bytes(path);
    FILE *file = fopen(path_cstr, "wb");
    if (file == NULL) {
        return 0;
    }

    l0_int data_len = rt_strlen(data);
    size_t written = 0;
    if (data_len > 0) {
        char *data_b = _rt_string_bytes(data);
        written = fwrite(data_b, 1, (size_t)data_len, file);
    }
    int close_result = DEA_RUNTIME_FCLOSE(file);

    return written == (size_t)data_len && close_result == 0;
}

/**
 * Return basic metadata for a path.
 *
 * L0 signature: `extern func rt_file_info(path: string) -> RtFileInfo;`
 *
 * @param path File path.
 *
 * @return Metadata record with nullable size and mtime fields.
 */
struct l0_sys_rt_RtFileInfo rt_file_info(l0_string path) {
    struct l0_sys_rt_RtFileInfo out = {
        .exists = 0,
        .is_file = 0,
        .is_dir = 0,
        .size = { .has_value = 0 },
        .mtime_sec = { .has_value = 0 },
        .mtime_nsec = { .has_value = 0 },
    };
    if (rt_strlen(path) == 0) {
        return out;
    }
    char *c = _rt_string_bytes(path);
#if defined(_WIN32)
    struct _stat64 st;
    if (DEA_RUNTIME_FILE_INFO_STAT(c, &st) != 0) {
        return out;
    }

    out.exists = 1;
    out.is_file = (st.st_mode & _S_IFREG) ? 1 : 0;
    out.is_dir = (st.st_mode & _S_IFDIR) ? 1 : 0;

    if (st.st_size >= 0 && (__int64)(l0_int)st.st_size == st.st_size) {
        out.size = (l0_opt_int){ .has_value = 1, .value = (l0_int)st.st_size };
    }
    if ((time_t)(l0_int)st.st_mtime == st.st_mtime) {
        out.mtime_sec = (l0_opt_int){ .has_value = 1, .value = (l0_int)st.st_mtime };
    }
    return out;
#else
    struct stat st;
    if (DEA_RUNTIME_FILE_INFO_STAT(c, &st) != 0) {
        return out;
    }

    out.exists = 1;
    out.is_file = S_ISREG(st.st_mode) ? 1 : 0;
    out.is_dir = S_ISDIR(st.st_mode) ? 1 : 0;

    if (st.st_size >= 0 && (off_t)(l0_int)st.st_size == st.st_size) {
        out.size = (l0_opt_int){ .has_value = 1, .value = (l0_int)st.st_size };
    }
    if ((time_t)(l0_int)st.st_mtime == st.st_mtime) {
        out.mtime_sec = (l0_opt_int){ .has_value = 1, .value = (l0_int)st.st_mtime };
#if defined(__APPLE__)
        if ((long)(l0_int)st.st_mtimespec.tv_nsec == st.st_mtimespec.tv_nsec) {
            out.mtime_nsec = (l0_opt_int){ .has_value = 1, .value = (l0_int)st.st_mtimespec.tv_nsec };
        }
#elif defined(_POSIX_C_SOURCE) && _POSIX_C_SOURCE >= 200809L
        if ((long)(l0_int)st.st_mtim.tv_nsec == st.st_mtim.tv_nsec) {
            out.mtime_nsec = (l0_opt_int){ .has_value = 1, .value = (l0_int)st.st_mtim.tv_nsec };
        }
#endif
    }
    return out;
#endif
}

/**
 * Delete a file.
 *
 * Returns 1 (true) on success, 0 (false) on error.
 *
 * L0 signature: `extern func rt_delete_file(path: string) -> bool;`
 *
 * @param path File path.
 *
 * @return 1 on success, 0 on failure.
 */
l0_bool rt_delete_file(l0_string path) {
    if (rt_strlen(path) == 0) {
        return 0;
    }
    char *c = _rt_string_bytes(path);
    int result = DEA_RUNTIME_REMOVE(c);
    return result == 0;
}

/**
 * Write raw bytes to one standard stream.
 *
 * @param stream Target stream.
 * @param buf Source bytes.
 * @param len Maximum number of bytes to write.
 *
 * @return Bytes written, or `-1` on error.
 */
static l0_int _rt_stream_write_some(FILE *stream, const l0_byte *buf, l0_int len) {
    if (len < 0) {
        return -1;
    }
    if (len == 0) {
        return 0;
    }
    if (buf == NULL) {
        return -1;
    }

    clearerr(stream);
    size_t written = fwrite(buf, 1, (size_t)len, stream);
    if (written == 0 && ferror(stream)) {
        return -1;
    }
    return (l0_int)written;
}

/**
 * Read bytes from standard input.
 *
 * L0 signature: `extern func rt_stdin_read(buf: byte*?, capacity: int) -> int;`
 *
 * @param buf Destination bytes. A NULL buffer is reported as `-1`.
 * @param capacity Maximum number of bytes to read.
 *
 * @return Bytes read, `0` on EOF, or `-1` on error (including a NULL `buf`
 *         when `capacity > 0`).
 */
l0_int rt_stdin_read(l0_byte *buf, l0_int capacity) {
    if (capacity < 0) {
        return -1;
    }
    if (capacity == 0) {
        return 0;
    }
    if (buf == NULL) {
        return -1;
    }

    clearerr(stdin);
    size_t nread = fread(buf, 1, (size_t)capacity, stdin);
    if (nread == 0 && ferror(stdin)) {
        return -1;
    }
    return (l0_int)nread;
}

/**
 * Write bytes to standard output.
 *
 * L0 signature: `extern func rt_stdout_write(buf: byte*?, len: int) -> int;`
 *
 * @param buf Source bytes. A NULL buffer is reported as `-1`.
 * @param len Maximum number of bytes to write.
 *
 * @return Bytes written, or `-1` on error (including a NULL `buf`
 *         when `len > 0`).
 */
l0_int rt_stdout_write(l0_byte *buf, l0_int len) {
    return _rt_stream_write_some(stdout, buf, len);
}

/**
 * Write bytes to standard error.
 *
 * L0 signature: `extern func rt_stderr_write(buf: byte*?, len: int) -> int;`
 *
 * @param buf Source bytes. A NULL buffer is reported as `-1`.
 * @param len Maximum number of bytes to write.
 *
 * @return Bytes written, or `-1` on error (including a NULL `buf`
 *         when `len > 0`).
 */
l0_int rt_stderr_write(l0_byte *buf, l0_int len) {
    return _rt_stream_write_some(stderr, buf, len);
}

/* =========================================================================
 * Printing to stdout/stderr
 * ========================================================================= */

/**
 * Flush the standard output buffer.
 */
void rt_flush_stdout(void) {
    fflush(stdout);
}

/**
 * Flush the standard error buffer.
 *
 * L0 signature: `extern func rt_flush_stdout() -> void;`
 *
 * L0 signature: `extern func rt_flush_stderr() -> void;`
 */
void rt_flush_stderr(void) {
    fflush(stderr);
}

/**
 * Internal helper to print an l0_string to a given stream.
 *
 * @param s String to print.
 * @param stream Target stream.
 */
static void _rt_print(l0_string s, FILE *stream){
    l0_int s_len = rt_strlen(s);
    char *s_data = _rt_string_bytes(s);
    if (s_len > 0 && s_data != NULL) {
        fwrite(s_data, 1, (size_t)s_len, stream);
    }
}

/**
 * Print a string to standard output without a newline.
 *
 * L0 signature: `extern func rt_print(s: string) -> void;`
 *
 * @param s String to print.
 */
void rt_print(l0_string s) {
    _rt_print(s, stdout);
}

/**
 * Print a string to standard error without a newline.
 *
 * L0 signature: `extern func rt_print_stderr(s: string) -> void;`
 *
 * @param s String to print.
 */
void rt_print_stderr(l0_string s) {
    _rt_print(s, stderr);
}

/**
 * Print a newline to standard output.
 */
void rt_println(void) {
    fputc('\n', stdout);
}

/**
 * Print a newline to standard error.
 *
 * L0 signature: `extern func rt_println() -> void;`
 *
 * L0 signature: `extern func rt_println_stderr() -> void;`
 */
void rt_println_stderr(void) {
    fputc('\n', stderr);
}

/**
 * Print an integer to standard output.
 *
 * L0 signature: `extern func rt_print_int(x: int) -> void;`
 *
 * @param x Integer value.
 */
void rt_print_int(l0_int x) {
    printf("%d", (int)x);
}

/**
 * Print an integer to standard error.
 *
 * L0 signature: `extern func rt_print_int_stderr(x: int) -> void;`
 *
 * @param x Integer value.
 */
void rt_print_int_stderr(l0_int x) {
    fprintf(stderr, "%d", (int)x);
}

/**
 * Print a boolean to standard output.
 *
 * L0 signature: `extern func rt_print_bool(x: bool) -> void;`
 *
 * @param x Boolean value.
 */
void rt_print_bool(l0_bool x) {
    printf("%s", x ? "true" : "false");
}

/**
 * Print a boolean to standard error.
 *
 * L0 signature: `extern func rt_print_bool_stderr(x: bool) -> void;`
 *
 * @param x Boolean value.
 */
void rt_print_bool_stderr(l0_bool x) {
    fprintf(stderr, "%s", x ? "true" : "false");
}

/* =========================================================================
 * Reading from stdin
 * ========================================================================= */

/**
 * Read one line from standard input.
 *
 * Returns None on EOF (no characters read).
 * *
 * Ownership: on Some(s), s.data is heap-allocated and must be freed by calling
 * rt_string_release(s) (directly or indirectly via stdlib).
 *
 * L0 signature: `extern func rt_read_line() -> string?;`
 *
 * @return Optional string containing the line.
 */
l0_opt_string rt_read_line(void) {
    size_t capacity = 128;
    size_t length = 0;

    l0_string s = _rt_alloc_string(capacity);
    char *s_data = _rt_string_bytes(s);

    int c;
    while ((c = fgetc(stdin)) != EOF && c != '\n') {
        if (length + 1 >= capacity) {
            capacity = capacity * 2;
            s = _rt_realloc_string(s, (l0_int)capacity);
            s_data = _rt_string_bytes(s);
        }
        s_data[length++] = (char)c;
    }

    /* EOF with no data => None */
    if (c == EOF && length == 0) {
        _rt_free_string(s);
        return L0_OPT_STRING_NULL;
    }

    if (length > INT32_MAX) {
        _rt_free_string(s);
        _rt_panic("rt_read_line: line too long for l0_int");
    }

    /* Empty line => Some(empty string) without allocating owned storage. */
    if (length == 0) {
        _rt_free_string(s);
        return L0_OPT_STRING_EMPTY;
    }

    /* Trim string to actual length */
    if ((size_t)length < capacity) {
        s = _rt_realloc_string(s, (l0_int)length);
    }

    return (l0_opt_string){ .has_value = 1, .value = s };
}

/**
 * Read one byte from standard input.
 *
 * Returns -1 on EOF or error.
 *
 * L0 signature: `extern func rt_read_char() -> int;`
 *
 * @return Character value or -1.
 */
l0_int rt_read_char(void) {
    int c = fgetc(stdin);
    if (c == EOF) {
        return -1;
    }
    return (l0_int)c;
}

/* =========================================================================
 * Other runtime utilities
 * ========================================================================= */

/**
 * Abort execution with a message.
 *
 * L0 signature: `extern func rt_abort(message: string) -> void;`
 *
 * @param message Panic message.
 */
void rt_abort(l0_string message) {
    if (rt_strlen(message) == 0) {
        _rt_panic(NULL);
    } else {
        _rt_panic_fmt("%s", _rt_string_bytes(message));
    }
    abort();
}

/**
 * Exit the process with a status code.
 *
 * L0 signature: `extern func rt_exit(code: int) -> void;`
 *
 * @param code Exit code.
 */
void rt_exit(l0_int code) {
    exit((int)code);
}

/* =========================================================================
 * Random number generation
 * ========================================================================= */

/**
 * Seed the runtime pseudo-random number generator.
 *
 * Uses current time if seed is 0.
 *
 * L0 signature: `extern func rt_srand(seed: int) -> void;`
 *
 * @param seed Seed value.
 */
void rt_srand(l0_int seed) {
    if (seed == 0) {
        srand((unsigned int)time(NULL));
    } else {
        srand((unsigned int)seed);
    }
}

/**
 * Return a pseudo-random integer below an upper bound.
 *
 * Returns 0 if max <= 0.
 *
 * L0 signature: `extern func rt_rand(max: int) -> int;`
 *
 * @param max Upper bound (exclusive).
 *
 * @return Random value.
 */
l0_int rt_rand(l0_int max) {
    if (max <= 0) {
        return 0;
    }
    return (l0_int)(rand() % max);
}

/**
 * Return the current C runtime error number.
 *
 * L0 signature: `extern func rt_errno() -> int;`
 *
 * @return errno value.
 */
l0_int rt_errno(void) {
    return (l0_int)errno;
}

/* =========================================================================
 * UNSAFE ZONE: HERE BE DRAGONS
 * ----------------------------------------------------------------------------
 * This section contains functions that directly manipulate memory.
 * Use with caution - these functions do not perform safety checks beyond basic
 * validation of input parameters.
 * They are intended for low-level operations where performance is critical.
 * Misuse can lead to undefined behavior, memory corruption, or security
 * vulnerabilities.
 * ========================================================================= */

/* =========================================================================
 * Memory allocation and manipulation functions.
 * ========================================================================= */

#ifdef L0_TRACE_MEMORY

/**
 * Allocate raw memory.
 *
 * Successful storage is uninitialized, owned by the caller, and must be released
 * with rt_free. Allocation failure returns NULL. Non-positive sizes and sizes
 * outside size_t panic.
 *
 * L0 signature: `extern func rt_alloc(bytes: int) -> void*?;`
 *
 * @param bytes Positive allocation extent in bytes.
 * @param _loc_file Source filename captured by the trace-enabled call site.
 * @param _loc_line Source line captured by the trace-enabled call site.
 *
 * @return Owned raw allocation, or NULL on allocation failure.
 */
static void *_rt_alloc_impl(l0_int bytes, const char *_loc_file, int _loc_line) {

    /* zero-size allocations are not allowed */
    if (bytes <= 0) {
        _rt_panic("rt_alloc: invalid allocation size");
    }

    /* Check for overflow when converting to size_t */
    if ((uint64_t)bytes > SIZE_MAX) {
        _rt_panic_fmt("rt_alloc: allocation size overflow (%d bytes requested)", (int)bytes);
    }

    size_t size = (size_t)bytes;
    void *ptr = malloc(size);

    if (ptr == NULL) {

        /* Allocation failed - return NULL and let caller handle it */
        _RT_TRACE_MEM("op=alloc bytes=%d ptr=%p action=fail loc=\"%s\":%d", (int)bytes, (void*)ptr, _loc_file, _loc_line);
        return NULL;
    }

    _rt_track_alloc_record(ptr, size, 0, 0, _loc_file, _loc_line);
    _RT_TRACE_MEM("op=alloc bytes=%d ptr=%p action=ok loc=\"%s\":%d", (int)bytes, ptr, _loc_file, _loc_line);
    return ptr;
}

/**
 * Allocate raw memory.
 *
 * Successful storage is uninitialized, owned by the caller, and must be released
 * with rt_free. Allocation failure returns NULL. Non-positive sizes and sizes
 * outside size_t panic.
 *
 * L0 signature: `extern func rt_alloc(bytes: int) -> void*?;`
 *
 * @param bytes Positive allocation extent in bytes.
 *
 * @return Owned raw allocation, or NULL on allocation failure.
 */
void *(rt_alloc)(l0_int bytes) {
    return _rt_alloc_impl(bytes, "<runtime>", 0);
}
#define rt_alloc(bytes) _rt_alloc_impl((bytes), __FILE__, __LINE__)
#else

/**
 * Allocate raw memory.
 *
 * Successful storage is uninitialized, owned by the caller, and must be released
 * with rt_free. Allocation failure returns NULL. Non-positive sizes and sizes
 * outside size_t panic.
 *
 * L0 signature: `extern func rt_alloc(bytes: int) -> void*?;`
 *
 * @param bytes Positive allocation extent in bytes.
 *
 * @return Owned raw allocation, or NULL on allocation failure.
 */
void *rt_alloc(l0_int bytes) {

    /* zero-size allocations are not allowed */
    if (bytes <= 0) {
        _rt_panic("rt_alloc: invalid allocation size");
    }

    /* Check for overflow when converting to size_t */
    if ((uint64_t)bytes > SIZE_MAX) {
        _rt_panic_fmt("rt_alloc: allocation size overflow (%d bytes requested)", (int)bytes);
    }

    size_t size = (size_t)bytes;
    void *ptr = malloc(size);

    if (ptr == NULL) {

        /* Allocation failed - return NULL and let caller handle it */
        _RT_TRACE_MEM("op=alloc bytes=%d ptr=%p action=fail", (int)bytes, (void*)ptr);
        return NULL;
    }

    _rt_track_alloc_record(ptr, size, 0, 0, "<runtime>", 0);
    _RT_TRACE_MEM("op=alloc bytes=%d ptr=%p action=ok", (int)bytes, ptr);
    return ptr;
}
#endif

#ifdef L0_TRACE_MEMORY

/**
 * Resize a raw runtime allocation.
 *
 * NULL input allocates new storage. On success the returned pointer replaces the
 * original allocation and must be released with rt_free. On allocation failure
 * the original allocation remains valid and owned by the caller. Non-positive
 * sizes and sizes outside size_t panic. Checked builds reject interior, released,
 * new, ARC, static, and foreign pointers; checked reallocation copies the common
 * extent to a replacement and quarantines the original allocation.
 *
 * L0 signature: `extern func rt_realloc(ptr: void*?, new_bytes: int) -> void*?;`
 *
 * @param ptr Live raw allocation base, or NULL to allocate fresh storage.
 * @param new_bytes Positive replacement extent in bytes.
 * @param _loc_file Source filename captured by the trace-enabled call site.
 * @param _loc_line Source line captured by the trace-enabled call site.
 *
 * @return Owned replacement allocation, or NULL on allocation failure.
 */
static void *_rt_realloc_impl(void *ptr, l0_int new_bytes, const char *_loc_file, int _loc_line) {

    /* zero-size allocations are not allowed */
    if (new_bytes <= 0) {
        _rt_panic("rt_realloc: invalid allocation size");
    }

    if ((uint64_t)new_bytes > SIZE_MAX) {
        _rt_panic_fmt("rt_realloc: allocation size overflow (%d bytes requested)", (int)new_bytes);
    }

    volatile uintptr_t old_ptr_addr = (uintptr_t)ptr;
    size_t new_size = (size_t)new_bytes;
    void *new_ptr = _rt_realloc_tracked_alloc(ptr, new_size, _loc_file, _loc_line);

    if (new_ptr == NULL) {

        /* Real failure! original pointer is still valid */
        _RT_TRACE_MEM("op=realloc old_ptr=%p bytes=%d new_ptr=%p action=fail loc=\"%s\":%d", (void*)old_ptr_addr, (int)new_bytes, (void*)new_ptr, _loc_file, _loc_line);
        return NULL;
    }

    _RT_TRACE_MEM("op=realloc old_ptr=%p bytes=%d new_ptr=%p action=ok loc=\"%s\":%d", (void*)old_ptr_addr, (int)new_bytes, new_ptr, _loc_file, _loc_line);
    return new_ptr;
}

/**
 * Resize a raw runtime allocation.
 *
 * NULL input allocates new storage. On success the returned pointer replaces the
 * original allocation and must be released with rt_free. On allocation failure
 * the original allocation remains valid and owned by the caller. Non-positive
 * sizes and sizes outside size_t panic. Checked builds reject interior, released,
 * new, ARC, static, and foreign pointers; checked reallocation copies the common
 * extent to a replacement and quarantines the original allocation.
 *
 * L0 signature: `extern func rt_realloc(ptr: void*?, new_bytes: int) -> void*?;`
 *
 * @param ptr Live raw allocation base, or NULL to allocate fresh storage.
 * @param new_bytes Positive replacement extent in bytes.
 *
 * @return Owned replacement allocation, or NULL on allocation failure.
 */
void *(rt_realloc)(void *ptr, l0_int new_bytes) {
    return _rt_realloc_impl(ptr, new_bytes, "<runtime>", 0);
}
#define rt_realloc(ptr, new_bytes) _rt_realloc_impl((ptr), (new_bytes), __FILE__, __LINE__)
#else

/**
 * Resize a raw runtime allocation.
 *
 * NULL input allocates new storage. On success the returned pointer replaces the
 * original allocation and must be released with rt_free. On allocation failure
 * the original allocation remains valid and owned by the caller. Non-positive
 * sizes and sizes outside size_t panic. Checked builds reject interior, released,
 * new, ARC, static, and foreign pointers; checked reallocation copies the common
 * extent to a replacement and quarantines the original allocation.
 *
 * L0 signature: `extern func rt_realloc(ptr: void*?, new_bytes: int) -> void*?;`
 *
 * @param ptr Live raw allocation base, or NULL to allocate fresh storage.
 * @param new_bytes Positive replacement extent in bytes.
 *
 * @return Owned replacement allocation, or NULL on allocation failure.
 */
void *rt_realloc(void *ptr, l0_int new_bytes) {

    /* zero-size allocations are not allowed */
    if (new_bytes <= 0) {
        _rt_panic("rt_realloc: invalid allocation size");
    }

    if ((uint64_t)new_bytes > SIZE_MAX) {
        _rt_panic_fmt("rt_realloc: allocation size overflow (%d bytes requested)", (int)new_bytes);
    }

    size_t new_size = (size_t)new_bytes;
    void *new_ptr = _rt_realloc_tracked_alloc(ptr, new_size, "<runtime>", 0);

    if (new_ptr == NULL) {

        /* Real failure! original pointer is still valid */
        _RT_TRACE_MEM("op=realloc old_ptr=%p bytes=%d new_ptr=%p action=fail", ptr, (int)new_bytes, (void*)new_ptr);
        return NULL;
    }

    _RT_TRACE_MEM("op=realloc old_ptr=%p bytes=%d new_ptr=%p action=ok", ptr, (int)new_bytes, new_ptr);
    return new_ptr;
}
#endif

#ifdef L0_TRACE_MEMORY

/**
 * Free a raw runtime allocation.
 *
 * NULL is a no-op. Checked builds reject invalid raw-allocation ownership and
 * quarantine released storage for stale-pointer diagnostics; unchecked builds
 * release it immediately. A successful release invalidates all aliases.
 *
 * L0 signature: `extern func rt_free(ptr: void*?) -> void;`
 *
 * @param ptr Exact base returned by rt_alloc, rt_calloc, or rt_realloc, or NULL.
 * @param _loc_file Source filename captured by the trace-enabled call site.
 * @param _loc_line Source line captured by the trace-enabled call site.
 */
static void _rt_free_impl(void *ptr, const char *_loc_file, int _loc_line) {

    /* free(NULL) is a no-op in C */
    _RT_TRACE_MEM("op=free ptr=%p action=call loc=\"%s\":%d", ptr, _loc_file, _loc_line);
    _rt_release_tracked_alloc(ptr, _loc_file, _loc_line, "rt_free");
}

/**
 * Free a raw runtime allocation.
 *
 * NULL is a no-op. Checked builds reject invalid raw-allocation ownership and
 * quarantine released storage for stale-pointer diagnostics; unchecked builds
 * release it immediately. A successful release invalidates all aliases.
 *
 * L0 signature: `extern func rt_free(ptr: void*?) -> void;`
 *
 * @param ptr Exact base returned by rt_alloc, rt_calloc, or rt_realloc, or NULL.
 */
void (rt_free)(void *ptr) {
    _rt_free_impl(ptr, "<runtime>", 0);
}
#define rt_free(ptr) _rt_free_impl((ptr), __FILE__, __LINE__)
#else

/**
 * Free a raw runtime allocation.
 *
 * NULL is a no-op. Checked builds reject invalid raw-allocation ownership and
 * quarantine released storage for stale-pointer diagnostics; unchecked builds
 * release it immediately. A successful release invalidates all aliases.
 *
 * L0 signature: `extern func rt_free(ptr: void*?) -> void;`
 *
 * @param ptr Exact base returned by rt_alloc, rt_calloc, or rt_realloc, or NULL.
 */
void rt_free(void *ptr) {

    /* free(NULL) is a no-op in C */
    _RT_TRACE_MEM("op=free ptr=%p action=call", ptr);
    _rt_release_tracked_alloc(ptr, "<runtime>", 0, "rt_free");
}
#endif

#ifdef L0_TRACE_MEMORY

/**
 * Allocate zero-initialized raw memory.
 *
 * Successful storage is owned by the caller and must be released with rt_free.
 * Non-positive dimensions and a product outside size_t panic.
 *
 * L0 signature: `extern func rt_calloc(count: int, elem_size: int) -> void*?;`
 *
 * @param count Positive element count.
 * @param elem_size Positive element extent in bytes.
 * @param _loc_file Source filename captured by the trace-enabled call site.
 * @param _loc_line Source line captured by the trace-enabled call site.
 *
 * @return Owned zero-initialized allocation, or NULL on allocation failure.
 */
static void *_rt_calloc_impl(l0_int count, l0_int elem_size, const char *_loc_file, int _loc_line) {
    if (count <= 0 || elem_size <= 0) {
        _rt_panic("rt_calloc: invalid count or element size");
    }

    /* Check for overflow in multiplication*/
    if ((uint64_t)count * (uint64_t)elem_size > SIZE_MAX) {
        _rt_panic_fmt("rt_calloc: allocation size overflow (%d elements of size %d requested)",
                     (int)count, (int)elem_size);
    }

    size_t n = (size_t)count;
    size_t size = (size_t)elem_size;

    void *ptr = calloc(n, size);
    if (ptr != NULL) {
        _rt_track_alloc_record(ptr, n * size, 0, 0, _loc_file, _loc_line);
    }
    _RT_TRACE_MEM(
        "op=calloc count=%d elem_size=%d ptr=%p action=%s loc=\"%s\":%d",
        (int)count, (int)elem_size, ptr, ptr == NULL ? "fail" : "ok", _loc_file, _loc_line
    );
    return ptr;
}

/**
 * Allocate zero-initialized raw memory.
 *
 * Successful storage is owned by the caller and must be released with rt_free.
 * Non-positive dimensions and a product outside size_t panic.
 *
 * L0 signature: `extern func rt_calloc(count: int, elem_size: int) -> void*?;`
 *
 * @param count Positive element count.
 * @param elem_size Positive element extent in bytes.
 *
 * @return Owned zero-initialized allocation, or NULL on allocation failure.
 */
void *(rt_calloc)(l0_int count, l0_int elem_size) {
    return _rt_calloc_impl(count, elem_size, "<runtime>", 0);
}
#define rt_calloc(count, elem_size) _rt_calloc_impl((count), (elem_size), __FILE__, __LINE__)
#else

/**
 * Allocate zero-initialized raw memory.
 *
 * Successful storage is owned by the caller and must be released with rt_free.
 * Non-positive dimensions and a product outside size_t panic.
 *
 * L0 signature: `extern func rt_calloc(count: int, elem_size: int) -> void*?;`
 *
 * @param count Positive element count.
 * @param elem_size Positive element extent in bytes.
 *
 * @return Owned zero-initialized allocation, or NULL on allocation failure.
 */
void *rt_calloc(l0_int count, l0_int elem_size) {
    if (count <= 0 || elem_size <= 0) {
        _rt_panic("rt_calloc: invalid count or element size");
    }

    /* Check for overflow in multiplication*/
    if ((uint64_t)count * (uint64_t)elem_size > SIZE_MAX) {
        _rt_panic_fmt("rt_calloc: allocation size overflow (%d elements of size %d requested)",
                     (int)count, (int)elem_size);
    }

    size_t n = (size_t)count;
    size_t size = (size_t)elem_size;

    void *ptr = calloc(n, size);
    if (ptr != NULL) {
        _rt_track_alloc_record(ptr, n * size, 0, 0, "<runtime>", 0);
    }
    _RT_TRACE_MEM(
        "op=calloc count=%d elem_size=%d ptr=%p action=%s",
        (int)count, (int)elem_size, ptr, ptr == NULL ? "fail" : "ok"
    );
    return ptr;
}
#endif

/**
 * Fill a memory region with one byte value.
 *
 * Returns destination pointer.
 *
 * L0 signature: `extern func rt_memset(dest: void*, value: int, bytes: int) -> void*;`
 *
 * @param dest Destination pointer.
 * @param value Byte value.
 * @param bytes Number of bytes.
 *
 * @return dest.
 */
void *rt_memset(void *dest, l0_int value, l0_int bytes) {
    if (bytes < 0) {
        _rt_panic("rt_memset: negative byte count");
    }

    if (bytes == 0 || dest == NULL) {
        return dest;
    }

    size_t n = (size_t)bytes;
    int c = (int)value;
    return memset(dest, c, n);
}

/**
 * Copy bytes between non-overlapping memory regions.
 *
 * Returns destination pointer.
 *
 * L0 signature: `extern func rt_memcpy(dest: void*, src: void*, bytes: int) -> void*;`
 *
 * @param dest Destination.
 * @param src Source.
 * @param bytes Number of bytes.
 *
 * @return dest.
 */
void *rt_memcpy(void *dest, void *src, l0_int bytes) {
    if (bytes < 0) {
        _rt_panic("rt_memcpy: negative byte count");
    }

    if (bytes == 0 || dest == NULL || src == NULL) {
        return dest;
    }

    size_t n = (size_t)bytes;
    return memcpy(dest, src, n);
}

/**
 * Return a candidate address's offset within a half-open byte span.
 *
 * Null pointers, non-positive spans, exact-end addresses, and disjoint
 * addresses return the non-alias sentinel `-1`. This helper performs only
 * checked integer-address arithmetic and never dereferences either pointer.
 *
 * L0 signature: `extern func _rt_byte_span_offset(base: void*?, span_bytes: int, candidate: void*?) -> int;`
 *
 * This implementation-private helper is used by the bundled standard library
 * and is not part of the stable public runtime API.
 *
 * @param base Base address of the byte span.
 * @param span_bytes Positive extent of the span.
 * @param candidate Address to classify.
 *
 * @return Byte offset within the span, or `-1` when not contained.
 */
l0_int _rt_byte_span_offset(void *base, l0_int span_bytes, void *candidate) {
    if (base == NULL || candidate == NULL || span_bytes <= 0) {
        return -1;
    }

    uintptr_t base_addr = (uintptr_t)base;
    uintptr_t candidate_addr = (uintptr_t)candidate;
    if (candidate_addr < base_addr) {
        return -1;
    }

    uintptr_t offset = candidate_addr - base_addr;
    if (offset >= (uintptr_t)span_bytes) {
        return -1;
    }
    return (l0_int)offset;
}

/**
 * Return whether two positive half-open byte spans overlap.
 *
 * Address differences are compared against extents without computing either
 * end address, so the classification cannot wrap around `UINTPTR_MAX`.
 * Null pointers and non-positive spans do not overlap.
 *
 * L0 signature: `extern func _rt_byte_spans_overlap(first: void*?, first_bytes: int, second: void*?, second_bytes: int) -> bool;`
 *
 * This implementation-private helper is used by the bundled standard library
 * and is not part of the stable public runtime API.
 *
 * @param first Base address of the first byte span.
 * @param first_bytes Byte extent of the first span.
 * @param second Base address of the second byte span.
 * @param second_bytes Byte extent of the second span.
 *
 * @return Non-zero when the spans overlap.
 */
l0_bool _rt_byte_spans_overlap(void *first, l0_int first_bytes, void *second, l0_int second_bytes) {
    if (first == NULL || second == NULL || first_bytes <= 0 || second_bytes <= 0) {
        return 0;
    }

    uintptr_t first_addr = (uintptr_t)first;
    uintptr_t second_addr = (uintptr_t)second;
    if (first_addr <= second_addr) {
        return (l0_bool)((second_addr - first_addr) < (uintptr_t)first_bytes);
    }
    return (l0_bool)((first_addr - second_addr) < (uintptr_t)second_bytes);
}

/**
 * Compare two memory regions.
 *
 * Returns 0 if equal, <0 if a < b, >0 if a > b.
 *
 * L0 signature: `extern func rt_memcmp(a: void*, b: void*, bytes: int) -> int;`
 *
 * @param a First region.
 * @param b Second region.
 * @param bytes Number of bytes.
 *
 * @return Comparison result.
 */
l0_int rt_memcmp(void *a, void *b, l0_int bytes) {
    if (bytes < 0) {
        _rt_panic("rt_memcmp: negative byte count");
    }

    if (bytes == 0 || a == NULL || b == NULL) {
        return 0;
    }

    size_t n = (size_t)bytes;
    int result = memcmp(a, b, n);
    if (result < 0) {
        return -1;
    } else if (result > 0) {
        return 1;
    } else {
        return 0;
    }
}

/**
 * Return a pointer to an array element.
 *
 * Panics if array_data is NULL, element_size is non-positive, or index is negative.
 *
 * L0 signature: `extern func rt_array_element(array_data: void*, element_size: int, index: int) -> void*;`
 *
 * @param array_data Pointer to array data.
 * @param element_size Size of one element.
 * @param index Element index.
 *
 * @return Pointer to the element.
 */
void *rt_array_element(void *array_data, l0_int element_size, l0_int index) {
    if (array_data == NULL) {
        _rt_panic("rt_array_element: null array data pointer");
    }
    if (element_size <= 0) {
        _rt_panic("rt_array_element: invalid element size");
    }
    if (index < 0) {
        _rt_panic("rt_array_element: negative index");
    }

    /* Check for overflow in multiplication */
    if ((uint64_t)index * (uint64_t)element_size > SIZE_MAX) {
        _rt_panic_fmt("rt_array_element: index * element_size overflow (%d * %d)",
                     (int)index, (int)element_size);
    }

    /* One shared entry point serving every container call site: a single
     * static site slot would thrash across unrelated allocations, so skip
     * the per-call-site cache and always take the full lookup. Read mode is
     * used even for element stores: callers only pass container storage,
     * which is runtime-owned writable raw memory, so read-only enforcement
     * never applies here. */
    return _rt_check_index_ptr_site(
        NULL,
        array_data,
        index,
        element_size,
        0,
        _RT_ACCESS_READ,
        __FILE__,
        __LINE__
    );
}

/* =========================================================================
 * End of UNSAFE ZONE
 * ========================================================================= */

/* =========================================================================
 * Runtime support for `new` & `drop`: allocation tracker implementation
 * -------------------------------------------------------------------------
 * Base-pointer lookup uses an open-addressing hash table (O(1) amortized).
 * Interior pointers resolve through an address-ordered treap keyed by
 * allocation base (O(log n) insert/remove/lookup, no bulk moves). Records
 * come from a never-freed pool so call-site caches may keep record pointers
 * across frees; the generation counter invalidates recycled records.
 * ========================================================================= */

#ifndef L0_RT_UNCHECKED

#define _RT_ALLOC_TOMBSTONE ((_rt_alloc_record*)(uintptr_t)1)

static _rt_alloc_record **_rt_alloc_table = NULL;
static size_t _rt_alloc_table_cap = 0;
static size_t _rt_alloc_table_cnt = 0;
static size_t _rt_alloc_table_tombstones = 0;
static uint64_t _rt_alloc_next_generation = 1;

#ifndef L0_RT_CHECK_BASIC
static _rt_alloc_record *_rt_alloc_tree_root = NULL;
#endif
static _rt_alloc_record *_rt_rec_free_list = NULL;
static _rt_alloc_record_cold **_rt_cold_chunks = NULL;
static size_t _rt_rec_pool_chunks = 0;

static _rt_alloc_record *_rt_quarantine_head = NULL;
static _rt_alloc_record *_rt_quarantine_tail = NULL;
static size_t _rt_quarantine_bytes = 0;
static size_t _rt_quarantine_count = 0;

#if _RT_REC_POOL_CHUNK == 256
#define _rt_rec_cold(rec) (&_rt_cold_chunks[(rec)->cold_index >> 8][(rec)->cold_index & 255u])
#else
#define _rt_rec_cold(rec) (&_rt_cold_chunks[(size_t)(rec)->cold_index / (size_t)_RT_REC_POOL_CHUNK][(size_t)(rec)->cold_index % (size_t)_RT_REC_POOL_CHUNK])
#endif

/**
 * Take one record from the pool, refilling it chunk-wise.
 *
 * Pool memory is
 * never returned to the C allocator, so stale record pointers held by
 * call-site caches remain safe to dereference.
 *
 * @param cold_out Destination for the paired cold metadata record.
 *
 * @return One pool-owned record; panics if pool allocation or index arithmetic fails.
 */
static _rt_alloc_record *_rt_rec_new(_rt_alloc_record_cold **cold_out) {
    if (_rt_rec_free_list == NULL) {
        size_t chunk_count = (size_t)_RT_REC_POOL_CHUNK;
        size_t chunk_no = _rt_rec_pool_chunks;
        if (chunk_count == 0) {
            _rt_panic("runtime allocation tracker: invalid record pool chunk size");
        }
        if (chunk_count > (SIZE_MAX - 63u) / sizeof(_rt_alloc_record)) {
            _rt_panic("runtime allocation tracker: record pool size overflow");
        }
        if (chunk_count > SIZE_MAX / sizeof(_rt_alloc_record_cold)) {
            _rt_panic("runtime allocation tracker: cold record pool size overflow");
        }
        if (chunk_no > ((size_t)UINT32_MAX - (chunk_count - 1u)) / chunk_count) {
            _rt_panic("runtime allocation tracker: record pool index overflow");
        }
        if (chunk_no > (SIZE_MAX / sizeof(_rt_alloc_record_cold*)) - 1u) {
            _rt_panic("runtime allocation tracker: cold chunk directory overflow");
        }

        size_t hot_bytes = chunk_count * sizeof(_rt_alloc_record);
        unsigned char *raw = (unsigned char*)malloc(hot_bytes + 63u);
        if (raw == NULL) {
            _rt_panic("runtime allocation tracker: out of memory (hot record pool)");
        }
        size_t off = (size_t)(-(uintptr_t)raw & 63u);
        _rt_alloc_record *chunk = (_rt_alloc_record*)(void*)(raw + off);

        _rt_alloc_record_cold **new_cold_chunks = (_rt_alloc_record_cold**)realloc(
            _rt_cold_chunks,
            (chunk_no + 1u) * sizeof(_rt_alloc_record_cold*)
        );
        if (new_cold_chunks == NULL) {
            _rt_panic("runtime allocation tracker: out of memory (cold chunk directory)");
        }
        _rt_cold_chunks = new_cold_chunks;

        _rt_alloc_record_cold *cold_chunk = (_rt_alloc_record_cold*)malloc(chunk_count * sizeof(_rt_alloc_record_cold));
        if (cold_chunk == NULL) {
            _rt_panic("runtime allocation tracker: out of memory (cold record pool)");
        }
        _rt_cold_chunks[chunk_no] = cold_chunk;
        _rt_rec_pool_chunks++;

        size_t base_index = chunk_no * chunk_count;
        for (size_t i = 0; i < chunk_count; i++) {
            chunk[i].base = NULL;
            chunk[i].size = 0;
            chunk[i].state = _RT_ALLOC_POOLED;
            chunk[i].read_only = 0;
            chunk[i].mem_kind = 0;
            chunk[i].generation = 0;
            chunk[i].cold_index = (uint32_t)(base_index + i);
            chunk[i].q_next = _rt_rec_free_list;
            _rt_rec_free_list = &chunk[i];
        }
    }
    _rt_alloc_record *rec = _rt_rec_free_list;
    _rt_alloc_record_cold *cold = _rt_rec_cold(rec);
    _rt_rec_free_list = rec->q_next;
    if (cold_out != NULL) {
        *cold_out = cold;
    }
    return rec;
}

/**
 * Return one allocation record to the persistent hot-record free list.
 *
 * Resetting the generation invalidates call-site cache entries while keeping
 * the record storage itself safe to dereference.
 *
 * @param rec Record already removed from every allocation index.
 */
static void _rt_rec_recycle(_rt_alloc_record *rec) {
    rec->state = _RT_ALLOC_POOLED;
    rec->generation = 0;
    rec->q_next = _rt_rec_free_list;
    _rt_rec_free_list = rec;
}

/**
 * Hash an allocation base into a power-of-two table capacity.
 *
 * @param ptr Allocation base to hash.
 * @param cap Non-zero power-of-two table capacity.
 *
 * @return Table index in the range `[0, cap)`.
 */
static inline size_t _rt_alloc_hash(void *ptr, size_t cap) {
    uint64_t v = (uint64_t)(uintptr_t)ptr;
    uint32_t x = (uint32_t)(v ^ (v >> 32));
    x ^= x >> 16; x *= 0x85ebca6bu;
    x ^= x >> 13; x *= 0xc2b2ae35u;
    x ^= x >> 16;
    return (size_t)(x & (uint32_t)(cap - 1));
}

/**
 * Rebuild the hash table sized from the live record count.
 *
 * Sizing from the
 * live count (not the old capacity) keeps sustained alloc/free churn from
 * ratcheting the table up: a tombstone-triggered rebuild purges tombstones
 * at a stable or smaller capacity instead of doubling it, and a shrunken
 * live set lets the table contract.
 */
static void _rt_alloc_table_rehash(void) {
    size_t old_cap = _rt_alloc_table_cap;
    _rt_alloc_record **old_tbl = _rt_alloc_table;
    size_t new_cap = _RT_ALLOC_INIT_CAP;
    while (new_cap < _rt_alloc_table_cnt * 2) {
        new_cap *= 2;
    }

    _rt_alloc_record **new_tbl = (_rt_alloc_record**)calloc(new_cap, sizeof(_rt_alloc_record*));
    if (new_tbl == NULL) {
        _rt_panic("new: out of memory (alloc tracker rehash)");
    }

    for (size_t i = 0; i < old_cap; i++) {
        _rt_alloc_record *rec = old_tbl[i];
        if (rec != NULL && rec != _RT_ALLOC_TOMBSTONE) {
            size_t idx = _rt_alloc_hash(rec->base, new_cap);
            while (new_tbl[idx] != NULL) {
                idx = (idx + 1) & (new_cap - 1);
            }
            new_tbl[idx] = rec;
        }
    }

    free(old_tbl);
    _rt_alloc_table     = new_tbl;
    _rt_alloc_table_cap = new_cap;
    _rt_alloc_table_tombstones = 0;
}

/**
 * Look up the record whose base exactly matches a pointer.
 *
 * @param ptr Allocation base to find; null is never tracked.
 *
 * @return Matching live or quarantined record, or null when absent.
 */
static _rt_alloc_record *_rt_alloc_table_lookup(void *ptr) {
    if (_rt_alloc_table_cap == 0 || ptr == NULL) return NULL;

    size_t idx = _rt_alloc_hash(ptr, _rt_alloc_table_cap);
    for (size_t probed = 0; probed < _rt_alloc_table_cap && _rt_alloc_table[idx] != NULL; probed++) {
        _rt_alloc_record *rec = _rt_alloc_table[idx];
        if (rec != _RT_ALLOC_TOMBSTONE && rec->base == ptr) {
            return rec;
        }
        idx = (idx + 1) & (_rt_alloc_table_cap - 1);
    }
    return NULL;
}

/**
 * Insert a record into the allocation-base hash table.
 *
 * The table is rebuilt first when needed to preserve its load bound.
 *
 * @param rec Record with a unique, non-null allocation base.
 */
static void _rt_alloc_table_insert(_rt_alloc_record *rec) {
    if (_rt_alloc_table_cap == 0 ||
        (_rt_alloc_table_cnt + _rt_alloc_table_tombstones + 1) * 10 > _rt_alloc_table_cap * 7) {
        _rt_alloc_table_rehash();
    }

    size_t idx = _rt_alloc_hash(rec->base, _rt_alloc_table_cap);
    while (_rt_alloc_table[idx] != NULL &&
           _rt_alloc_table[idx] != _RT_ALLOC_TOMBSTONE) {
        idx = (idx + 1) & (_rt_alloc_table_cap - 1);
    }
    if (_rt_alloc_table[idx] == _RT_ALLOC_TOMBSTONE) {
        _rt_alloc_table_tombstones--;
    }
    _rt_alloc_table[idx] = rec;
    _rt_alloc_table_cnt++;
}

/**
 * Remove an exact record from the allocation-base hash table.
 *
 * The vacated slot becomes a tombstone; excessive tombstones or a sparse
 * live set trigger a rebuild.
 *
 * @param target Record to remove. An absent record is ignored.
 */
static void _rt_alloc_table_remove(_rt_alloc_record *target) {
    if (_rt_alloc_table_cap == 0) return;

    size_t idx = _rt_alloc_hash(target->base, _rt_alloc_table_cap);
    for (size_t probed = 0; probed < _rt_alloc_table_cap && _rt_alloc_table[idx] != NULL; probed++) {
        if (_rt_alloc_table[idx] == target) {
            _rt_alloc_table[idx] = _RT_ALLOC_TOMBSTONE;
            _rt_alloc_table_cnt--;
            _rt_alloc_table_tombstones++;
            if (_rt_alloc_table_tombstones > _rt_alloc_table_cap / 2 ||
                (_rt_alloc_table_cap > _RT_ALLOC_INIT_CAP &&
                 _rt_alloc_table_cnt < _rt_alloc_table_cap / 4)) {
                _rt_alloc_table_rehash();
            }
            return;
        }
        idx = (idx + 1) & (_rt_alloc_table_cap - 1);
    }
}

/**
 * Panic with a source-located invalid pointer-access diagnostic.
 *
 * @param reason Human-readable access failure reason.
 * @param ptr Pointer involved in the invalid access.
 * @param loc_file Source file of the access site, or null when unavailable.
 * @param loc_line Source line of the access site.
 */
static void _rt_panic_invalid_access(const char *reason, void *ptr, const char *loc_file, int loc_line) {
    _rt_panic_fmt(
        "runtime error: %s\n  pointer: %p\n  accessed at: %s:%d",
        reason,
        ptr,
        loc_file ? loc_file : "<unknown>",
        loc_line
    );
}

/**
 * Panic with a source-located invalid object-drop diagnostic.
 *
 * @param reason Human-readable drop failure reason.
 * @param ptr Pointer supplied to `drop`.
 * @param loc_file Source file of the drop site, or null when unavailable.
 * @param loc_line Source line of the drop site.
 */
static void _rt_panic_invalid_drop(const char *reason, void *ptr, const char *loc_file, int loc_line) {
    _rt_panic_fmt(
        "runtime error: invalid drop\n  reason: %s\n  pointer: %p\n  dropped at: %s:%d",
        reason,
        ptr,
        loc_file ? loc_file : "<unknown>",
        loc_line
    );
}

/**
 * Panic with a source-located invalid raw-release diagnostic.
 *
 * @param op_name Release operation name, or null for `release`.
 * @param reason Human-readable release failure reason.
 * @param ptr Pointer supplied to the release operation.
 * @param loc_file Source file of the release site, or null when unavailable.
 * @param loc_line Source line of the release site.
 */
static void _rt_panic_invalid_release(
    const char *op_name,
    const char *reason,
    void *ptr,
    const char *loc_file,
    int loc_line
) {
    _rt_panic_fmt(
        "runtime error: invalid %s\n  reason: %s\n  pointer: %p\n  released at: %s:%d",
        op_name ? op_name : "release",
        reason,
        ptr,
        loc_file ? loc_file : "<unknown>",
        loc_line
    );
}

/**
 * Emit the memory-trace event used immediately before an invalid-drop panic.
 *
 * @param ptr Pointer supplied to `drop`.
 * @param loc_file Source file of the drop site, or null when unavailable.
 * @param loc_line Source line of the drop site.
 */
static void _rt_trace_invalid_drop(void *ptr, const char *loc_file, int loc_line) {
    _RT_TRACE_MEM(
        "op=drop ptr=%p action=panic-not-found loc=\"%s\":%d",
        ptr,
        loc_file ? loc_file : "<unknown>",
        loc_line
    );
}

/**
 * Test whether a pointer satisfies an alignment requirement.
 *
 * @param ptr Pointer to test.
 * @param align Required alignment; values below two impose no constraint.
 *
 * @return Non-zero when aligned, otherwise zero.
 */
static int _rt_ptr_is_aligned(void *ptr, size_t align) {
    if (align <= 1) return 1;
    return ((uintptr_t)ptr % align) == 0;
}

/**
 * Test whether a byte range lies within an allocation span.
 *
 * Address comparisons use integer representations so the test does not form
 * or compare out-of-object C pointers.
 *
 * @param base Allocation span base.
 * @param total_size Allocation span extent in bytes.
 * @param ptr Candidate contained-range base.
 * @param need_size Required contained-range extent in bytes.
 * @param offset_out Optional destination for the candidate offset on success.
 *
 * @return Non-zero when the complete candidate range is contained.
 */
static int _rt_range_contains(void *base, size_t total_size, void *ptr, size_t need_size, size_t *offset_out) {
    uintptr_t b = (uintptr_t)base;
    uintptr_t p = (uintptr_t)ptr;
    if (p < b) return 0;

    size_t offset = (size_t)(p - b);
    if (offset > total_size) return 0;
    if (need_size > total_size - offset) return 0;
    if (offset_out != NULL) {
        *offset_out = offset;
    }
    return 1;
}

#ifndef L0_RT_CHECK_BASIC

/**
 * Derive a deterministic non-zero treap priority from an allocation base.
 *
 * @param base Allocation base to mix.
 *
 * @return Odd treap priority associated with `base`.
 */
static inline uint32_t _rt_tree_prio_for(void *base) {
    uint64_t v = (uint64_t)(uintptr_t)base;
    uint32_t x = (uint32_t)(v ^ (v >> 32));
    x ^= x >> 16; x *= 0x85ebca6bu;
    x ^= x >> 13; x *= 0xc2b2ae35u;
    x ^= x >> 16;
    return x | 1u;
}

/**
 * Insert one allocation record into a treap subtree.
 *
 * @param node Current subtree root, or null for an empty subtree.
 * @param rec Record with a unique base and initialized priority.
 *
 * @return Root of the updated subtree.
 */
static _rt_alloc_record *_rt_tree_insert_at(_rt_alloc_record *node, _rt_alloc_record *rec) {
    if (node == NULL) {
        rec->tree_left = NULL;
        rec->tree_right = NULL;
        return rec;
    }
    if ((uintptr_t)rec->base < (uintptr_t)node->base) {
        node->tree_left = _rt_tree_insert_at(node->tree_left, rec);
        if (node->tree_left->tree_prio > node->tree_prio) {
            _rt_alloc_record *pivot = node->tree_left;
            node->tree_left = pivot->tree_right;
            pivot->tree_right = node;
            node = pivot;
        }
    } else {
        node->tree_right = _rt_tree_insert_at(node->tree_right, rec);
        if (node->tree_right->tree_prio > node->tree_prio) {
            _rt_alloc_record *pivot = node->tree_right;
            node->tree_right = pivot->tree_left;
            pivot->tree_left = node;
            node = pivot;
        }
    }
    return node;
}

/**
 * Merge two treaps where every base in `a` is below every base in `b`.
 *
 * @param a Lower-key subtree, or null.
 * @param b Higher-key subtree, or null.
 *
 * @return Root of the merged subtree; ownership of records is unchanged.
 */
static _rt_alloc_record *_rt_tree_merge(_rt_alloc_record *a, _rt_alloc_record *b) {
    if (a == NULL) return b;
    if (b == NULL) return a;
    if (a->tree_prio > b->tree_prio) {
        a->tree_right = _rt_tree_merge(a->tree_right, b);
        return a;
    }
    b->tree_left = _rt_tree_merge(a, b->tree_left);
    return b;
}

/**
 * Remove an allocation base from a treap subtree.
 *
 * @param node Current subtree root, or null for an empty subtree.
 * @param base Exact allocation base to remove.
 *
 * @return Root of the updated subtree.
 */
static _rt_alloc_record *_rt_tree_remove_at(_rt_alloc_record *node, void *base) {
    if (node == NULL) return NULL;
    if ((uintptr_t)base < (uintptr_t)node->base) {
        node->tree_left = _rt_tree_remove_at(node->tree_left, base);
    } else if ((uintptr_t)base > (uintptr_t)node->base) {
        node->tree_right = _rt_tree_remove_at(node->tree_right, base);
    } else {
        node = _rt_tree_merge(node->tree_left, node->tree_right);
    }
    return node;
}

/**
 * Insert one tracked record into the global address-ordered treap.
 *
 * @param rec Record with a unique allocation base.
 */
static void _rt_alloc_tree_insert(_rt_alloc_record *rec) {
    rec->tree_prio = _rt_tree_prio_for(rec->base);
    _rt_alloc_tree_root = _rt_tree_insert_at(_rt_alloc_tree_root, rec);
}

/**
 * Remove one tracked record from the global address-ordered treap.
 *
 * @param rec Record whose exact allocation base should be removed.
 */
static void _rt_alloc_tree_remove(_rt_alloc_record *rec) {
    _rt_alloc_tree_root = _rt_tree_remove_at(_rt_alloc_tree_root, rec->base);
}

/**
 * Return the tracked record with the greatest base at or below `ptr`.
 *
 * @param ptr Address used as the inclusive upper search bound.
 *
 * @return Borrowed matching tracker record, or null if no base is low enough.
 */
static _rt_alloc_record *_rt_alloc_tree_glb(void *ptr) {
    _rt_alloc_record *node = _rt_alloc_tree_root;
    _rt_alloc_record *best = NULL;
    uintptr_t target = (uintptr_t)ptr;
    while (node != NULL) {
        if ((uintptr_t)node->base <= target) {
            best = node;
            node = node->tree_right;
        } else {
            node = node->tree_left;
        }
    }
    return best;
}

/**
 * Return the tracked record with the lowest base at or above `ptr`.
 *
 * @param ptr Address used as the inclusive lower search bound.
 *
 * @return Borrowed matching tracker record, or null if no base is high enough.
 */
static _rt_alloc_record *_rt_alloc_tree_lub(void *ptr) {
    _rt_alloc_record *node = _rt_alloc_tree_root;
    _rt_alloc_record *best = NULL;
    uintptr_t target = (uintptr_t)ptr;
    while (node != NULL) {
        if ((uintptr_t)node->base >= target) {
            best = node;
            node = node->tree_left;
        } else {
            node = node->tree_right;
        }
    }
    return best;
}

/**
 * Find a tracked allocation containing a complete byte range.
 *
 * Overlapping static spans are searched from greatest to lower bases; heap
 * allocation spans are assumed not to overlap.
 *
 * @param ptr Candidate byte-range base; null is never contained.
 * @param need_size Required range extent in bytes.
 *
 * @return Containing live or quarantined record, or null when none exists.
 */
static _rt_alloc_record *_rt_alloc_tree_find_containing(void *ptr, size_t need_size) {
    if (ptr == NULL) return NULL;

    _rt_alloc_record *candidate = _rt_alloc_tree_glb(ptr);
    while (candidate != NULL) {
        if (_rt_range_contains(candidate->base, candidate->size, ptr, need_size, NULL)) {
            return candidate;
        }

        /* Static spans may overlap when the C compiler shares literal
         * suffixes; heap spans never overlap, so only static candidates
         * warrant walking further down the address order. */
        if (candidate->mem_kind != _RT_MEM_STATIC || (uintptr_t)candidate->base == 0) {
            return NULL;
        }
        candidate = _rt_alloc_tree_glb((void*)((uintptr_t)candidate->base - 1));
    }
    return NULL;
}

/* L0_RT_CHECK_BASIC */
#endif

/**
 * Populate a pointer-check call-site cache from a validated owner record.
 *
 * @param site Cache slot to populate; null is ignored.
 * @param owner Validated owner record; null is ignored.
 */
static void _rt_ptr_site_store(_rt_ptr_site *site, _rt_alloc_record *owner) {
    if (site == NULL || owner == NULL) return;
    site->owner = owner;
    site->generation = owner->generation;
}

/**
 * Normalize a generated pointer-access extent.
 *
 * @param required_size Requested byte extent.
 *
 * @return Positive extent, with zero normalized to one byte; panics when the
 *     requested extent is negative.
 */
static size_t _rt_required_size(l0_int required_size) {
    if (required_size < 0) {
        _rt_panic("runtime pointer check: negative required size");
    }
    return required_size == 0 ? 1u : (size_t)required_size;
}

/**
 * Validate and convert a generated pointer-alignment requirement.
 *
 * @param required_align Requested alignment, where zero disables the check.
 *
 * @return Non-negative alignment as `size_t`; panics when negative.
 */
static size_t _rt_required_align(l0_int required_align) {
    if (required_align < 0) {
        _rt_panic("runtime pointer check: negative required alignment");
    }
    return (size_t)required_align;
}

/**
 * Validate and convert an indexed pointer's element extent.
 *
 * @param element_size Requested element extent in bytes.
 *
 * @return Positive element extent as `size_t`; panics when non-positive.
 */
static size_t _rt_index_element_size(l0_int element_size) {
    if (element_size <= 0) {
        _rt_panic("runtime pointer index: invalid element size");
    }
    return (size_t)element_size;
}

/**
 * Compute a checked byte offset for an indexed pointer access.
 *
 * @param index Non-negative element index.
 * @param element_size Validated positive element extent in bytes.
 *
 * @return `index * element_size`; panics on a negative index or `size_t`
 *     overflow.
 */
static size_t _rt_index_offset(l0_int index, size_t element_size) {
    if (index < 0) {
        _rt_panic("runtime pointer index: negative pointer index");
    }

    /* `l0_int` is 32-bit, so the 64-bit product of two non-negative
     * operands cannot wrap and the SIZE_MAX comparison is exact. */
    if ((uint64_t)index * (uint64_t)element_size > SIZE_MAX) {
        _rt_panic_fmt(
            "runtime pointer index: index * element_size overflow (%d * %d)",
            (int)index,
            (int)element_size
        );
    }
    return (size_t)index * element_size;
}

/**
 * Validate a non-indexed pointer access mode.
 *
 * @param access_mode Candidate access mode.
 *
 * @return `_RT_ACCESS_READ` or `_RT_ACCESS_WRITE`; panics otherwise.
 */
static int _rt_required_access_mode(int access_mode) {
    if (access_mode != _RT_ACCESS_READ && access_mode != _RT_ACCESS_WRITE) {
        _rt_panic("runtime pointer check: invalid access mode");
    }
    return access_mode;
}

/**
 * Validate an indexed pointer access mode and isolate its read/write value.
 *
 * @param access_mode Read/write mode with optional
 *     `_RT_ACCESS_UNTRACKED_OK`.
 *
 * @return `_RT_ACCESS_READ` or `_RT_ACCESS_WRITE`; panics on unknown flags.
 */
static int _rt_index_access_mode(int access_mode) {
    int mode = access_mode & _RT_ACCESS_WRITE;
    int flags = access_mode & ~_RT_ACCESS_WRITE;
    if ((flags != 0 && flags != _RT_ACCESS_UNTRACKED_OK) ||
        (mode != _RT_ACCESS_READ && mode != _RT_ACCESS_WRITE)) {
        _rt_panic("runtime pointer index: invalid access mode");
    }
    return mode;
}

/**
 * Test whether indexed access explicitly permits untracked storage.
 *
 * @param access_mode Indexed pointer access mode and flags.
 *
 * @return Non-zero when `_RT_ACCESS_UNTRACKED_OK` is present.
 */
static int _rt_index_allows_untracked(int access_mode) {
    return (access_mode & _RT_ACCESS_UNTRACKED_OK) != 0;
}

/**
 * Panic when a validated access target misses its required alignment.
 *
 * @param ptr Access target to check.
 * @param need_align Required alignment; values below 2 always pass.
 * @param loc_file Source file of the access site.
 * @param loc_line Source line of the access site.
 */
static void _rt_check_ptr_align(void *ptr, size_t need_align, const char *loc_file, int loc_line) {
    if (!_rt_ptr_is_aligned(ptr, need_align)) {
        _rt_panic_invalid_access("misaligned pointer access", ptr, loc_file, loc_line);
    }
}

/**
 * Reject a write through a record registered as read-only.
 *
 * @param rec Allocation record that owns the target.
 * @param ptr Pointer used for the access diagnostic.
 * @param access_mode Validated read/write access mode.
 * @param loc_file Source file of the access site.
 * @param loc_line Source line of the access site.
 */
static void _rt_check_record_writeable(_rt_alloc_record *rec, void *ptr, int access_mode, const char *loc_file, int loc_line) {
    if (access_mode == _RT_ACCESS_WRITE && rec->read_only) {
        _rt_panic_invalid_access("read-only pointer write", ptr, loc_file, loc_line);
    }
}

/**
 * Register one allocation with an explicit memory kind and mutability.
 *
 * The record is initialized as live and inserted into the base hash table and,
 * in full checked mode, the address-ordered tree. A duplicate allocation base
 * is a runtime error.
 *
 * @param ptr Allocation base; a null pointer is ignored.
 * @param size Allocation extent; zero is tracked as one byte.
 * @param align Allocation alignment metadata.
 * @param type_id Reserved runtime type identifier.
 * @param mem_kind One `_RT_MEM_*` allocation kind.
 * @param read_only Non-zero to reject writes through checked accesses.
 * @param loc_file Source file of the allocation site.
 * @param loc_line Source line of the allocation site.
 */
static void _rt_track_alloc_record_kind(
    void *ptr,
    size_t size,
    size_t align,
    uint32_t type_id,
    int mem_kind,
    int read_only,
    const char *loc_file,
    int loc_line
) {
    if (ptr == NULL) return;
    if (_rt_alloc_table_lookup(ptr) != NULL) {
        _rt_panic_fmt("runtime allocation tracker: duplicate allocation address %p", ptr);
    }

    if (_rt_alloc_next_generation == UINT64_MAX) {
        _rt_panic("allocation generation exhausted");
    }

    _rt_alloc_record_cold *cold = NULL;
    _rt_alloc_record *rec = _rt_rec_new(&cold);

    rec->base = ptr;
    rec->size = size == 0 ? 1u : size;
    rec->generation = _rt_alloc_next_generation++;
    rec->state = _RT_ALLOC_LIVE;
    rec->read_only = read_only ? 1u : 0u;
    rec->mem_kind = (uint8_t)mem_kind;
    cold->align = align;
    cold->type_id = type_id;
    cold->alloc_file = loc_file;
    cold->alloc_line = loc_line;
    cold->drop_file = NULL;
    cold->drop_line = 0;
    cold->reserved = 0;
    rec->q_next = NULL;

    _rt_alloc_table_insert(rec);
#ifndef L0_RT_CHECK_BASIC
    _rt_alloc_tree_insert(rec);
#endif
}

/**
 * Register one raw runtime-owned allocation for checked pointer operations.
 *
 * Unchecked builds leave the pointer and tracker state unchanged.
 *
 * @param ptr Allocation base; a null pointer is ignored.
 * @param size Allocation extent in bytes; zero is tracked as one byte.
 * @param align Allocation alignment metadata.
 * @param type_id Reserved runtime type identifier.
 * @param loc_file Source file of the allocation site.
 * @param loc_line Source line of the allocation site.
 */
static void _rt_track_alloc_record(
    void *ptr,
    size_t size,
    size_t align,
    uint32_t type_id,
    const char *loc_file,
    int loc_line
) {
    _rt_track_alloc_record_kind(ptr, size, align, type_id, _RT_MEM_RAW, 0, loc_file, loc_line);
}

/**
 * Reclassify a live tracked raw allocation as storage created by `new`.
 *
 * Checked builds panic unless the non-null pointer names a live raw allocation. Unchecked builds
 * perform no tracking.
 *
 * @param ptr Allocation base to promote; a null pointer is ignored.
 */
static void _rt_promote_new_alloc(void *ptr) {
    if (ptr == NULL) return;

    _rt_alloc_record *rec = _rt_alloc_table_lookup(ptr);
    if (rec == NULL || rec->state != _RT_ALLOC_LIVE || rec->mem_kind != _RT_MEM_RAW) {
        _rt_panic_fmt("runtime allocation tracker: cannot promote non-raw allocation %p to new", ptr);
    }
    rec->mem_kind = _RT_MEM_NEW;
}

/**
 * Lazily register ARC-managed string storage as a read-only tracked record.
 *
 * Idempotent: repeated exposure of the same live block is a no-op, so
 * `rt_string_bytes_ptr` may call this on every invocation.
 *
 * Unchecked builds perform no tracking and do not change storage ownership.
 *
 * @param ptr ARC payload base; null and existing tracked bases are ignored.
 * @param size Payload extent including any terminator; zero is tracked as one byte.
 */
static void _rt_track_arc_bytes(void *ptr, size_t size) {
    if (ptr == NULL) return;
    if (_rt_alloc_table_lookup(ptr) != NULL) return;

    _rt_track_alloc_record_kind(ptr, size, 0, 0, _RT_MEM_ARC, 1, "<runtime>", 0);
}

/**
 * Remove ARC allocation metadata without releasing the ARC payload.
 *
 * Unchecked builds perform no tracking and do not free the payload.
 *
 * @param ptr Tracked ARC allocation base; null or untracked pointers are
 *     ignored.
 */
static void _rt_untrack_arc_alloc(void *ptr) {
    if (ptr == NULL) return;

    _rt_alloc_record *rec = _rt_alloc_table_lookup(ptr);
    if (rec == NULL) return;

    _rt_alloc_table_remove(rec);
#ifndef L0_RT_CHECK_BASIC
    _rt_alloc_tree_remove(rec);
#endif
    _rt_rec_recycle(rec);
}

/**
 * Lazily register one static byte span as read-only tracked storage.
 *
 * An existing tracked base makes the operation a no-op. Full checked mode
 * also ignores a span already contained by tracked storage.
 *
 * Unchecked builds perform no tracking and do not change storage ownership.
 *
 * @param ptr Static span base; a null pointer is ignored.
 * @param size Static span extent; zero is tracked as one byte.
 */
static void _rt_track_static_bytes(const void *ptr, size_t size) {
    if (ptr == NULL) return;
    if (_rt_alloc_table_lookup((void*)ptr) != NULL) return;
#ifndef L0_RT_CHECK_BASIC
    if (_rt_alloc_tree_find_containing((void*)ptr, size == 0 ? 1u : size) != NULL) return;
#else
    (void)size;
#endif

    _rt_track_alloc_record_kind((void*)ptr, size, 0, 0, _RT_MEM_STATIC, 1, "<static>", 0);
}

/**
 * Register externally owned storage with the checked pointer runtime.
 *
 * Repeating an identical live registration is a no-op. Registration does not
 * transfer ownership; unregister the range before its external lifetime ends.
 *
 * Checked builds reject conflicting registrations, invalid ranges, and overlaps detectable in
 * the selected check mode. All modes reject null bases, non-positive extents, and invalid
 * boolean flags. Unchecked mode stores no registration.
 *
 * @param ptr Exact storage base pointer.
 * @param bytes Positive accessible extent in bytes.
 * @param read_only Whether checked writes must be rejected.
 */
void rt_register_foreign(void *ptr, l0_int bytes, l0_bool read_only) {
    if (ptr == NULL) {
        _rt_panic("rt_register_foreign: null pointer");
    }
    if (bytes <= 0) {
        _rt_panic("rt_register_foreign: invalid byte extent");
    }
    if (read_only != 0 && read_only != 1) {
        _rt_panic("rt_register_foreign: invalid read-only flag");
    }

    size_t size = (size_t)bytes;
    uintptr_t base_addr = (uintptr_t)ptr;
    if (size > UINTPTR_MAX - base_addr) {
        _rt_panic("rt_register_foreign: address range overflow");
    }

    _rt_alloc_record *existing = _rt_alloc_table_lookup(ptr);
    if (existing != NULL) {
        if (existing->state == _RT_ALLOC_LIVE && existing->mem_kind == _RT_MEM_FOREIGN &&
            existing->size == size && existing->read_only == (read_only ? 1u : 0u)) {
            return;
        }
        _rt_panic_fmt("rt_register_foreign: conflicting tracked base %p", ptr);
    }

#ifndef L0_RT_CHECK_BASIC
    if (_rt_alloc_tree_find_containing(ptr, 1) != NULL) {
        _rt_panic_fmt("rt_register_foreign: range overlaps tracked storage at %p", ptr);
    }
    _rt_alloc_record *next = _rt_alloc_tree_lub(ptr);
    if (next != NULL && (uintptr_t)next->base < base_addr + size) {
        _rt_panic_fmt("rt_register_foreign: range overlaps tracked storage at %p", next->base);
    }
#endif

    _rt_track_alloc_record_kind(ptr, size, 0, 0, _RT_MEM_FOREIGN, read_only, "<foreign>", 0);
}

/**
 * Remove a foreign-storage registration without freeing its payload.
 *
 * Checked builds panic unless the pointer is an exact live foreign base. Unchecked mode accepts
 * any non-null pointer without tracking; all modes reject null.
 *
 * @param ptr Exact base pointer passed to `rt_register_foreign`.
 */
void rt_unregister_foreign(void *ptr) {
    if (ptr == NULL) {
        _rt_panic("rt_unregister_foreign: null pointer");
    }

    _rt_alloc_record *rec = _rt_alloc_table_lookup(ptr);
    if (rec == NULL || rec->state != _RT_ALLOC_LIVE || rec->mem_kind != _RT_MEM_FOREIGN) {
        _rt_panic_fmt("rt_unregister_foreign: pointer is not a live foreign base %p", ptr);
    }

    _rt_alloc_table_remove(rec);
#ifndef L0_RT_CHECK_BASIC
    _rt_alloc_tree_remove(rec);
#endif
    _rt_rec_recycle(rec);
}

/**
 * Evict the oldest quarantined allocations until both limits are satisfied.
 *
 * Each eviction removes the record from the allocation indexes, releases the
 * payload, and returns the persistent metadata record to its pool.
 */
static void _rt_evict_quarantine(void) {
    while (_rt_quarantine_head != NULL &&
           (_rt_quarantine_bytes > _RT_QUARANTINE_MAX_BYTES ||
            _rt_quarantine_count > _RT_QUARANTINE_MAX_COUNT)) {
        _rt_alloc_record *rec = _rt_quarantine_head;
        _rt_quarantine_head = rec->q_next;
        if (_rt_quarantine_head == NULL) {
            _rt_quarantine_tail = NULL;
        }

        _rt_quarantine_bytes -= rec->size;
        _rt_quarantine_count--;
        _rt_alloc_table_remove(rec);
#ifndef L0_RT_CHECK_BASIC
        _rt_alloc_tree_remove(rec);
#endif
        _RT_ASAN_UNPOISON(rec->base, rec->size);
        free(rec->base);
        _rt_rec_recycle(rec);
    }
}

/**
 * Mark an allocation released and append it to the quarantine queue.
 *
 * @param rec Live tracked allocation record to quarantine.
 * @param cold Cold metadata paired with `rec`.
 * @param loc_file Source file of the release site.
 * @param loc_line Source line of the release site.
 */
static void _rt_quarantine_alloc_record(_rt_alloc_record *rec, _rt_alloc_record_cold *cold, const char *loc_file, int loc_line) {
    rec->state = _RT_ALLOC_QUARANTINED;
    cold->drop_file = loc_file;
    cold->drop_line = loc_line;
    rec->q_next = NULL;
    _RT_ASAN_POISON(rec->base, rec->size);

    if (_rt_quarantine_tail == NULL) {
        _rt_quarantine_head = rec;
        _rt_quarantine_tail = rec;
    } else {
        _rt_quarantine_tail->q_next = rec;
        _rt_quarantine_tail = rec;
    }

    _rt_quarantine_bytes += rec->size;
    _rt_quarantine_count++;
    _rt_evict_quarantine();
}

/**
 * Release one tracked raw allocation.
 *
 * Checked mode retains the allocation in quarantine for stale-pointer
 * diagnostics; unchecked mode releases it immediately.
 *
 * @param ptr Raw allocation base; a null pointer is ignored.
 * @param loc_file Source file of the release site.
 * @param loc_line Source line of the release site.
 * @param op_name Operation name used in invalid-release diagnostics.
 */
static void _rt_release_tracked_alloc(void *ptr, const char *loc_file, int loc_line, const char *op_name) {
    if (ptr == NULL) return;

    _rt_alloc_record *rec = _rt_alloc_table_lookup(ptr);
    if (rec == NULL) {
#ifndef L0_RT_CHECK_BASIC
        if (_rt_alloc_tree_find_containing(ptr, 1) != NULL) {
            _rt_panic_invalid_release(op_name, "pointer is not an allocation base", ptr, loc_file, loc_line);
        }
#endif
        _rt_panic_invalid_release(op_name, "unregistered pointer", ptr, loc_file, loc_line);
    }
    _rt_alloc_record_cold *cold = _rt_rec_cold(rec);
    if (rec->mem_kind != _RT_MEM_RAW) {
        const char *reason = "pointer is not a raw allocation";
        if (rec->mem_kind == _RT_MEM_NEW) reason = "new allocation must be released with drop";
        else if (rec->mem_kind == _RT_MEM_ARC) reason = "ARC-managed memory is not raw-owned";
        else if (rec->mem_kind == _RT_MEM_STATIC) reason = "static memory is not raw-owned";
        else if (rec->mem_kind == _RT_MEM_FOREIGN) reason = "foreign memory is not runtime-owned";
        _rt_panic_invalid_release(op_name, reason, ptr, loc_file, loc_line);
    }
    if (rec->state != _RT_ALLOC_LIVE) {
        _rt_panic_fmt(
            "runtime error: double %s\n  pointer: %p\n  first released at: %s:%d\n  second released at: %s:%d",
            op_name ? op_name : "release",
            ptr,
            cold->drop_file ? cold->drop_file : "<unknown>",
            cold->drop_line,
            loc_file ? loc_file : "<unknown>",
            loc_line
        );
    }

    _rt_quarantine_alloc_record(rec, cold, loc_file, loc_line);
}

/**
 * Reallocate tracked raw storage while preserving checked-runtime history.
 *
 * The checked implementation allocates and tracks a replacement, copies the
 * shared byte extent, and quarantines the original allocation.
 *
 * @param ptr Live raw allocation base, or null to allocate new storage.
 * @param new_size Requested replacement extent in bytes.
 * @param loc_file Source file of the reallocation site.
 * @param loc_line Source line of the reallocation site.
 *
 * @return Replacement allocation, or null when allocation fails.
 */
static void *_rt_realloc_tracked_alloc(void *ptr, size_t new_size, const char *loc_file, int loc_line) {
    if (ptr == NULL) {
        void *new_ptr = malloc(new_size);
        if (new_ptr != NULL) {
            _rt_track_alloc_record(new_ptr, new_size, 0, 0, loc_file, loc_line);
        }
        return new_ptr;
    }

    _rt_alloc_record *old_rec = _rt_alloc_table_lookup(ptr);
    _rt_alloc_record_cold *old_cold = old_rec != NULL ? _rt_rec_cold(old_rec) : NULL;
    if (old_rec == NULL || old_rec->state != _RT_ALLOC_LIVE ||
        old_rec->mem_kind != _RT_MEM_RAW) {
        const char *reason = "invalid realloc pointer";
        if (old_rec != NULL && old_rec->mem_kind == _RT_MEM_NEW) {
            reason = "new allocation cannot be reallocated";
        } else if (old_rec != NULL && old_rec->mem_kind == _RT_MEM_FOREIGN) {
            reason = "foreign memory is not runtime-owned";
        }
        _rt_panic_invalid_release("rt_realloc", reason, ptr, loc_file, loc_line);
    }

    void *new_ptr = malloc(new_size);
    if (new_ptr == NULL) {
        return NULL;
    }

    size_t copy_size = old_rec->size < new_size ? old_rec->size : new_size;
    if (copy_size > 0) {
        memcpy(new_ptr, ptr, copy_size);
    }
    _rt_track_alloc_record(new_ptr, new_size, old_cold->align, old_cold->type_id, loc_file, loc_line);
    _rt_quarantine_alloc_record(old_rec, old_cold, loc_file, loc_line);
    return new_ptr;
}

/**
 * Validate a pointer access after the call-site cache fast path misses.
 *
 * @param site Optional call-site cache populated after tracked validation.
 * @param ptr Pointer about to be accessed.
 * @param required_size Required access extent; zero requests one byte.
 * @param required_align Required alignment, or zero for no alignment check.
 * @param access_mode `_RT_ACCESS_READ` or `_RT_ACCESS_WRITE`.
 * @param loc_file Source file of the access site.
 * @param loc_line Source line of the access site.
 *
 * @return `ptr` when valid; panics on a definite invalid access.
 */
static void *_rt_check_ptr_site_slow(_rt_ptr_site *site, void *ptr, l0_int required_size, l0_int required_align, int access_mode, const char *loc_file, int loc_line) {
    if (ptr == NULL) {
        _rt_panic_invalid_access("null pointer access", ptr, loc_file, loc_line);
    }

    size_t need_size = _rt_required_size(required_size);
    size_t need_align = _rt_required_align(required_align);
    int mode = _rt_required_access_mode(access_mode);

    _rt_alloc_record *base = _rt_alloc_table_lookup(ptr);
    if (base != NULL) {
        if (base->state != _RT_ALLOC_LIVE) {
            _rt_alloc_record_cold *base_cold = _rt_rec_cold(base);
            _rt_panic_fmt(
                "runtime error: use after drop/free\n  pointer: %p\n  allocated at: %s:%d\n  released at: %s:%d\n  accessed at: %s:%d",
                ptr,
                base_cold->alloc_file ? base_cold->alloc_file : "<unknown>",
                base_cold->alloc_line,
                base_cold->drop_file ? base_cold->drop_file : "<unknown>",
                base_cold->drop_line,
                loc_file ? loc_file : "<unknown>",
                loc_line
            );
        }
        if (need_size > base->size) {
            _rt_panic_invalid_access("pointer access exceeds allocation size", ptr, loc_file, loc_line);
        }
        _rt_check_ptr_align(ptr, need_align, loc_file, loc_line);
        _rt_check_record_writeable(base, ptr, mode, loc_file, loc_line);
        _rt_ptr_site_store(site, base);
        return ptr;
    }

#ifdef L0_RT_CHECK_BASIC
    if (site) site->owner = NULL;
    _rt_check_ptr_align(ptr, need_align, loc_file, loc_line);
    return ptr;
#else
    _rt_alloc_record *owner = _rt_alloc_tree_find_containing(ptr, need_size);
    if (owner != NULL) {
        if (owner->state != _RT_ALLOC_LIVE) {
            _rt_panic_invalid_access("stale derived pointer access", ptr, loc_file, loc_line);
        }
        _rt_check_ptr_align(ptr, need_align, loc_file, loc_line);
        _rt_check_record_writeable(owner, ptr, mode, loc_file, loc_line);
        _rt_ptr_site_store(site, owner);
        return ptr;
    }

    if (_rt_alloc_tree_find_containing(ptr, 1) != NULL) {
        _rt_panic_invalid_access("pointer access exceeds allocation size", ptr, loc_file, loc_line);
    }

    _rt_panic_invalid_access("unregistered pointer access", ptr, loc_file, loc_line);
    return ptr;
#endif
}

/**
 * Validate an indexed pointer access before forming the target address.
 *
 * @param site Optional call-site cache populated after tracked validation.
 * @param base_ptr Pointer from which indexing starts.
 * @param index Non-negative element index.
 * @param element_size Positive element extent in bytes.
 * @param required_align Required target alignment, or zero for no check.
 * @param access_mode Read/write mode and optional `_RT_ACCESS_UNTRACKED_OK`.
 * @param loc_file Source file of the indexed access site.
 * @param loc_line Source line of the indexed access site.
 *
 * @return Validated target address; panics on an invalid index or access.
 */
static void *_rt_check_index_ptr_site_slow(_rt_ptr_site *site, void *base_ptr, l0_int index, l0_int element_size, l0_int required_align, int access_mode, const char *loc_file, int loc_line) {
    if (base_ptr == NULL) {
        _rt_panic_invalid_access("null pointer access", base_ptr, loc_file, loc_line);
    }

    size_t elem_size = _rt_index_element_size(element_size);
    size_t index_offset = _rt_index_offset(index, elem_size);
    size_t need_align = _rt_required_align(required_align);
    int mode = _rt_index_access_mode(access_mode);

    _rt_alloc_record *owner = _rt_alloc_table_lookup(base_ptr);
#ifndef L0_RT_CHECK_BASIC
    if (owner == NULL) {
        owner = _rt_alloc_tree_find_containing(base_ptr, 1);
    }
#endif
    if (owner == NULL) {
#ifdef L0_RT_CHECK_BASIC
        {
#else
        if (_rt_index_allows_untracked(access_mode)) {
#endif
            if (site) site->owner = NULL;
            uintptr_t base_addr = (uintptr_t)base_ptr;
            if (index_offset > UINTPTR_MAX - base_addr) {
                _rt_panic_invalid_access("pointer index outside allocation", base_ptr, loc_file, loc_line);
            }
            void *target = (void *)(base_addr + index_offset);
            _rt_check_ptr_align(target, need_align, loc_file, loc_line);
            return target;
        }
        _rt_panic_invalid_access("unregistered pointer index base", base_ptr, loc_file, loc_line);
    }
    if (owner->state != _RT_ALLOC_LIVE) {
        _rt_alloc_record_cold *owner_cold = _rt_rec_cold(owner);
        _rt_panic_fmt(
            "runtime error: use after drop/free\n  pointer: %p\n  allocated at: %s:%d\n  released at: %s:%d\n  accessed at: %s:%d",
            base_ptr,
            owner_cold->alloc_file ? owner_cold->alloc_file : "<unknown>",
            owner_cold->alloc_line,
            owner_cold->drop_file ? owner_cold->drop_file : "<unknown>",
            owner_cold->drop_line,
            loc_file ? loc_file : "<unknown>",
            loc_line
        );
    }

    size_t base_offset = 0;
    if (!_rt_range_contains(owner->base, owner->size, base_ptr, 1, &base_offset)) {
        _rt_panic_invalid_access("pointer index base outside allocation", base_ptr, loc_file, loc_line);
    }

    /* Two-step subtraction form: folding this into one containment check on
     * index_offset + elem_size could wrap size_t, so bound each term against
     * the remaining capacity instead. The first comparison guarantees the
     * second subtraction cannot underflow. */
    if (index_offset > owner->size - base_offset ||
        elem_size > owner->size - base_offset - index_offset) {
        _rt_panic_invalid_access("pointer index outside allocation", base_ptr, loc_file, loc_line);
    }

    uintptr_t owner_addr = (uintptr_t)owner->base;
    size_t target_offset = base_offset + index_offset;
    if (target_offset > UINTPTR_MAX - owner_addr) {
        _rt_panic_invalid_access("pointer index outside allocation", base_ptr, loc_file, loc_line);
    }

    void *target = (void *)(owner_addr + target_offset);
    _rt_check_ptr_align(target, need_align, loc_file, loc_line);
    _rt_check_record_writeable(owner, target, mode, loc_file, loc_line);
    _rt_ptr_site_store(site, owner);
    return target;
}

/**
 * Validate the allocation base, extent, and alignment before object cleanup.
 *
 * This first phase does not change allocation state; generated cleanup runs
 * before `_rt_drop_finish_impl` performs the release.
 *
 * Unchecked builds return the pointer unchanged without validating ownership, extent, or alignment.
 *
 * @param ptr Pointer supplied to `drop`; null is accepted as a no-op.
 * @param required_size Required pointee extent; zero requests one byte.
 * @param required_align Required pointee alignment, or zero for no check.
 * @param loc_file Source file of the drop site.
 * @param loc_line Source line of the drop site.
 *
 * @return `ptr` when valid, or null when `ptr` is null; panics otherwise.
 */
static void *_rt_drop_begin_impl(
    void *ptr,
    l0_int required_size,
    l0_int required_align,
    const char *loc_file,
    int loc_line
) {
    if (ptr == NULL) {
        return NULL;
    }

    size_t need_size = _rt_required_size(required_size);
    size_t need_align = _rt_required_align(required_align);

    _rt_alloc_record *rec = _rt_alloc_table_lookup(ptr);
    if (rec == NULL) {
#ifndef L0_RT_CHECK_BASIC
        if (_rt_alloc_tree_find_containing(ptr, 1) != NULL) {
            _rt_trace_invalid_drop(ptr, loc_file, loc_line);
            _rt_panic_invalid_drop("pointer is not an allocation base", ptr, loc_file, loc_line);
        }
#endif
        _rt_trace_invalid_drop(ptr, loc_file, loc_line);
        _rt_panic_invalid_drop("unregistered pointer", ptr, loc_file, loc_line);
    }
    _rt_alloc_record_cold *cold = _rt_rec_cold(rec);
    if (rec->mem_kind != _RT_MEM_NEW) {
        const char *reason = "pointer was not allocated by new";
        if (rec->mem_kind == _RT_MEM_ARC) reason = "ARC-managed memory is not droppable";
        else if (rec->mem_kind == _RT_MEM_STATIC) reason = "static memory is not droppable";
        else if (rec->mem_kind == _RT_MEM_FOREIGN) reason = "foreign memory is not runtime-owned";
        _rt_trace_invalid_drop(ptr, loc_file, loc_line);
        _rt_panic_invalid_drop(reason, ptr, loc_file, loc_line);
    }
    if (rec->state != _RT_ALLOC_LIVE) {
        _rt_trace_invalid_drop(ptr, loc_file, loc_line);
        _rt_panic_fmt(
            "runtime error: double drop\n  pointer: %p\n  first dropped at: %s:%d\n  second dropped at: %s:%d",
            ptr,
            cold->drop_file ? cold->drop_file : "<unknown>",
            cold->drop_line,
            loc_file ? loc_file : "<unknown>",
            loc_line
        );
    }
    if (need_size > rec->size) {
        _rt_trace_invalid_drop(ptr, loc_file, loc_line);
        _rt_panic_invalid_drop("drop pointee exceeds allocation size", ptr, loc_file, loc_line);
    }
    if (!_rt_ptr_is_aligned(ptr, need_align)) {
        _rt_trace_invalid_drop(ptr, loc_file, loc_line);
        _rt_panic_invalid_drop("misaligned drop pointer", ptr, loc_file, loc_line);
    }
    return ptr;
}

/**
 * Validate a pointer derived from a tracked parent allocation.
 *
 * Unregistered parents defer validation to the eventual access site.
 *
 * Unchecked builds return the derived pointer unchanged without validation.
 *
 * @param derived Derived pointer to validate; null is returned unchanged.
 * @param parent_base Parent pointer used to locate the tracked allocation.
 * @param size Required derived extent; zero requests one byte.
 * @param align Required derived alignment, or zero for no check.
 * @param loc_file Source file of the derivation site.
 * @param loc_line Source line of the derivation site.
 *
 * @return `derived` when valid or deferred; panics on a definite violation.
 */
static void *_rt_validate_derived_ptr(void *derived, void *parent_base, l0_int size, l0_int align, const char *loc_file, int loc_line) {
    if (derived == NULL || parent_base == NULL) {
        return derived;
    }

    size_t required_size = _rt_required_size(size);
    size_t required_align = _rt_required_align(align);

    _rt_alloc_record *parent = _rt_alloc_table_lookup(parent_base);
#ifndef L0_RT_CHECK_BASIC
    if (parent == NULL) {
        parent = _rt_alloc_tree_find_containing(parent_base, 1);
    }
#endif
    if (parent == NULL) {

        /* Unregistered parent storage: leave validation to the access site. */
        return derived;
    }
    if (parent->state != _RT_ALLOC_LIVE) {
        _rt_panic_invalid_access("stale derived pointer access", parent_base, loc_file, loc_line);
    }
    if (!_rt_range_contains(parent->base, parent->size, derived, required_size, NULL)) {
        _rt_panic_invalid_access("derived pointer outside parent allocation", derived, loc_file, loc_line);
    }
    if (!_rt_ptr_is_aligned(derived, required_align)) {
        _rt_panic_invalid_access("misaligned derived pointer", derived, loc_file, loc_line);
    }
    return derived;
}

/* L0_RT_UNCHECKED */
#else

/**
 * Register one raw runtime-owned allocation for checked pointer operations.
 *
 * Unchecked builds leave the pointer and tracker state unchanged.
 *
 * @param ptr Allocation base; a null pointer is ignored.
 * @param size Allocation extent in bytes; zero is tracked as one byte.
 * @param align Allocation alignment metadata.
 * @param type_id Reserved runtime type identifier.
 * @param loc_file Source file of the allocation site.
 * @param loc_line Source line of the allocation site.
 */
static void _rt_track_alloc_record(void *ptr, size_t size, size_t align, uint32_t type_id, const char *loc_file, int loc_line) {
    (void)ptr; (void)size; (void)align; (void)type_id; (void)loc_file; (void)loc_line;
}

/**
 * Reclassify a live tracked raw allocation as storage created by `new`.
 *
 * Checked builds panic unless the non-null pointer names a live raw allocation. Unchecked builds
 * perform no tracking.
 *
 * @param ptr Allocation base to promote; a null pointer is ignored.
 */
static void _rt_promote_new_alloc(void *ptr) {
    (void)ptr;
}

/**
 * Lazily register ARC-managed string storage as a read-only tracked record.
 *
 * Idempotent: repeated exposure of the same live block is a no-op, so
 * `rt_string_bytes_ptr` may call this on every invocation.
 *
 * Unchecked builds perform no tracking and do not change storage ownership.
 *
 * @param ptr ARC payload base; null and existing tracked bases are ignored.
 * @param size Payload extent including any terminator; zero is tracked as one byte.
 */
static void _rt_track_arc_bytes(void *ptr, size_t size) {
    (void)ptr; (void)size;
}

/**
 * Remove ARC allocation metadata without releasing the ARC payload.
 *
 * Unchecked builds perform no tracking and do not free the payload.
 *
 * @param ptr Tracked ARC allocation base; null or untracked pointers are
 *     ignored.
 */
static void _rt_untrack_arc_alloc(void *ptr) {
    (void)ptr;
}

/**
 * Lazily register one static byte span as read-only tracked storage.
 *
 * An existing tracked base makes the operation a no-op. Full checked mode
 * also ignores a span already contained by tracked storage.
 *
 * Unchecked builds perform no tracking and do not change storage ownership.
 *
 * @param ptr Static span base; a null pointer is ignored.
 * @param size Static span extent; zero is tracked as one byte.
 */
static void _rt_track_static_bytes(const void *ptr, size_t size) {
    (void)ptr; (void)size;
}

/**
 * Register externally owned storage with the checked pointer runtime.
 *
 * Repeating an identical live registration is a no-op. Registration does not
 * transfer ownership; unregister the range before its external lifetime ends.
 *
 * Checked builds reject conflicting registrations, invalid ranges, and overlaps detectable in
 * the selected check mode. All modes reject null bases, non-positive extents, and invalid
 * boolean flags. Unchecked mode stores no registration.
 *
 * @param ptr Exact storage base pointer.
 * @param bytes Positive accessible extent in bytes.
 * @param read_only Whether checked writes must be rejected.
 */
void rt_register_foreign(void *ptr, l0_int bytes, l0_bool read_only) {
    if (ptr == NULL) {
        _rt_panic("rt_register_foreign: null pointer");
    }
    if (bytes <= 0) {
        _rt_panic("rt_register_foreign: invalid byte extent");
    }
    if (read_only != 0 && read_only != 1) {
        _rt_panic("rt_register_foreign: invalid read-only flag");
    }
}

/**
 * Remove a foreign-storage registration without freeing its payload.
 *
 * Checked builds panic unless the pointer is an exact live foreign base. Unchecked mode accepts
 * any non-null pointer without tracking; all modes reject null.
 *
 * @param ptr Exact base pointer passed to `rt_register_foreign`.
 */
void rt_unregister_foreign(void *ptr) {
    if (ptr == NULL) {
        _rt_panic("rt_unregister_foreign: null pointer");
    }
}

/**
 * Release one tracked raw allocation.
 *
 * Checked mode retains the allocation in quarantine for stale-pointer
 * diagnostics; unchecked mode releases it immediately.
 *
 * @param ptr Raw allocation base; a null pointer is ignored.
 * @param loc_file Source file of the release site.
 * @param loc_line Source line of the release site.
 * @param op_name Operation name used in invalid-release diagnostics.
 */
static void _rt_release_tracked_alloc(void *ptr, const char *loc_file, int loc_line, const char *op_name) {
    (void)loc_file; (void)loc_line; (void)op_name;
    free(ptr);
}

/**
 * Reallocate tracked raw storage while preserving checked-runtime history.
 *
 * The checked implementation allocates and tracks a replacement, copies the
 * shared byte extent, and quarantines the original allocation.
 *
 * @param ptr Live raw allocation base, or null to allocate new storage.
 * @param new_size Requested replacement extent in bytes.
 * @param loc_file Source file of the reallocation site.
 * @param loc_line Source line of the reallocation site.
 *
 * @return Replacement allocation, or null when allocation fails.
 */
static void *_rt_realloc_tracked_alloc(void *ptr, size_t new_size, const char *loc_file, int loc_line) {
    (void)loc_file; (void)loc_line;
    return realloc(ptr, new_size);
}

/**
 * Validate the allocation base, extent, and alignment before object cleanup.
 *
 * This first phase does not change allocation state; generated cleanup runs
 * before `_rt_drop_finish_impl` performs the release.
 *
 * Unchecked builds return the pointer unchanged without validating ownership, extent, or alignment.
 *
 * @param ptr Pointer supplied to `drop`; null is accepted as a no-op.
 * @param required_size Required pointee extent; zero requests one byte.
 * @param required_align Required pointee alignment, or zero for no check.
 * @param loc_file Source file of the drop site.
 * @param loc_line Source line of the drop site.
 *
 * @return `ptr` when valid, or null when `ptr` is null; panics otherwise.
 */
static void *_rt_drop_begin_impl(
    void *ptr,
    l0_int required_size,
    l0_int required_align,
    const char *loc_file,
    int loc_line
) {
    (void)required_size; (void)required_align; (void)loc_file; (void)loc_line;
    return ptr;
}

/**
 * Validate a pointer derived from a tracked parent allocation.
 *
 * Unregistered parents defer validation to the eventual access site.
 *
 * Unchecked builds return the derived pointer unchanged without validation.
 *
 * @param derived Derived pointer to validate; null is returned unchanged.
 * @param parent_base Parent pointer used to locate the tracked allocation.
 * @param size Required derived extent; zero requests one byte.
 * @param align Required derived alignment, or zero for no check.
 * @param loc_file Source file of the derivation site.
 * @param loc_line Source line of the derivation site.
 *
 * @return `derived` when valid or deferred; panics on a definite violation.
 */
static void *_rt_validate_derived_ptr(void *derived, void *parent_base, l0_int size, l0_int align, const char *loc_file, int loc_line) {
    (void)parent_base; (void)size; (void)align; (void)loc_file; (void)loc_line;
    return derived;
}

/* L0_RT_UNCHECKED */
#endif

/**
 * Complete object drop by quarantining or freeing its allocation.
 *
 * @param ptr Live `new` allocation base; null is accepted as a no-op.
 * @param loc_file Source file of the drop site.
 * @param loc_line Source line of the drop site.
 */
static void _rt_drop_finish_impl(void *ptr, const char *loc_file, int loc_line) {
    if (ptr == NULL) {
        _RT_TRACE_MEM("op=drop ptr=%p action=noop-null loc=\"%s\":%d", ptr, loc_file, loc_line);
        return;
    }

#ifndef L0_RT_UNCHECKED
    _rt_alloc_record *rec = _rt_alloc_table_lookup(ptr);
    if (rec == NULL || rec->state != _RT_ALLOC_LIVE || rec->mem_kind != _RT_MEM_NEW) {
        _rt_trace_invalid_drop(ptr, loc_file, loc_line);
        _rt_panic_invalid_drop("drop finish without live new allocation", ptr, loc_file, loc_line);
    }
    _RT_TRACE_MEM("op=drop ptr=%p action=free loc=\"%s\":%d", ptr, loc_file, loc_line);
    _rt_quarantine_alloc_record(rec, _rt_rec_cold(rec), loc_file, loc_line);
#else
    _RT_TRACE_MEM("op=drop ptr=%p action=free loc=\"%s\":%d", ptr, loc_file, loc_line);
    free(ptr);
#endif
}
#ifdef L0_TRACE_MEMORY

/**
 * Allocate and track zero-initialized storage for a `new` expression.
 *
 * @param bytes Positive allocation extent in bytes.
 * @param _loc_file Generated C file containing the allocation site.
 * @param _loc_line Generated C line containing the allocation site.
 *
 * @return Newly allocated object storage; panics on invalid size or failure.
 */
static void *_rt_alloc_obj_impl(l0_int bytes, const char *_loc_file, int _loc_line) {
    if (bytes <= 0) {
        _rt_panic("new: invalid allocation size");
    }

    void *ptr = _rt_calloc_impl(1, bytes, _loc_file, _loc_line);
    if (ptr == NULL) {
        _rt_free_impl(ptr, _loc_file, _loc_line);
        _RT_TRACE_MEM("op=new_alloc bytes=%d ptr=%p action=panic-oom loc=\"%s\":%d", (int)bytes, ptr, _loc_file, _loc_line);
        _rt_panic("new: out of memory");
    }

    _rt_promote_new_alloc(ptr);
    _RT_TRACE_MEM("op=new_alloc bytes=%d ptr=%p action=ok loc=\"%s\":%d", (int)bytes, ptr, _loc_file, _loc_line);
    return ptr;
}
#define _rt_alloc_obj(bytes) _rt_alloc_obj_impl((bytes), __FILE__, __LINE__)
#else

/**
 * Allocate and track zero-initialized storage for a `new` expression.
 *
 * @param bytes Positive allocation extent in bytes.
 *
 * @return Newly allocated object storage; panics on invalid size or failure.
 */
static void *_rt_alloc_obj(l0_int bytes) {
    if (bytes <= 0) {
        _rt_panic("new: invalid allocation size");
    }

    void *ptr = rt_calloc(1, bytes);
    if (ptr == NULL) {
        rt_free(ptr);
        _RT_TRACE_MEM("op=new_alloc bytes=%d ptr=%p action=panic-oom", (int)bytes, ptr);
        _rt_panic("new: out of memory");
    }

    _rt_promote_new_alloc(ptr);
    _RT_TRACE_MEM("op=new_alloc bytes=%d ptr=%p action=ok", (int)bytes, ptr);
    return ptr;
}
#endif

/* =========================================================================
 * Runtime support for hashing (using SipHash-1-3)
 * ========================================================================= */

/**
 * Final mixing function for 32-bit hashes (MurmurHash3 fmix32).
 *
 * @param x Current hash.
 *
 * @return Mixed hash.
 */
static inline uint32_t _rt_fmix32(uint32_t x) {
    x ^= x >> 16;
    x *= 0x85ebca6bu;
    x ^= x >> 13;
    x *= 0xc2b2ae35u;
    x ^= x >> 16;
    return x;
}

/**
 * Fold a 64-bit hash into a 32-bit hash with final mixing.
 *
 * @param h 64-bit hash.
 *
 * @return 32-bit hash.
 */
static inline uint32_t _rt_fold_u64_to_u32_fmix(uint64_t h) {
    uint32_t x = (uint32_t)(h ^ (h >> 32));
    return _rt_fmix32(x);
}

typedef uint8_t _rt_siphash_key_t[16];
typedef uint8_t _rt_siphash_tag8_t[8];

/* Type tags for L0 runtime type identification */
static const _rt_siphash_tag8_t _l0_sh_tag_bool   = { 0, 'b', 'o', 'o', 'l' };
static const _rt_siphash_tag8_t _l0_sh_tag_byte   = { 0, 'i', 'n', 't', 8 };
static const _rt_siphash_tag8_t _l0_sh_tag_int    = { 0, 'i', 'n', 't', 32 };
static const _rt_siphash_tag8_t _l0_sh_tag_string = { 0, 's', 't', 'r', 'i', 'n', 'g' };
static const _rt_siphash_tag8_t _l0_sh_tag_data   = { 0, 'd', 'a', 't', 'a' };

/* Flag bits for hash functions */

/* option */
#define _L0_TAG_OPT 0x80

/* pointer */
#define _L0_TAG_PTR 0x40

/* enum */
#define _L0_TAG_ENUM 0x20

/* struct */
#define _L0_TAG_STRUCT 0x10

/* absent optional */
#define _L0_TAG_ABSENT 0x08

/**
 * Default (debug) SipHash key for L0 runtime.
 * In production, it will be randomized at runtime to prevent hash-flooding attacks.
 */
static _rt_siphash_key_t _rt_sh_key = {
    0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07,
    0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F
};

/**
 * Internal helper to hash data with a given 8-byte tag and flags.
 *
 * @param tag8 8-byte tag.
 * @param flags Flags.
 * @param data Pointer to data.
 * @param len Data length.
 * @param key SipHash key.
 *
 * @return 32-bit hash.
 */
static l0_int _rt_hash_tag8(const _rt_siphash_tag8_t tag8,
                            const uint8_t flags,
                            const void *data, size_t len,
                            const _rt_siphash_key_t key)
{

    /* compute SipHash-1-3 */
    uint64_t hash = siphash13_tag8_bf(tag8, flags, data, len, key);
    return _rt_fold_u64_to_u32_fmix(hash);
}

/* Hash functions for basic types */

/**
 * Hash a boolean value with the runtime bool tag.
 *
 * @param value Boolean value to hash.
 * @param flags Type-shaping flags mixed into the hash domain.
 *
 * @return 32-bit hash.
 */
static l0_int _rt_hash_bool(l0_bool value, const uint8_t flags) {
    return _rt_hash_tag8(_l0_sh_tag_bool, flags, &value, sizeof(l0_bool), _rt_sh_key);
}

/**
 * Hash a byte value with the runtime byte tag.
 *
 * @param value Byte value to hash.
 * @param flags Type-shaping flags mixed into the hash domain.
 *
 * @return 32-bit hash.
 */
static l0_int _rt_hash_byte(l0_byte value, const uint8_t flags) {
    return _rt_hash_tag8(_l0_sh_tag_byte, flags, &value, sizeof(l0_byte), _rt_sh_key);
}

/**
 * Hash an integer value with the runtime int tag.
 *
 * @param value Integer value to hash.
 * @param flags Type-shaping flags mixed into the hash domain.
 *
 * @return 32-bit hash.
 */
static l0_int _rt_hash_int(l0_int value, const uint8_t flags) {
    return _rt_hash_tag8(_l0_sh_tag_int, flags, &value, sizeof(l0_int), _rt_sh_key);
}

/**
 * Hash a string's byte contents with the runtime string tag.
 *
 * @param str String value to hash.
 * @param flags Type-shaping flags mixed into the hash domain.
 *
 * @return 32-bit hash.
 */
static l0_int _rt_hash_string(l0_string str, const uint8_t flags) {
    const char *str_data = _rt_string_bytes(str);
    l0_int str_len = rt_strlen(str);
    return _rt_hash_tag8(_l0_sh_tag_string, flags, str_data, (size_t)str_len, _rt_sh_key);
}

/**
 * Hash an arbitrary byte sequence with the runtime data tag.
 *
 * @param data Pointer to the byte sequence.
 * @param size Size of `data` in bytes.
 * @param flags Type-shaping flags mixed into the hash domain.
 *
 * @return 32-bit hash.
 */
static l0_int _rt_hash_data(void *data, l0_int size, const uint8_t flags) {
    return _rt_hash_tag8(_l0_sh_tag_data, flags, data, (size_t)size, _rt_sh_key);
}

/* =========================================================================
 * User-exposed hash functions
 * ========================================================================= */

/**
 * Hash a boolean value.
 *
 * L0 signature: `extern func rt_hash_bool(value: bool) -> int;`
 *
 * @param value Boolean value.
 *
 * @return 32-bit hash.
 */
l0_int rt_hash_bool(l0_bool value) {
    return _rt_hash_bool(value, 0);
}

/**
 * Hash a byte value.
 *
 * L0 signature: `extern func rt_hash_byte(value: byte) -> int;`
 *
 * @param value Byte value.
 *
 * @return 32-bit hash.
 */
l0_int rt_hash_byte(l0_byte value) {
    return _rt_hash_byte(value, 0);
}

/**
 * Hash an integer value.
 *
 * L0 signature: `extern func rt_hash_int(value: int) -> int;`
 *
 * @param value Integer value.
 *
 * @return 32-bit hash.
 */
l0_int rt_hash_int(l0_int value) {
    return _rt_hash_int(value, 0);
}

/**
 * Hash a string value.
 *
 * L0 signature: `extern func rt_hash_string(value: string) -> int;`
 *
 * @param value L0 string.
 *
 * @return 32-bit hash.
 */
l0_int rt_hash_string(l0_string value) {
    return _rt_hash_string(value, 0);
}

/**
 * Hash raw bytes.
 *
 * Panics if data is null or size is negative.
 *
 * L0 signature: `extern func rt_hash_data(data: void*, size: int) -> int;`
 *
 * @param data Pointer to data.
 * @param size Data size.
 *
 * @return 32-bit hash.
 */
l0_int rt_hash_data(void *data, l0_int size) {
    if (size < 0) {
        _rt_panic("rt_hash_data: negative size");
    }
    if (data == NULL) {
        _rt_panic("rt_hash_data: null data pointer");
    }
    return _rt_hash_data(data, size, 0);
}

/**
 * Hash an optional boolean value.
 *
 * Semantic members are copied into a zeroed byte representation before hashing.
 *
 * L0 signature: `extern func rt_hash_opt_bool(opt: bool?) -> int;`
 *
 * @param opt Optional bool.
 *
 * @return 32-bit hash.
 */
l0_int rt_hash_opt_bool(l0_opt_bool opt) {
    uint8_t canonical[sizeof(l0_opt_bool)] = {0};
    l0_bool has_value = opt.has_value ? 1 : 0;
    memcpy(canonical + offsetof(l0_opt_bool, has_value), &has_value, sizeof(has_value));
    if (has_value) {
        memcpy(canonical + offsetof(l0_opt_bool, value), &opt.value, sizeof(opt.value));
    }
    uint8_t flags = _L0_TAG_OPT;
    return _rt_hash_data(canonical, sizeof(canonical), flags);
}

/**
 * Hash an optional byte value.
 *
 * Semantic members are copied into a zeroed byte representation before hashing.
 *
 * L0 signature: `extern func rt_hash_opt_byte(opt: byte?) -> int;`
 *
 * @param opt Optional byte.
 *
 * @return 32-bit hash.
 */
l0_int rt_hash_opt_byte(l0_opt_byte opt) {
    uint8_t canonical[sizeof(l0_opt_byte)] = {0};
    l0_bool has_value = opt.has_value ? 1 : 0;
    memcpy(canonical + offsetof(l0_opt_byte, has_value), &has_value, sizeof(has_value));
    if (has_value) {
        memcpy(canonical + offsetof(l0_opt_byte, value), &opt.value, sizeof(opt.value));
    }
    uint8_t flags = _L0_TAG_OPT;
    return _rt_hash_data(canonical, sizeof(canonical), flags);
}

/**
 * Hash an optional integer value.
 *
 * Semantic members are copied into a zeroed byte representation before hashing.
 *
 * L0 signature: `extern func rt_hash_opt_int(opt: int?) -> int;`
 *
 * @param opt Optional int.
 *
 * @return 32-bit hash.
 */
l0_int rt_hash_opt_int(l0_opt_int opt) {
    uint8_t canonical[sizeof(l0_opt_int)] = {0};
    l0_bool has_value = opt.has_value ? 1 : 0;
    memcpy(canonical + offsetof(l0_opt_int, has_value), &has_value, sizeof(has_value));
    if (has_value) {
        memcpy(canonical + offsetof(l0_opt_int, value), &opt.value, sizeof(opt.value));
    }
    uint8_t flags = _L0_TAG_OPT;
    return _rt_hash_data(canonical, sizeof(canonical), flags);
}

/**
 * Hash an optional string value with presence-sensitive domain separation.
 *
 * Optional presence participates in the hash input domain.
 * An absent optional hashes empty contents with the optional and absent flags.
 *
 * L0 signature: `extern func rt_hash_opt_string(opt: string?) -> int;`
 *
 * @param opt Optional string.
 *
 * @return 32-bit hash.
 */
l0_int rt_hash_opt_string(l0_opt_string opt) {
    if (opt.has_value) {
        return _rt_hash_string(opt.value, _L0_TAG_OPT);
    }
    return _rt_hash_string(L0_STRING_EMPTY, _L0_TAG_OPT | _L0_TAG_ABSENT);
}

/**
 * Hash a pointer address.
 *
 * Note: this hashes the pointer value (address), not the data it points to.
 * Panics if ptr is null.
 *
 * L0 signature: `extern func rt_hash_ptr(ptr: void*) -> int;`
 *
 * @param ptr Pointer.
 *
 * @return 32-bit hash.
 */
l0_int rt_hash_ptr(void *ptr) {
    if (ptr == NULL) {
        _rt_panic("rt_hash_ptr: null pointer");
    }
    uint8_t flags = _L0_TAG_PTR;
    return _rt_hash_data(&ptr, sizeof(void*), flags);
}

/**
 * Hash an optional pointer address.
 *
 * Note: this hashes the pointer value (address), not the data it points to.
 * Panics if opt is empty (null pointer).
 *
 * L0 signature: `extern func rt_hash_opt_ptr(opt: void*?) -> int;`
 *
 * @param opt Pointer.
 *
 * @return 32-bit hash.
 */
l0_int rt_hash_opt_ptr(void *opt) {
    if (opt == NULL) {
        _rt_panic("rt_hash_opt_ptr: unwrap of empty optional");
    }
    uint8_t flags = _L0_TAG_OPT | _L0_TAG_PTR;
    return _rt_hash_data(&opt, sizeof(void*), flags);
}

/* =========================================================================
 * End of L0 Runtime
 * ========================================================================= */

/* L0_RUNTIME_H */
#endif
