> Historical stock-toolchain experiment; the default now uses native ELF relaxation.

# Stock m68k GOT optimization experiment

The November 26, 2026 prototype was integrated in commit `c562902`
(`Reduce applet GOT use with stock m68k tools`). Use the maintained
[build adapters](../../toolchain/README.md) and their current regression tests
for new work. The temporary prototype checkout was retired on November 30.

The prototype covered nine applet builds (including four alternative
MicroPython variants) and all 19 fonts. Its bounded internal placement search
saved 164 RAM bytes and cost 34 ROM bytes against the saved per-applet bests;
the fonts remained byte-identical in that comparison. These are historical
aggregate build measurements, not simultaneous device allocations or expected
sizes for current sources. The maintained tools have since gained cleanup,
operand folding and call islands.

The prototype README recorded two outstanding baseline failures: a source-ID
audit included an archived BibleWise duplicate, and an independent BibleWise
bitmap fixture differed by 1594 pixels despite 51 identical raw LCD checkpoints.
Those observations do not establish current failures or current acceptance.
Do not regenerate expected references to conceal a mismatch. Follow workspace
AGENTS.md for deterministic local Neo validation.

Review against the integration commit found that all modified SDK, applet,
font and font-test sources were incorporated, including the removed font-only
linker script. Differences in the build adapter sources were the prototype's
older parsed `nm`/`readelf` implementation, replaced during integration by the
shared ELF reader. No additional production patch remains to apply.

The prototype-only data census, ROM snapshot and external placement search/
apply scripts require the old temporary checkout, saved experiment reports,
old relocation-tool arguments and/or the earlier packaging workflow. They
were not retained as runnable research tools: current reports and the internal
placement solver supersede those procedures. No stale adapter copy or overlay
is needed to reproduce the maintained implementation.

Original generated evidence remains outside the retired checkout at
`/home/kirk/.codex/visualizations/2026/11/17/01a1eb7b-4e08-73a1-b133-581b9173837f/got-experiment-artifacts`.
It is historical evidence, not a current build or test dependency.
