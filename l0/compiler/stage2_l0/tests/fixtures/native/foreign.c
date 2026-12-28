/*
 * SPDX-License-Identifier: MIT OR Apache-2.0
 * Copyright (c) 2026 gwz
 */

#include <stdint.h>
#include <stdio.h>

/**
 * Flush one event marker even if the next operation aborts.
 *
 * @param marker ASCII digit to record as an integer.
 * @return The marker for use in an operand.
 */
int32_t fixture_event(int32_t marker) {
    putchar('0' + marker);
    fflush(stdout);
    return marker;
}

/**
 * Supply a borrow that does not belong to the runtime allocator.
 *
 * @return Writable static storage valid for the process lifetime.
 */
int32_t *fixture_foreign(void) {
    static int32_t values[2] = {7, 8};
    return values;
}
