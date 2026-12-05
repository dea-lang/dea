/*
 * SPDX-License-Identifier: MIT OR Apache-2.0
 * Copyright (c) 2026 gwz
 */

/**
 * @file native_probe.c
 * Check native process and pipe behavior and count resources across injected launch failures.
 */
#if defined(_WIN32)
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0602
#endif
#include <windows.h>
#else
#define _DARWIN_C_SOURCE 1
#define _GNU_SOURCE 1
#define _POSIX_C_SOURCE 200809L
#include <fcntl.h>
#include <dirent.h>
#include <spawn.h>
#include <signal.h>
#endif
#include "dea_rt.h"
#include <assert.h>

static int attempt, fail_at;

/**
 * Fail one selected acquisition during a launch attempt.
 *
 * @return True only at the selected ordinal.
 */
static int fault(void) {
    return ++attempt == fail_at;
}

#if defined(_WIN32)
static DWORD reparse_tag;

/**
 * Supply a controlled reparse tag for an executable that cannot be traversed.
 *
 * @param file Open native file handle.
 * @param kind Requested information class.
 * @param buffer Native result structure.
 * @param size Size of the result buffer in bytes.
 * @return Windows query result.
 */
static BOOL probe_file_information(HANDLE file, FILE_INFO_BY_HANDLE_CLASS kind, void *buffer, DWORD size) {
    if (reparse_tag && kind == FileAttributeTagInfo) {
        assert(size == sizeof(FILE_ATTRIBUTE_TAG_INFO));
        *(FILE_ATTRIBUTE_TAG_INFO *)buffer = (FILE_ATTRIBUTE_TAG_INFO){FILE_ATTRIBUTE_REPARSE_POINT, reparse_tag};
        return TRUE;
    }
    return GetFileInformationByHandleEx(file, kind, buffer, size);
}
#define GetFileInformationByHandleEx probe_file_information
#define CreateFileW(path, access, share, security, mode, flags, template_file) \
    (reparse_tag && !((flags) & FILE_FLAG_OPEN_REPARSE_POINT) ? \
     (SetLastError(ERROR_CANT_ACCESS_FILE), INVALID_HANDLE_VALUE) : \
     CreateFileW(path, access, share, security, mode, flags, template_file))
#define FAIL_HANDLE() (SetLastError(ERROR_TOO_MANY_OPEN_FILES), FALSE)
#define GetEnvironmentStringsW() (fault() ? (SetLastError(ERROR_NOT_ENOUGH_MEMORY), (wchar_t *)NULL) : GetEnvironmentStringsW())
#define _wcsdup(s) (fault() ? NULL : _wcsdup(s))
#define InitializeProcThreadAttributeList(...) (fault() ? FAIL_HANDLE() : InitializeProcThreadAttributeList(__VA_ARGS__))
#define CreatePipe(...) (fault() ? FAIL_HANDLE() : CreatePipe(__VA_ARGS__))
#define DuplicateHandle(...) (fault() ? FAIL_HANDLE() : DuplicateHandle(__VA_ARGS__))
#define UpdateProcThreadAttribute(...) (fault() ? FAIL_HANDLE() : UpdateProcThreadAttribute(__VA_ARGS__))
#define CreateProcessW(...) (fault() ? FAIL_HANDLE() : CreateProcessW(__VA_ARGS__))
#else
#define FAIL_FD() (errno = EMFILE, -1)
#define strdup(s) (fault() ? NULL : strdup(s))
#define fcntl(...) (fault() ? FAIL_FD() : fcntl(__VA_ARGS__))
#ifdef __APPLE__
#define pipe(fds) (fault() ? FAIL_FD() : pipe(fds))
#else
#define pipe2(fds, flags) (fault() ? FAIL_FD() : pipe2(fds, flags))
#endif
#define posix_spawnattr_init(...) (fault() ? ENOMEM : posix_spawnattr_init(__VA_ARGS__))
#define posix_spawnattr_setflags(...) (fault() ? EINVAL : posix_spawnattr_setflags(__VA_ARGS__))
#define posix_spawn_file_actions_init(...) (fault() ? ENOMEM : posix_spawn_file_actions_init(__VA_ARGS__))
#define posix_spawn_file_actions_addchdir_np(...) (fault() ? ENOENT : posix_spawn_file_actions_addchdir_np(__VA_ARGS__))
#define posix_spawn_file_actions_addchdir(...) (fault() ? ENOENT : posix_spawn_file_actions_addchdir(__VA_ARGS__))
#define posix_spawn_file_actions_addclosefrom_np(...) (fault() ? EMFILE : posix_spawn_file_actions_addclosefrom_np(__VA_ARGS__))
#define posix_spawn_file_actions_adddup2(...) (fault() ? EMFILE : posix_spawn_file_actions_adddup2(__VA_ARGS__))
#define posix_spawn(...) (fault() ? EMFILE : posix_spawn(__VA_ARGS__))
#endif

#define malloc(n) (fault() ? NULL : malloc(n))
#define calloc(n, s) (fault() ? NULL : calloc(n, s))
#define rt_alloc(n) (fault() ? NULL : rt_alloc(n))
#include "dea_rt_io.c"
#undef rt_alloc
#undef calloc
#undef malloc

/**
 * Count live descriptors or handles after all temporary launch resources were released.
 *
 * @return Host resource count.
 */
static long open_count(void) {
#if defined(_WIN32)
    DWORD count;
    assert(GetProcessHandleCount(GetCurrentProcess(), &count));
    return (long)count;
#else
#ifdef __APPLE__
    const char *path = "/dev/fd";
#else
    const char *path = "/proc/self/fd";
#endif
    DIR *dir = opendir(path);
    assert(dir);
    long count = 0;
    while (readdir(dir)) count++;
    closedir(dir);
    return count;
#endif
}

/**
 * Check native inheritance flags and preserve any SIGPIPE pending before a write.
 */
static void check_pipe(void) {
    ProcPipe pair = rt_pipe_create();
    assert(pair.reader && pair.writer);
    DeaFile *r = pair.reader, *w = pair.writer;
#if defined(_WIN32)
    DWORD flags;
    assert(GetHandleInformation(r->handle, &flags) && !(flags & HANDLE_FLAG_INHERIT));
    assert(GetHandleInformation(w->handle, &flags) && !(flags & HANDLE_FLAG_INHERIT));
#else
    assert(fcntl(r->fd, F_GETFD) & FD_CLOEXEC);
    assert(fcntl(w->fd, F_GETFD) & FD_CLOEXEC);
#endif
    rt_file_free(r);
#ifdef __linux__
    sigset_t mask, saved, pending;
    sigemptyset(&mask);
    sigaddset(&mask, SIGPIPE);
    assert(!pthread_sigmask(SIG_BLOCK, &mask, &saved));
    assert(!raise(SIGPIPE));
    char byte = 0;
    FileIo written = rt_file_write(w, &byte, 1);
    assert(written.state == DEA_IO_FAILED && written.error.kind == DEA_OS_ERROR_BROKEN_PIPE);
    assert(!sigpending(&pending) && sigismember(&pending, SIGPIPE));
    int sig;
    assert(!sigwait(&mask, &sig) && sig == SIGPIPE);
    assert(!pthread_sigmask(SIG_SETMASK, &saved, NULL));
#endif
    rt_file_free(w);
}

#if defined(__linux__)

/**
 * Close the last reader during a large write and retain the accepted prefix.
 */
static void check_partial_write(void) {
    ProcPipe pair = rt_pipe_create();
    assert(pair.reader && pair.writer);
    int read_fd = ((DeaFile *)pair.reader)->fd, write_fd = ((DeaFile *)pair.writer)->fd;
    int capacity = fcntl(write_fd, F_GETPIPE_SZ);
    assert(capacity > 0 && capacity < INT_MAX);
    size_t count = (size_t)capacity + 1;
    char *bytes = calloc(count, 1);
    assert(bytes);
    pid_t reader = fork();
    assert(reader >= 0);
    if (reader == 0) {
        close(write_fd);
        _exit(read(read_fd, bytes, 1) == 1 ? 0 : 1);
    }
    rt_file_free(pair.reader);
    sigset_t mask, saved, pending;
    sigemptyset(&mask);
    sigaddset(&mask, SIGPIPE);
    assert(!pthread_sigmask(SIG_BLOCK, &mask, &saved));
    FileIo written = rt_file_write(pair.writer, bytes, (dea_int)count);
    assert(written.state == DEA_IO_OK && written.count > 0 && (size_t)written.count < count);
    assert(!sigpending(&pending) && !sigismember(&pending, SIGPIPE));
    written = rt_file_write(pair.writer, bytes, 1);
    assert(written.state == DEA_IO_FAILED && written.error.kind == DEA_OS_ERROR_BROKEN_PIPE);
    assert(!pthread_sigmask(SIG_SETMASK, &saved, NULL));
    int status;
    assert(waitpid(reader, &status, 0) == reader && WIFEXITED(status) && WEXITSTATUS(status) == 0);
    rt_file_free(pair.writer);
    free(bytes);
}

/**
 * Check effective-ID lookup when the test host permits distinct real and effective IDs.
 */
static void check_effective_access(void) {
    if (getuid() != 0 || geteuid() != 0) return;
    char path[] = "process-execute-XXXXXX";
    int fd = mkstemp(path);
    assert(fd >= 0 && !fchmod(fd, 0100) && !close(fd));
    pid_t child = fork();
    assert(child >= 0);
    if (!child) {
        if (setreuid(65534, 0) < 0) _exit(errno == EPERM || errno == EINVAL ? 77 : 1);
        assert(access(path, X_OK) < 0 && errno == EACCES);
        FsError error = {0};
        char *found = proc_candidate(strdup(path), &error);
        assert(found && fs_status(error).ok);
        free(found);
        _exit(0);
    }
    int status;
    assert(waitpid(child, &status, 0) == child);
    assert(!unlink(path));
    assert(WIFEXITED(status) && (WEXITSTATUS(status) == 0 || WEXITSTATUS(status) == 77));
}
#endif

#if defined(_WIN32)

/**
 * Recognize an App Execution Alias while propagating other unhandled reparse tags.
 *
 * @param self Absolute path of the real disk image underlying the injected tag.
 */
static void check_execution_alias(dea_string self) {
    FsError error = {0};
    wchar_t *image = fs_path(self, &error);
    assert(image);
    reparse_tag = IO_REPARSE_TAG_APPEXECLINK;
    assert(fs_status(proc_check_image(image)).ok);
    reparse_tag = IO_REPARSE_TAG_SYMLINK;
    assert(proc_check_image(image).native_code == ERROR_CANT_ACCESS_FILE);
    reparse_tag = 0;
    free(image);
}
#else

/**
 * Launch with both inheritance and overrides from a cleared host environment.
 *
 * @param self Absolute path of this probe.
 */
static void check_empty_environment(dea_string self) {
    dea_string arg = DEA_STRING_CONST("env", 3), entry = DEA_STRING_CONST("PROBE=value", 11);
    ProcStrings args = {&arg, 1};
    ProcRoute null_route = {1, NULL};
    for (int override = 0; override <= 1; override++) {
        char **saved = proc_environ;
        proc_environ = NULL;
        ProcChild child = rt_process_spawn(self, args, (ProcStrings){&entry, override}, 0, DEA_OPT_STRING_NULL,
                                           null_route, null_route, null_route);
        proc_environ = saved;
        assert(child.handle);
        ProcExit status = rt_process_free(child.handle);
        assert(status.state == 1 && status.code == override);
    }
}

/**
 * Exercise the native child's broken-pipe behavior after closing its reader.
 *
 * @param self Absolute path of this probe.
 * @param stream Child output descriptor, either stdout or stderr.
 * @param supplied Whether to route an existing writer owned by the parent.
 */
static void check_child_writer(dea_string self, int stream, int supplied) {
    ProcRoute piped = {2, NULL}, null_route = {1, NULL}, output = piped;
    ProcPipe pair = {0};
    if (supplied) {
        pair = rt_pipe_create();
        assert(pair.reader && pair.writer);
        output = (ProcRoute){3, pair.writer};
    }
    dea_string modes[] = {DEA_STRING_CONST("stdout", 6), DEA_STRING_CONST("stderr", 6)};
    ProcStrings args = {&modes[stream - 1], 1};
    ProcChild child = rt_process_spawn(self, args, (ProcStrings){0}, 0, DEA_OPT_STRING_NULL, piped,
                                       stream == 1 ? output : null_route, stream == 2 ? output : null_route);
    assert(child.handle);
    rt_file_free(supplied ? pair.reader : (stream == 1 ? child.output : child.errout));
    char byte = 0;
    assert(rt_file_write(child.input, &byte, 1).count == 1);
    ProcExit status = rt_process_free(child.handle);
#if defined(__APPLE__)
    if (supplied) {
        assert(status.state == 1 && status.code == 42);
    } else
#endif
    {
        assert(status.state == 2 && status.code == SIGPIPE);
    }
    if (supplied) {
        assert(rt_file_write(pair.writer, &byte, 1).error.kind == DEA_OS_ERROR_BROKEN_PIPE);
        rt_file_free(pair.writer);
    }
    assert(rt_file_write(child.input, &byte, 1).error.kind == DEA_OS_ERROR_BROKEN_PIPE);
    rt_file_free(child.input);
}
#endif

/**
 * Exercise success and each allocation, pipe construction and native launch failure.
 *
 * @param argc Argument count; the spawned child receives one extra word.
 * @param argv Native argument vector.
 * @return Zero after every partial launch releases its host resources.
 */
int main(int argc, char **argv) {
#if !defined(_WIN32)
    if (argc == 2 && !strcmp(argv[1], "env")) {
        const char *entry = getenv("PROBE");
        if (getenv("PATH")) return 2;
        return entry ? (strcmp(entry, "value") ? 2 : 1) : 0;
    }
    if (argc == 2 && (!strcmp(argv[1], "stdout") || !strcmp(argv[1], "stderr"))) {
        char byte;
        assert(read(STDIN_FILENO, &byte, 1) == 1);
        assert(signal(SIGPIPE, SIG_DFL) != SIG_ERR);
        sigset_t mask;
        sigemptyset(&mask);
        sigaddset(&mask, SIGPIPE);
        assert(!sigprocmask(SIG_UNBLOCK, &mask, NULL));
        int fd = !strcmp(argv[1], "stdout") ? STDOUT_FILENO : STDERR_FILENO;
        return write(fd, &byte, 1) == -1 && errno == EPIPE ? 42 : 43;
    }
#else
    (void)argv;
#endif
    if (argc > 1) return 17;
    check_pipe();
    FsPath self = rt_process_current();
    assert(self.ok);
#if defined(__linux__)
    check_partial_write();
    check_effective_access();
#endif
#if defined(_WIN32)
    check_execution_alias(self.value);
#else
    check_empty_environment(self.value);
    for (int stream = 1; stream <= 2; stream++) {
        check_child_writer(self.value, stream, 0);
        check_child_writer(self.value, stream, 1);
    }
#endif
    dea_string arg = DEA_STRING_CONST("child", 5), entry = DEA_STRING_CONST("PROBE=value", 11);
    dea_opt_string cwd = {1, DEA_STRING_CONST(".", 1)};
    ProcStrings args = {&arg, 1}, env = {&entry, 1};
    ProcRoute piped = {2, NULL};
    long baseline = 0;
    int total = 0;
    for (int i = -1; i <= total; i++) {
        attempt = 0;
        fail_at = i;
        ProcChild child = rt_process_spawn(self.value, args, env, 0, cwd, piped, piped, piped);
        if (i <= 0) {
            assert(child.handle && child.input && child.output && child.errout);
            total = attempt;
            assert(total >= 12);
            rt_file_free(child.input);
            rt_file_free(child.output);
            rt_file_free(child.errout);
            ProcExit status = rt_process_free(child.handle);
            assert(status.state == 1 && status.code == 17);
            if (i < 0) baseline = open_count();
            else assert(open_count() == baseline);
        } else {
            assert(!child.handle && !child.input && !child.output && !child.errout);
            assert(!fs_status(child.error).ok);
            assert(open_count() == baseline);
        }
    }
#ifndef _WIN32
    struct sigaction ignored = {0}, saved;
    ignored.sa_handler = SIG_IGN;
    sigemptyset(&ignored.sa_mask);
    assert(!sigaction(SIGCHLD, &ignored, &saved));
    fail_at = 0;
    ProcChild unavailable = rt_process_spawn(self.value, args, env, 1, cwd, piped, piped, piped);
    assert(!unavailable.handle && unavailable.error.kind == DEA_OS_ERROR_UNSUPPORTED);
    assert(!sigaction(SIGCHLD, &saved, NULL));
    assert(open_count() == baseline);
#endif
    rt_string_release(self.value);
    return 0;
}
