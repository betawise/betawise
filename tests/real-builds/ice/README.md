# MicroPython m68k GCC ICE investigation

**Target qualification:** the crashes below are from CE `m68k-unknown-elf`.
[Ubuntu CI comparison](ubuntu-ci/README.md) shows that Ubuntu GCC 13.3
`m68k-linux-gnu` compiles both reproducers and the complete unchanged VM.
The Linux target disables strict alignment and avoids the crashing path.
These are target-specific findings, not blanket GCC-major-version failures.

Two independent backend failures are reproducible without MicroPython, headers,
RTL dumps, the assembly adapter, or the linker. Optimization eligibility is
unchanged: no production tool or applet source is modified by these probes.

| Reproducer, `-m68000 -malign-int -Os` | GCC 13.1–13.4 | GCC 14.1–14.4 | GCC 15.1–15.3 | GCC 16.1–16.2 |
| --- | --- | --- | --- | --- |
| `gcc13-libcall.c`: `int f(int x) { return x / 3; }` | ICE | compiles | compiles | compiles |
| `gcc16-char-call.c`: forward one variable `char` argument | compiles | compiles | compiles | ICE |

`matrix.results.json` records all 26 checks, exact request hashes, raw capture
locations, exit codes, and diagnostics. `interpreter-clean-probes.json` one
directory above records the original complete-VM failures. These are compile
results, not executable or Neo acceptance passes.

Run the matrix offline from the repository root (requires retained captures):

```sh
python3 tests/real-builds/ice/run.py tests/real-builds/ice/matrix.json --verify
```

Add `--fetch` to permit missing Godbolt requests. All API filters are disabled;
these reduced requests deliberately omit all RTL dump options. Specs also retain
the reduction and flag-control experiments. Never silently use a local compiler
or another remote compiler version for a failed request.

## GCC 13: compiler-generated runtime calls

The VM failure at `MP_CODE_STATE_EXC_SP_IDX_FROM_PTR` reduces to pointer
subtraction between 12-byte exception-stack records, and then to integer division
by three. Multiplication and soft-float division can also trigger the crash.
The backtrace reaches `assign_temp` from `emit_push_insn` through
`emit_library_call_value_1`.

This matches [GCC PR target/111279](https://gcc.gnu.org/pipermail/gcc-bugs/2023-September/834959.html):
the library-call expander supplies `NULL_TREE` where the misaligned stack-copy
path needs a valid argument type. The
[January 2024 upstream changelog](https://gcc.gnu.org/pipermail/libstdc%2B%2B-cvs/2024q1/040904.html)
records the fix in GCC 14. Comparing the official 13.4 and 14.1 source tags gives
the two relevant hunks in `patches/gcc13-valid-libcall-type.patch`. It replaces the
null type in `calls.cc` and the recursive word-push path in `expr.cc` with
`lang_hooks.types.type_for_mode`.

That patch is a backport candidate, **not a locally rebuilt/tested compiler**.
The Godbolt GCC 13 releases remain blocked. A typed explicit `__divsi3` call
compiles, but replacing this one operation would leave the other implicit
runtime calls exposed; no such partial workaround is enabled.

## GCC 16: promoted narrow arguments

Even a single variable `char` argument causes an `emit_move_insn` ICE in the
expand pass. `controls16.results.json` tests alignment, optimization, and widening
controls. Constant arguments and an `int` callee parameter compile.

The likely compiler fault is in the insufficiently aligned argument-copy path:
`assign_temp(type, ...)` uses the source type, while the value being copied has
an ABI-promoted machine mode. This is an inference from the source and reduction,
not a debugger-confirmed diagnosis. `patches/gcc16-promoted-argument-candidate.patch`
allocates the temporary using the passed machine mode; it needs a compiler build,
GCC regression tests, and executable ABI/packed-access tests before adoption.

A narrow source workaround, changing the private VM helper
`build_slice_stack_allocated(byte op, ...)` to `int op`, compiles the complete VM
on both GCC 16 versions with the original flags and RTL capture enabled. See
`widen-vm.results.json` and `probe_widen_vm.py`. This does not establish that the
whole interpreter can build: other calls may encounter the same compiler bug.
`probe_widen_build.py` tests the full 16.1 build diagnostically, restores the
staged VM source in `finally`, and records `widen-build.results.json`. It never
changes production source or claims acceptance. The full build fails next in
`malloc.c:m_realloc_maybe`, forwarding a variable `bool` to `gc_realloc`, with
the same `emit_move_insn` expansion ICE. The one-helper workaround is therefore
not adopted. The staged VM source was restored and its original hash verified.

## Rejected workarounds and qualification boundary

- `-mno-strict-align` compiles both reproducers but emits `move.l 1(%a0),%d0`
  for a packed member (`alignment.json` and retained assembly). That odd-address
  longword access is unsuitable for the 68000; the flag is not enabled.
- Removing `-malign-int` changes the C data-layout ABI. Targeting 68020 changes
  the instruction set. Neither is a compatible workaround.
- m68k ignores the attempted function target attribute/pragma, with warnings.
- Disabling inlining, tree SRA, sibling calls, or frame-pointer omission does
  not resolve the reduced failures. `-maccumulate-outgoing-args` is unsupported.

The saved production GCC version gate remains in force. The matrix does not
qualify GCC 13 or 16 optimizations, and compiler patch candidates do not alter
optimization eligibility. A repaired compiler must first compile the entire
interpreter with unchanged CPU/ABI flags, then pass the existing executable
corpus and deterministic local Neo acceptance suites (including exact traceback
frames). Godbolt's stock compiler binaries cannot be patched by this client.
