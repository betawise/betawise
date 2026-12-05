# Historical native toolchain prototype

The prototype was promoted to the default ELF toolchain after checkpoint
`ec0bc31`. The supported build and current ABI are documented in
[toolchain/README.md](../../../toolchain/README.md).

[STATUS.md](STATUS.md) retains the checkpoint's runtime/library findings and
ROM/RAM comparisons. [RESULTS.md](RESULTS.md) retains the earlier addressing
experiments, including the decision against A-line stub removal and islands.
These are historical measurements, not current build instructions.

The previous Python converter, compiler-rt scaffolding and comparison runners
are preserved in Git history at `9739504`; they are no longer supported build
paths. Optional library research remains here, separate from default links.
