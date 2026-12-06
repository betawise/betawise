#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")/../.." && pwd)
make --no-print-directory -s -C "$root/os3k" build/version.h
work=$(mktemp -d /tmp/betawise-console.XXXXXX)
trap 'rm -rf -- "$work"' EXIT
cc -std=c99 -fno-builtin -Wall -Wextra -I"$root/os3k/build" -I"$root/os3k" \
    "$root/tests/console/console.c" "$root/os3k/os3k_stdlib.c" "$root/os3k/os3k_console_input.c" "$root/os3k/os3k_console_keys.c" "$root/os3k/os3k_format.c" -o "$work/console"
"$work/console"
echo "PASS ordinary console streams and keyboard input"
cc -std=c99 -fno-builtin -Wall -Wextra -I"$root/os3k/build" -I"$root/os3k" \
    "$root/tests/console/readline.c" "$root/applets/MicroPython/readline_display.c" -o "$work/readline"
"$work/readline"
echo "PASS direct readline row boundaries and exact-tail erasing"
