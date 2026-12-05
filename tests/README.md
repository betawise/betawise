# SDK and toolchain checks

`make check` checks native relaxation, placement, initialized-data fixups and
CRT execution, libgcc archive contents, all syscall ABI categories, public wire
layouts, direct pointer returns, six-byte result adapters, setjmp and errno.
`python3 tests/toolchain/check-images.py` independently validates the built
publication set; it never modifies target code or ELF files.

`python3 tests/toolchain/accept.py` runs all four MicroPython variants and Logo
against original Neo firmware with local deterministic screen readers. The
syscall coverage and ABI-boundary runners under `research/` exercise original
AS3000/Neo firmware with disposable flash/RAM. See
[toolchain/README.md](../toolchain/README.md) for prerequisites and commands.

`make -C tests clean` removes generated test builds and diagnostic caches.
`make clean-research` additionally removes `build/` directories under research,
skipping repository metadata and vendored upstream trees. Raw records and
captures are disposable; retain procedures, fixtures and brief summaries.

The RTL/layout/Python-converter experiment summaries are historical. Their
runners and conversion implementation are preserved at checkpoint `9739504`.
