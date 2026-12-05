/* SPDX-License-Identifier: MIT
 * Non-reentrant gamma sign state; explicit lgamma_r callers keep their own. */
static int os3k_math_signgam;
int *__signgam(void) { return &os3k_math_signgam; }
