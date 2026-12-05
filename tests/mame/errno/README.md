# Writable SDK errno qualification

From the workspace root, after building the default ELF toolchain:

```sh
python3 betawise/tests/qemu/errno.py
python3 betawise/tests/mame/errno/check.py
```

The first uses mock getter residue to check uncached lookup. The second runs the production C helper
and unchanged A-line stub against hash-checked AS3000 3.01, Neo 3.01 and
Neo 3.21 ROMs, each with Linux and default ELF compiler output. The test
executes ordinary, unrelaxed reference fallbacks from private RAM images.
It needs the local MAME binaries/ROM inventory, both cross toolchains,
qemu-m68k and pyelftools. --elf-prefix selects a different patched compiler build.

Assertions cover the writable errno lvalue, six full-width values including
negative values, readback through the original getter, pointer/alias identity,
compound assignment, register/stack preservation and surrounding RAM guards.
The original firmware errno is restored after each compiled probe. Readiness
uses the live A-line dispatcher/table and bounded state predicates, not a
fixed sleep. No display capture or model inference is involved.

All flash, RAM and configuration files are disposable; no saved session is
loaded. Diagnostics are removed by default; --output explicitly retains them.

Result: both tests pass for both compilers; all three original ROMs pass.
The SDK build, direct-pointer/aggregate ABI tests and native linker suite
(32 passes, one optional-math skip) also pass. Global libm remains disabled.
