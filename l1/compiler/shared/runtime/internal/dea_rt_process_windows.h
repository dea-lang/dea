/*
 * SPDX-License-Identifier: MIT OR Apache-2.0
 * Copyright (c) 2026 gwz
 */

/**
 * Size or encode one quoted argument using the Windows CRT backslash rules.
 *
 * @param word Terminated native argument.
 * @param out Destination with sufficient capacity, or NULL to measure.
 * @return Number of code units including the surrounding quotes.
 */
static size_t proc_quote(const wchar_t *word, wchar_t *out) {
    size_t units = 1;
    if (out) out[0] = L'"';
    for (;;) {
        size_t slashes = 0;
        while (*word == L'\\') { slashes++; word++; }
        if (!*word || *word == L'"') slashes = 2 * slashes + (*word == L'"');
        if (out) wmemset(out + units, L'\\', slashes);
        units += slashes;
        if (!*word) break;
        if (out) out[units] = *word;
        word++;
        units++;
    }
    if (out) out[units] = L'"';
    return units + 1;
}

/**
 * Encode an argv vector using the Windows CRT backslash and quote rules.
 *
 * @param argv Native arguments with an executable path as the first word.
 * @param error Receives allocation or native command length failure.
 * @return Writable terminated CreateProcessW command line.
 */
static wchar_t *proc_command(ProcList *argv, FsError *error) {
    size_t units = 0;
    for (size_t i = 0; i < argv->count; i++) {
        units += proc_quote(argv->items[i], NULL) + (i != 0);
        if (units >= 32767) { *error = rt_os_error_from_win32(ERROR_FILENAME_EXCED_RANGE); return NULL; }
    }
    wchar_t *line = malloc((units + 1) * sizeof(*line));
    if (!line) { *error = fs_error(DEA_OS_ERROR_OUT_OF_MEMORY); return NULL; }
    wchar_t *out = line;
    for (size_t i = 0; i < argv->count; i++) {
        if (i) *out++ = L' ';
        out += proc_quote(argv->items[i], out);
    }
    *out = 0;
    return line;
}

/**
 * Order Windows environment entries by case-insensitive Unicode name.
 *
 * @param left First pointer in the environment vector.
 * @param right Second pointer in the environment vector.
 * @return Negative, zero or positive as required by qsort.
 */
static int proc_env_order(const void *left, const void *right) {
    const wchar_t *a = *(const wchar_t *const *)left, *b = *(const wchar_t *const *)right;
    const wchar_t *ae = wcschr(a + (*a == '='), '='), *be = wcschr(b + (*b == '='), '=');
    return CompareStringOrdinal(a, ae ? (int)(ae-a) : -1, b, be ? (int)(be-b) : -1, TRUE) - CSTR_EQUAL;
}

/**
 * Encode the explicit environment as a sorted, double-NUL-terminated block.
 *
 * @param envp Owned environment vector (ordering may change).
 * @param error Receives allocation or size failure.
 * @return Owned Unicode environment block.
 */
static wchar_t *proc_env_block(ProcList *envp, FsError *error) {
    size_t units = 2;
    for (size_t i = 0; i < envp->count; i++) {
        size_t n = wcslen(envp->items[i]) + 1;
        if (n > SIZE_MAX / sizeof(wchar_t) - units) { *error = fs_error(DEA_OS_ERROR_FILE_TOO_LARGE); return NULL; }
        units += n;
    }
    wchar_t *block = calloc(units, sizeof(*block)), *out = block;
    if (!block) { *error = fs_error(DEA_OS_ERROR_OUT_OF_MEMORY); return NULL; }
    qsort(envp->items, envp->count, sizeof(*envp->items), proc_env_order);
    for (size_t i = 0; i < envp->count; i++) {
        size_t n = wcslen(envp->items[i]) + 1;
        memcpy(out, envp->items[i], n * sizeof(*out));
        out += n;
    }
    return block;
}

/**
 * Duplicate the selected stream into a temporary inheritable handle.
 *
 * @param i Standard stream index.
 * @param route Prepared inherit, null, or file selection.
 * @param copy Receives an owned inheritable handle.
 * @return Captured preparation outcome.
 */
static FsError proc_child_handle(int i, ProcRoute route, HANDLE *copy) {
    if (route.kind == 1) {
        SECURITY_ATTRIBUTES sa = {sizeof(sa), NULL, TRUE};
        *copy = CreateFileW(L"NUL", i ? GENERIC_WRITE : GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
                            &sa, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
        return *copy == INVALID_HANDLE_VALUE ? fs_native_error() : fs_error(0);
    }
    static const DWORD standards[] = {STD_INPUT_HANDLE, STD_OUTPUT_HANDLE, STD_ERROR_HANDLE};
    DeaFile *file = route.kind == 3 ? (DeaFile *)route.file : NULL;
    HANDLE src = file ? file->handle : GetStdHandle(standards[i]);
    if (!src || src == INVALID_HANDLE_VALUE) return fs_error(DEA_OS_ERROR_INVALID_HANDLE);
    DWORD access = file && file->append && i ? FILE_APPEND_DATA | SYNCHRONIZE : 0;
    if (!DuplicateHandle(GetCurrentProcess(), src, GetCurrentProcess(), copy, access, TRUE,
                         access ? 0 : DUPLICATE_SAME_ACCESS)) return fs_native_error();
    return fs_error(0);
}

/**
 * Launch using a Unicode environment and an explicit three-handle inheritance list.
 *
 * @param owner Receives the native process handle on success.
 * @param id Receives the widened public process identifier.
 * @param argv Native arguments including the anchored image path.
 * @param envp Optional explicit child environment.
 * @param dir Optional child directory.
 * @param routes Three prepared stream selections.
 * @return Captured preparation or launch outcome.
 */
static FsError proc_launch(ProcOwner *owner, dea_long *id, ProcList *argv, ProcList *envp,
                           const wchar_t *dir, ProcRoute routes[3]) {
    FsError error = {0};
    wchar_t *command = proc_command(argv, &error), *environment = NULL;
    HANDLE handles[3] = {NULL, NULL, NULL};
    STARTUPINFOEXW si = {0};
    PROCESS_INFORMATION pi = {0};
    SIZE_T bytes = 0;
    int initialized = 0;
    if (!command) return error;
    if (envp->items && !(environment = proc_env_block(envp, &error))) goto done;
    for (int i = 0; i < 3; i++) {
        error = proc_child_handle(i, routes[i], &handles[i]);
        if (!fs_status(error).ok) goto done;
    }
    InitializeProcThreadAttributeList(NULL, 1, 0, &bytes);
    if (!bytes) { error = fs_native_error(); goto done; }
    si.lpAttributeList = malloc(bytes);
    if (!si.lpAttributeList) { error = fs_error(DEA_OS_ERROR_OUT_OF_MEMORY); goto done; }
    if (!InitializeProcThreadAttributeList(si.lpAttributeList, 1, 0, &bytes)) { error = fs_native_error(); goto done; }
    initialized = 1;
    if (!UpdateProcThreadAttribute(si.lpAttributeList, 0, PROC_THREAD_ATTRIBUTE_HANDLE_LIST,
                                   handles, sizeof(handles), NULL, NULL)) { error = fs_native_error(); goto done; }
    si.StartupInfo.cb = sizeof(si);
    si.StartupInfo.dwFlags = STARTF_USESTDHANDLES;
    si.StartupInfo.hStdInput = handles[0];
    si.StartupInfo.hStdOutput = handles[1];
    si.StartupInfo.hStdError = handles[2];
    if (!CreateProcessW(argv->items[0], command, NULL, NULL, TRUE,
                        EXTENDED_STARTUPINFO_PRESENT | CREATE_UNICODE_ENVIRONMENT,
                        environment, dir, &si.StartupInfo, &pi)) { error = fs_native_error(); goto done; }
    owner->process = pi.hProcess;
    *id = (dea_long)pi.dwProcessId;
    CloseHandle(pi.hThread);
done:
    if (initialized) DeleteProcThreadAttributeList(si.lpAttributeList);
    free(si.lpAttributeList);
    for (int i = 0; i < 3; i++) if (handles[i] && handles[i] != INVALID_HANDLE_VALUE) CloseHandle(handles[i]);
    free(command);
    free(environment);
    return error;
}
