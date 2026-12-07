/*
 * SPDX-License-Identifier: MIT OR Apache-2.0
 * Copyright (c) 2026 gwz
 */

/**
 * @file dea_rt_process.h
 * Direct child execution and blocking pipes. Included by dea_rt_io.c.
 */
#ifndef DEA_RT_PROCESS_H
#define DEA_RT_PROCESS_H

typedef struct __deaM3sys7processS6RtPipe ProcPipe;
typedef struct __deaM3sys7processS9RtStrings ProcStrings;
typedef struct __deaM3sys7processS7RtRoute ProcRoute;
typedef struct __deaM3sys7processS7RtChild ProcChild;
typedef struct __deaM3sys7processS6RtExit ProcExit;

#if defined(_WIN32)
#define PROC_TEXT(s) L##s
#define proc_chr wcschr
#define proc_dup _wcsdup
#define PROC_PATH_SEP L';'
#else
#include <signal.h>
#include <spawn.h>
#if defined(__APPLE__)
#include <crt_externs.h>
#include <mach-o/dyld.h>
#define proc_environ (*_NSGetEnviron())
#else
extern char **environ;
#define proc_environ environ
#endif
#define PROC_TEXT(s) s
#define proc_chr strchr
#define proc_dup strdup
#define PROC_PATH_SEP ':'
#endif

typedef struct {
#if defined(_WIN32)
    HANDLE process;
#else
    pid_t pid;
#endif
    ProcExit status;
} ProcOwner;

/**
 * Create an anonymous pipe for the selected writer owner.
 *
 * @param parent_writer Whether runtime writes must suppress SIGPIPE on this endpoint.
 * @return Two native file wrappers or a captured failure.
 */
static ProcPipe proc_pipe_create(int parent_writer) {
    ProcPipe out = {0};
    DeaFile *r = rt_alloc(sizeof(*r)), *w = rt_alloc(sizeof(*w));
    if (!r || !w) {
        out.error = fs_error(DEA_OS_ERROR_OUT_OF_MEMORY);
    } else {
        memset(r, 0, sizeof(*r));
        memset(w, 0, sizeof(*w));
#if defined(_WIN32)
        r->access = GENERIC_READ;
        w->access = GENERIC_WRITE;
        r->positional = w->positional = INVALID_HANDLE_VALUE;
        if (!CreatePipe(&r->handle, &w->handle, NULL, 0)) out.error = fs_native_error();
#else
        int fd[2];
#if defined(__linux__)
        if (pipe2(fd, O_CLOEXEC) < 0) out.error = fs_native_error();
#else
        if (pipe(fd) < 0) out.error = fs_native_error();
        else if (fcntl(fd[0], F_SETFD, FD_CLOEXEC) < 0 || fcntl(fd[1], F_SETFD, FD_CLOEXEC) < 0 ||
                 (parent_writer && fcntl(fd[1], F_SETNOSIGPIPE, 1) < 0)) {
            out.error = fs_native_error();
            close(fd[0]);
            close(fd[1]);
        }
#endif
        if (fs_status(out.error).ok) {

            /* Preserve a closed standard descriptor when preparing multiple child routes. */
            for (int i = 0; i < 2; i++) {
                if (fd[i] >= 3) continue;
                int copy = fcntl(fd[i], F_DUPFD_CLOEXEC, 3);
                if (copy < 0) {
                    out.error = fs_native_error();
                    close(fd[0]);
                    close(fd[1]);
                    break;
                }
                close(fd[i]);
                fd[i] = copy;
            }
            if (fs_status(out.error).ok) { r->fd = fd[0]; w->fd = fd[1]; }
        }
#endif
        if (fs_status(out.error).ok) {
            w->pipe_writer = parent_writer;
            out.reader = r;
            out.writer = w;
            return out;
        }
    }
    if (r) rt_free(r);
    if (w) rt_free(w);
    return out;
}

/**
 * Create an anonymous pipe with separately owned endpoints.
 *
 * @return Two native file wrappers or a captured failure.
 */
ProcPipe rt_pipe_create(void) {
    return proc_pipe_create(1);
}

/**
 * Anchor an owned native path while preserving its executable alias.
 *
 * @param native Owned spelling or NULL.
 * @param error Captured selection failure.
 * @return Absolute spelling or captured failure.
 */
static FsPath proc_absolute(FsChar *native, FsError error) {
    FsPath path = fs_path_result(native, error);
    if (!path.ok) return path;
    FsPath result = rt_fs_absolute(path.value);
    rt_string_release(path.value);
    return result;
}

#if defined(_WIN32)

/**
 * Check execute access to a disk file or a Windows App Execution Alias.
 *
 * @param path Native candidate spelling with an accepted image suffix.
 * @return Success or the captured access or inspection error.
 */
static FsError proc_check_image(const wchar_t *path) {
    DWORD access = FILE_EXECUTE | FILE_READ_ATTRIBUTES;
    DWORD share = FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE;
    HANDLE target = CreateFileW(path, access, share, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    int check_alias = 0;
    if (target == INVALID_HANDLE_VALUE) {
        DWORD code = GetLastError();
        if (code != ERROR_CANT_ACCESS_FILE) return rt_os_error_from_win32(code);

        /* CreateProcessW interprets app execution aliases without traversing them as files. */
        check_alias = 1;
        target = CreateFileW(path, access, share, NULL, OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT, NULL);
        if (target == INVALID_HANDLE_VALUE) return fs_native_error();
    }
    FsError error = {0};
    FILE_ATTRIBUTE_TAG_INFO info;
    SetLastError(ERROR_SUCCESS);
    DWORD type = GetFileType(target);
    if (type == FILE_TYPE_UNKNOWN && GetLastError() != ERROR_SUCCESS)
        error = fs_native_error();
    else if (type != FILE_TYPE_DISK)
        error = fs_error(DEA_OS_ERROR_PERMISSION_DENIED);
    else if (!GetFileInformationByHandleEx(target, FileAttributeTagInfo, &info, sizeof(info)))
        error = fs_native_error();
    else if (info.FileAttributes & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_DEVICE))
        error = fs_error(DEA_OS_ERROR_PERMISSION_DENIED);
    else if (check_alias && (!(info.FileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) ||
                             info.ReparseTag != IO_REPARSE_TAG_APPEXECLINK))
        error = rt_os_error_from_win32(ERROR_CANT_ACCESS_FILE);
    if (!CloseHandle(target) && fs_status(error).ok) error = fs_native_error();
    return error;
}
#endif

/**
 * Test a candidate and apply the Windows native-image suffix policy.
 *
 * @param spelling Owned spelling consumed by this call.
 * @param error Receives the native or policy rejection.
 * @return Owned successful spelling or NULL.
 */
static FsChar *proc_candidate(FsChar *spelling, FsError *error) {
#if defined(_WIN32)
    FsChar *base = spelling, *dot;
    for (FsChar *p = spelling; *p; ++p) if (*p == L'/' || *p == L'\\' || *p == L':') base = p + 1;
    dot = wcsrchr(base, L'.');
    if (!dot) {
        size_t n = wcslen(spelling);
        FsChar *extended = realloc(spelling, (n + 5) * sizeof(*extended));
        if (!extended) { *error = fs_error(DEA_OS_ERROR_OUT_OF_MEMORY); free(spelling); return NULL; }
        spelling = extended;
        wcscpy(spelling + n, L".exe");
    } else if (_wcsicmp(dot, L".exe") && _wcsicmp(dot, L".com")) {
        *error = fs_error(DEA_OS_ERROR_INVALID_INPUT);
        free(spelling);
        return NULL;
    }
    *error = proc_check_image(spelling);
    if (fs_status(*error).ok) return spelling;
#else
    struct stat info;
    if (stat(spelling, &info) < 0) *error = fs_native_error();
    else if (!S_ISREG(info.st_mode)) *error = fs_error(DEA_OS_ERROR_PERMISSION_DENIED);
    else if (faccessat(AT_FDCWD, spelling, X_OK, AT_EACCESS) < 0) *error = fs_native_error();
    else return spelling;
#endif
    free(spelling);
    return NULL;
}

/**
 * Copy the parent PATH in its native encoding, distinguishing absent and empty.
 *
 * @param error Receives NotFound for absence or a captured read/allocation error.
 * @return Owned search list or NULL.
 */
static FsChar *proc_search_path(FsError *error) {
#if defined(_WIN32)
    DWORD capacity = 256;
    for (;;) {
        wchar_t *path = malloc((size_t)capacity * sizeof(*path));
        if (!path) break;
        SetLastError(ERROR_SUCCESS);
        DWORD length = GetEnvironmentVariableW(L"PATH", path, capacity);
        if (!length) {
            DWORD code = GetLastError();
            if (code == ERROR_SUCCESS) { path[0] = 0; return path; }
            free(path);
            *error = code == ERROR_ENVVAR_NOT_FOUND ? fs_error(DEA_OS_ERROR_NOT_FOUND) : rt_os_error_from_win32(code);
            return NULL;
        }
        if (length < capacity) return path;
        free(path);
        capacity = length;
    }
#else
    const char *path = getenv("PATH");
    if (!path) { *error = fs_error(DEA_OS_ERROR_NOT_FOUND); return NULL; }
    char *copy = proc_dup(path);
    if (copy) return copy;
#endif
    *error = fs_error(DEA_OS_ERROR_OUT_OF_MEMORY);
    return NULL;
}

/**
 * Find an executable using the parent environment.
 *
 * @param name Explicit path or bare program name.
 * @return Anchored alias spelling or a captured failure.
 */
FsPath rt_process_find(dea_string name) {
    FsError error = {0};
    FsChar *program = fs_path(name, &error);
    if (!program) return fs_path_result(NULL, error);
    int explicit_path = proc_chr(program, '/') != NULL;
#if defined(_WIN32)
    explicit_path |= wcspbrk(program, L"\\:") != NULL;
#endif
    if (explicit_path) {
        FsChar *found = proc_candidate(program, &error);
        return proc_absolute(found, error);
    }
    FsError missing = fs_error(DEA_OS_ERROR_NOT_FOUND);
    FsChar *roots = proc_search_path(&missing), *found = NULL;
    for (FsChar *root = roots; root;) {
        FsChar *next = proc_chr(root, PROC_PATH_SEP);
        if (next) *next++ = 0;
        FsChar *candidate = fs_join(*root ? root : PROC_TEXT("."), program, &error);
        if (candidate) found = proc_candidate(candidate, &error);
        if (found) break;
        if (error.kind == DEA_OS_ERROR_PERMISSION_DENIED) missing = error;
        else if (error.kind != DEA_OS_ERROR_NOT_FOUND && error.kind != DEA_OS_ERROR_NOT_DIRECTORY) {
            missing = error;
            break;
        }
        root = next;
    }
    free(roots);
    free(program);
    return proc_absolute(found, found ? fs_error(0) : missing);
}

/**
 * Discover the executable image of the calling process.
 *
 * @return Host-reported path or a captured failure.
 */
FsPath rt_process_current(void) {
    FsError error = {0};
    for (size_t cap = 256; cap <= INT32_MAX; cap *= 2) {
        FsChar *path = malloc(cap * sizeof(*path));
        if (!path) return fs_path_result(NULL, fs_error(DEA_OS_ERROR_OUT_OF_MEMORY));
#if defined(_WIN32)
        DWORD n = GetModuleFileNameW(NULL, path, (DWORD)cap);
        if (n && n < cap) return proc_absolute(path, error);
        if (!n) error = fs_native_error();
#elif defined(__APPLE__)
        uint32_t size = (uint32_t)cap;
        if (_NSGetExecutablePath(path, &size) == 0) return proc_absolute(path, error);
#else
        ssize_t n = readlink("/proc/self/exe", path, cap);
        if (n >= 0 && (size_t)n < cap) { path[n] = 0; return proc_absolute(path, error); }
        if (n < 0) error = fs_native_error();
#endif
        free(path);
        if (!fs_status(error).ok) return fs_path_result(NULL, error);
    }
    return fs_path_result(NULL, fs_error(DEA_OS_ERROR_FILE_TOO_LARGE));
}

typedef struct {
    FsChar **items;
    size_t count;
} ProcList;

#if !defined(_WIN32)

/**
 * Borrow a terminated vector even when the host has cleared its environment.
 *
 * @return Current parent environment or an empty vector.
 */
static char **proc_parent_environment(void) {
    static char *empty[] = {NULL};
    char **parent = proc_environ;
    return parent ? parent : empty;
}
#endif

/**
 * Release every converted argument or environment entry.
 *
 * @param list Partly or completely constructed vector.
 */
static void proc_list_free(ProcList *list) {
    for (size_t i = 0; i < list->count; i++) free(list->items[i]);
    free(list->items);
}

/**
 * Convert a borrowed Dea string to terminated native storage, permitting empty arguments.
 *
 * @param value Borrowed string which may not contain embedded NUL.
 * @param error Receives a conversion or allocation failure.
 * @return Owned native spelling or NULL.
 */
static FsChar *proc_word(dea_string value, FsError *error) {
    if (rt_strlen(value)) return fs_path(value, error);
    FsChar *empty = calloc(1, sizeof(*empty));
    if (!empty) *error = fs_error(DEA_OS_ERROR_OUT_OF_MEMORY);
    return empty;
}

/**
 * Compare environment keys according to the host's variable naming rules.
 *
 * @param a First terminated environment entry.
 * @param b Second terminated environment entry.
 * @return Nonzero for the same key.
 */
static int proc_same_key(const FsChar *a, const FsChar *b) {
    const FsChar *ae = proc_chr(a + (*a == '='), '='), *be = proc_chr(b + (*b == '='), '=');
    if (!ae || !be || ae - a != be - b) return 0;
#if defined(_WIN32)
    return CompareStringOrdinal(a, (int)(ae-a), b, (int)(be-b), TRUE) == CSTR_EQUAL;
#else
    return !memcmp(a, b, (size_t)(ae-a));
#endif
}

/**
 * Copy the inherited environment when requested and apply ordered overrides.
 *
 * @param list Receives owned terminated environment entries, including partial work on failure.
 * @param env Borrowed Dea name=value entries.
 * @param replace Whether to omit inherited variables.
 * @return Captured conversion, validation or allocation failure.
 */
static FsError proc_environment(ProcList *list, ProcStrings env, int replace) {
    FsError error = {0};
    size_t inherited = 0;
#if defined(_WIN32)
    wchar_t *block = replace ? NULL : GetEnvironmentStringsW();
    if (!replace && !block) return fs_native_error();
    for (wchar_t *p = block; p && *p; p += wcslen(p) + 1) inherited++;
#else
    char **parent = proc_parent_environment();
    if (!replace) while (parent[inherited]) inherited++;
#endif
    list->items = calloc(inherited + (size_t)env.count + 1, sizeof(*list->items));
    if (!list->items) error = fs_error(DEA_OS_ERROR_OUT_OF_MEMORY);
#if defined(_WIN32)
    const wchar_t *entry = block;
#endif
    for (size_t i = 0; i < inherited && fs_status(error).ok; i++) {
#if defined(_WIN32)
        FsChar *copy = proc_dup(entry);
        entry += wcslen(entry) + 1;
#else
        FsChar *copy = proc_dup(parent[i]);
#endif
        if (!copy) error = fs_error(DEA_OS_ERROR_OUT_OF_MEMORY);
        else list->items[list->count++] = copy;
    }
#if defined(_WIN32)
    if (block) FreeEnvironmentStringsW(block);
#endif
    for (int i = 0; i < env.count && fs_status(error).ok; i++) {
        FsChar *entry_value = proc_word(((dea_string *)env.data)[i], &error);
        if (!entry_value) break;
        if (!*entry_value || *entry_value == '=' || !proc_chr(entry_value, '=')) {
            free(entry_value);
            return fs_error(DEA_OS_ERROR_INVALID_INPUT);
        }
        size_t kept = 0;
        for (size_t j = 0; j < list->count; j++) {
            if (proc_same_key(list->items[j], entry_value)) free(list->items[j]);
            else list->items[kept++] = list->items[j];
        }
        list->items[kept++] = entry_value;
        list->items[kept] = NULL;
        list->count = kept;
    }
    return error;
}

#if defined(_WIN32)
#include "dea_rt_process_windows.h"
#else
#include "dea_rt_process_posix.h"
#endif

/**
 * Launch a child with explicit argv and stream selection.
 *
 * @param program Anchored executable spelling used for argv[0].
 * @param args Borrowed arguments after argv[0].
 * @param env Borrowed name=value overrides, last value wins.
 * @param replace Start with an empty environment.
 * @param cwd Optional child working directory.
 * @param input Child stdin routing.
 * @param output Child stdout routing.
 * @param errout Child stderr routing.
 * @return Owned child and requested parent endpoints or a captured failure.
 */
ProcChild rt_process_spawn(dea_string program, ProcStrings args, ProcStrings env, dea_bool replace,
                           dea_opt_string cwd, ProcRoute input, ProcRoute output, ProcRoute errout) {
    ProcChild out = {0};
    ProcList argv = {0}, envp = {0};
    ProcRoute routes[] = {input, output, errout};
    void *child_ends[3] = {0}, *parent_ends[3] = {0};
    ProcOwner *owner = NULL;
    FsChar *dir = NULL;
    if (args.count < 0 || (args.count && !args.data) || env.count < 0 || (env.count && !env.data)) {
        out.error = fs_error(DEA_OS_ERROR_INVALID_INPUT);
        return out;
    }
    argv.items = calloc((size_t)args.count + 2, sizeof(*argv.items));
    owner = rt_alloc(sizeof(*owner));
    if (!owner || !argv.items) { out.error = fs_error(DEA_OS_ERROR_OUT_OF_MEMORY); goto done; }
    memset(owner, 0, sizeof(*owner));
    argv.items[0] = fs_path(program, &out.error);
    if (!argv.items[0]) goto done;
    argv.count = 1;
    for (int i = 0; i < args.count; i++) {
        FsChar *word = proc_word(((dea_string *)args.data)[i], &out.error);
        if (!word) goto done;
        argv.items[argv.count++] = word;
    }
    if (cwd.has_value && !(dir = fs_path(cwd.value, &out.error))) goto done;
    if (env.count || replace) {
        out.error = proc_environment(&envp, env, replace);
        if (!fs_status(out.error).ok) goto done;
    }
    for (int i = 0; i < 3; i++) {
        if (routes[i].kind == 2) {
            ProcPipe pair = proc_pipe_create(i == 0);
            if (!pair.reader) { out.error = pair.error; goto done; }
            routes[i].kind = 3;
            routes[i].file = child_ends[i] = i == 0 ? pair.reader : pair.writer;
            parent_ends[i] = i == 0 ? pair.writer : pair.reader;
        } else if (routes[i].kind == 3) {
            DeaFile *file = file_wrapper(routes[i].file);
            if (!file_live(file)) { out.error = fs_error(DEA_OS_ERROR_INVALID_HANDLE); goto done; }
#if defined(_WIN32)
            int compatible = (file->access & (i ? GENERIC_WRITE : GENERIC_READ)) != 0;
#else
            int flags = fcntl(file->fd, F_GETFL);
            if (flags < 0) { out.error = fs_native_error(); goto done; }
            int compatible = (flags & O_ACCMODE) != (i ? O_RDONLY : O_WRONLY);
#endif
            if (!compatible) { out.error = fs_error(DEA_OS_ERROR_INVALID_INPUT); goto done; }
        } else if (routes[i].kind != 0 && routes[i].kind != 1) {
            out.error = fs_error(DEA_OS_ERROR_INVALID_INPUT);
            goto done;
        }
    }
    out.error = proc_launch(owner, &out.id, &argv, &envp, dir, routes);
    if (fs_status(out.error).ok) {
        out.handle = owner;
        out.input = parent_ends[0];
        out.output = parent_ends[1];
        out.errout = parent_ends[2];
    }
done:
    for (int i = 0; i < 3; i++) {
        if (child_ends[i]) rt_file_free(child_ends[i]);
        if (!out.handle && parent_ends[i]) rt_file_free(parent_ends[i]);
    }
    if (!out.handle && owner) rt_free(owner);
    proc_list_free(&argv);
    proc_list_free(&envp);
    free(dir);
    return out;
}

/**
 * Observe and cache the termination status of a direct child.
 *
 * @param handle Live child wrapper.
 * @param block Wait until the child exits.
 * @return Running, cached exit status or captured failure.
 */
ProcExit rt_process_wait(void *handle, dea_bool block) {
    ProcOwner *owner = _rt_check_ptr_site(NULL, handle, sizeof(*owner), _RT_ALIGNOF(ProcOwner),
                                         _RT_ACCESS_WRITE, __FILE__, __LINE__);
    if (owner->status.state) return owner->status;
    ProcExit out = {0};
#if defined(_WIN32)
    DWORD rc = WaitForSingleObject(owner->process, block ? INFINITE : 0), code;
    if (rc == WAIT_TIMEOUT) return out;
    if (rc == WAIT_OBJECT_0 && GetExitCodeProcess(owner->process, &code)) {
        out.state = 1;
        out.code = (dea_long)code;
    } else { out.state = 3; out.error = fs_native_error(); }
#else
    int status;
    pid_t pid;
    do { pid = waitpid(owner->pid, &status, block ? 0 : WNOHANG); }
    while (block && pid > 0 && !WIFEXITED(status) && !WIFSIGNALED(status));
    if (pid == 0) return out;
    if (pid < 0) { out.state = 3; out.error = fs_native_error(); }
    else if (WIFEXITED(status)) { out.state = 1; out.code = WEXITSTATUS(status); }
    else if (WIFSIGNALED(status)) { out.state = 2; out.code = WTERMSIG(status); }
#endif
    if (out.state == 1 || out.state == 2) owner->status = out;
    return out;
}

/**
 * Request termination of a live direct child.
 *
 * @param handle Live child wrapper.
 * @param force Select forced termination.
 * @return Request outcome or a captured failure.
 */
FsStatus rt_process_signal(void *handle, dea_bool force) {
    ProcExit observed = rt_process_wait(handle, 0);
    if (observed.state == 3) return fs_status(observed.error);
    if (observed.state) return fs_status(fs_error(DEA_OS_ERROR_INVALID_HANDLE));
    ProcOwner *owner = handle;
#if defined(_WIN32)
    (void)force;
    if (!TerminateProcess(owner->process, 1)) return fs_status(fs_native_error());
#else
    if (kill(owner->pid, force ? SIGKILL : SIGTERM) < 0) return fs_status(fs_native_error());
#endif
    return fs_status(fs_error(0));
}

/**
 * Reap the child and consume its native wrapper.
 *
 * @param handle Owned child wrapper, consumed exactly once.
 * @return Final observation or captured failure.
 */
ProcExit rt_process_free(void *handle) {
    ProcExit result;
    do { result = rt_process_wait(handle, 1); }
    while (!result.state || (result.state == 3 && result.error.kind == DEA_OS_ERROR_INTERRUPTED));
#if defined(_WIN32)
    if (!CloseHandle(((ProcOwner *)handle)->process) && result.state != 3) {
        result.state = 3;
        result.error = fs_native_error();
    }
#endif
    rt_free(handle);
    return result;
}
#endif
