/* SPDX-License-Identifier: MIT
 * Single-context math errno, private to each applet's A5-relative RAM. */
static int os3k_math_errno;
int *__errno(void) { return &os3k_math_errno; }
