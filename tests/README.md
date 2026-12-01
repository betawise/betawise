# Generated test output cleanup

`make -C tests clean` deletes generated test builds, Godbolt caches, the root
`.relative-calls` metadata cache, and generated acceptance/evidence archives
under `tests/.evidence/`. Root `make clean` invokes this alongside normal SDK,
font and applet cleanup. Nothing is archived automatically.

Keep reproducible procedures, required inputs/fixtures and very brief result
summaries in source control. Cleanup lists generated output directories explicitly.
The offline RTL capture fixtures and minimal compiler reproducers remain.
Remote caches must be fetched again, and frozen experiment builds recreated,
before rerunning those experiments. Old reports' raw artifact paths may no
longer exist after cleanup.

`make clean-research` (or `make -C tests clean-research`) additionally deletes
`build/` trees under `research/`, skipping `.git/` and `upstream/` trees.
