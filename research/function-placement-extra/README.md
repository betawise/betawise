# Function placement research

The maintained result is the deterministic full placement search in `tools/`.
It is enabled by default; `OS3K_OPTIMIZE=objects` selects ordinary placement.
The commit contains the reproduction code, compact measured results and final
validation logs. Superseded search engines, binary snapshots, generated build
outputs and raw emulator sessions are disposable and are not retained here.

- [Measured full-search result and method](ORIGINAL-SEARCH.md)
- [Layout/rendering reuse measurements](CACHE-REUSE.md)
- [Canonical linker-layout comparison](LAYOUT-CONSOLIDATION.md)
- [Recorded sizes and timings](original-port/build-summary.json)
- [Original-search equivalence](original-port/validation.json)
- Final validation logs: [evidence/](evidence/)

## Reproduce with fresh inputs

Use the normal toolchain, pyelftools, and host C compiler. Build an ordinary
Extra image and its compiler records in the same checkout:

```sh
make -C os3k
make -C applets/MicroPython VARIANT=extra OS3K_OPTIMIZE=objects
python3 research/function-placement-extra/compare_original.py \
  applets/MicroPython/build/extra/MicroPython.elf /tmp/extra-comparison
```

Choose a nonexistent output directory. The script freezes the input objects,
matching SDK scripts and current optimizer code; runs objects/full/full in fresh
processes; forbids NumPy imports; checks input fingerprints and repeat identity;
and records actual size savings, profiles and hashes. Compiler records under
`.relative-calls/` must remain available from the fresh build. It neither loads
an earlier layout nor assembles proposed search candidates. `--sdk PATH` selects
a different matching SDK root when replaying compiler artifacts from that SDK.

For independent equivalence against the original research implementation,
install NumPy only in the research environment, then run:

```sh
python3 research/function-placement-extra/validate_original_port.py \
  /tmp/extra-comparison/objects/MicroPython.elf /tmp/extra-equivalence
```

This compares model extraction, RNG draws, and every proposal, score and decision.
`--historical` additionally requires the recorded historical Extra winner; use it
only with the original compiler inputs. Changed sources, compiler versions or
optimizer proofs can produce different byte counts and search winners. The
committed 228 ROM / 44 RAM measurements describe the recorded inputs, rather
than asserting that every future Extra build must save exactly those amounts.

Run `python3 tests/qemu/test_full_search.py` for self-contained native tests.
Runtime acceptance uses `tests/mame/asneo/check-repl.py --no-build --images ...`
with the newly built packaged image, disposable flash/RAM, and the canonical
local deterministic LCD reader. Its normal output directory holds regenerated
raw records and assertions; it need not be committed after validation.
