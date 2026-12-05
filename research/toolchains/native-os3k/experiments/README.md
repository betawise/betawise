# Allocation and address-cost experiments

These experiments modify only the `-mos3k-relax` path. They do not change the
core m68k register allocator. None is applied by `build.sh`: all produced larger
placed ROM than the historical local-branch-shortening build (2,039,636 bytes)
on the frozen cohort. These measurements precede the current late-folding and
shared-base work; they are not comparisons against the current selected build. All passed their focused correctness checks.

| Experiment | ROM increase versus branch-only | Result |
| --- | ---: | --- |
| Form direct normal-call groups during expansion; cheap address costs | 1,492 | Rejected |
| Early data/PEA scratch groups; cheap near instruction/address costs | 1,086 | Rejected |
| Same, with conservative full-width function-address costs | 2,072 | Rejected |
| Keep SI loads late; early narrow loads/stores/PEA; intermediate function cost | 1,910 | Rejected |

Totals include nine applet variants, four of which are alternative MicroPython
levels. They are actual linked sizes, including placement interactions, not
static instruction estimates. Python ROM is unchanged across these trials.

The smallest regression is preserved as `early-data-cost.patch`. The patch records the earlier source context. Reproducing its exact measurements
requires that historical compiler; applying it to current sources is a new trial.
Use a separate toolchain directory. It adds
explicit instruction/address costs for UNSPEC_OS3K_ADDR and changes folded data
and PEA clobbers to match_scratch, allowing combine to supply a scratch before
IRA. Function and data addresses both receive the cheap size estimate in this
particular trial; speed costs remain conservative.

A combine dump proves that ordinary loads can form groups before allocation.
Some stack frames shrink: __kernel_rem_pio2f uses 368 rather than 376 local stack
bytes in this trial. This does not translate into a smaller overall image.
Repeated far calls can benefit from cached callee addresses; additional scratch
constraints and different allocation can also cost bytes. A smaller frame alone
is not a sufficient acceptance criterion.

To reproduce in an isolated toolchain, first run the normal build.sh with a fresh
NATIVE_WORK. Apply early-data-cost.patch with patch -p1 from its gcc-12.2.0
source directory, then run make -j4 all-gcc in that work directory's build-gcc.
Use compare.py --prefix pointing at its install/bin and a separate comparison
work directory. Run the unmodified control with the same staged sources. Do not
mix compiler binaries within a comparison mode; compare.py checks that hash.

A minimal compiler-stage check is:

```c
extern int location;
int load(void) { return location; }
```

Compile with -m68000 -msep-data -mos3k-relax -Os -fdump-rtl-combine. The final
combine dump contains os3k_loadsi and a scratch clobber before IRA. GAS and
objcopy remain the system tools. No A-line or island changes are involved.
