/*
 * SPDX-License-Identifier: MIT OR Apache-2.0
 * Copyright (c) 2026 gwz
 */

#include <stdint.h>

/**
 * Supply a borrow that does not belong to the runtime allocator.
 *
 * @return Writable static storage valid for the process lifetime.
 */
int32_t *fixture_foreign(void) {
    static int32_t value = 7;
    return &value;
}
