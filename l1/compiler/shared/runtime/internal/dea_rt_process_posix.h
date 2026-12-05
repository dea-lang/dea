/*
 * SPDX-License-Identifier: MIT OR Apache-2.0
 * Copyright (c) 2026 gwz
 */

/**
 * Launch with file actions restricted to the three selected standard streams.
 *
 * @param owner Receives the native child identifier on success.
 * @param id Receives the widened public process identifier.
 * @param argv Terminated native argument vector, including the anchored executable.
 * @param envp Optional replacement environment.
 * @param dir Optional child directory.
 * @param routes Three prepared inherit, null or file selections.
 * @return Captured preparation or spawn outcome.
 */
static FsError proc_launch(ProcOwner *owner, dea_long *id, ProcList *argv, ProcList *envp,
                           const char *dir, ProcRoute routes[3]) {
    posix_spawnattr_t attr;
    posix_spawn_file_actions_t actions;
    int copies[3] = {-1, -1, -1};
    struct sigaction action;
    if (sigaction(SIGCHLD, NULL, &action) < 0) return fs_native_error();
    if (action.sa_handler == SIG_IGN || (action.sa_flags & SA_NOCLDWAIT))
        return fs_error(DEA_OS_ERROR_UNSUPPORTED);
    int rc = posix_spawnattr_init(&attr);
    if (rc) return rt_os_error_from_errno(rc);
    rc = posix_spawn_file_actions_init(&actions);
    if (rc) { posix_spawnattr_destroy(&attr); return rt_os_error_from_errno(rc); }
#ifdef __APPLE__
    rc = posix_spawnattr_setflags(&attr, POSIX_SPAWN_CLOEXEC_DEFAULT);
#endif
#if defined(__APPLE__) && __ENVIRONMENT_MAC_OS_X_VERSION_MIN_REQUIRED__ >= 260000
    if (!rc && dir) rc = posix_spawn_file_actions_addchdir(&actions, dir);
#else
    if (!rc && dir) rc = posix_spawn_file_actions_addchdir_np(&actions, dir);
#endif
    for (int i = 0; !rc && i < 3; i++) {
        if (routes[i].kind == 1) {
            rc = posix_spawn_file_actions_addopen(&actions, i, "/dev/null", i ? O_WRONLY : O_RDONLY, 0);
        } else {
            int source = routes[i].kind == 0 ? i : ((DeaFile *)routes[i].file)->fd;
            copies[i] = fcntl(source, F_DUPFD_CLOEXEC, 3);
            if (copies[i] < 0) rc = errno;
            else rc = posix_spawn_file_actions_adddup2(&actions, copies[i], i);
        }
    }
#ifndef __APPLE__
    if (!rc) rc = posix_spawn_file_actions_addclosefrom_np(&actions, 3);
#endif
    if (!rc) rc = posix_spawn(&owner->pid, argv->items[0], &actions, &attr,
                               argv->items, envp->items ? envp->items : proc_parent_environment());
    for (int i = 0; i < 3; i++) if (copies[i] >= 0) close(copies[i]);
    posix_spawn_file_actions_destroy(&actions);
    posix_spawnattr_destroy(&attr);
    if (rc) return rt_os_error_from_errno(rc);
    *id = (dea_long)owner->pid;
    return fs_error(0);
}
