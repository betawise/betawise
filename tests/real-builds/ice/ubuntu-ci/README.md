# Ubuntu CI versus Compiler Explorer

Ubuntu GCC **13.3.0-6ubuntu2~24.04cross1**, target `m68k-linux-gnu`, compiles both
minimal reproducers and the unchanged complete MicroPython VM successfully.
The GCC 13 ICE observed on CE is specific to a different target configuration;
it does not establish a failure of Ubuntu's compiler or the v0.3 release.

## Tests executed

`fetch.py` privately extracts official Ubuntu packages beneath
`/tmp/alphasmart-ubuntu-ci`, verifies the archive-index SHA256 values, and never
installs host packages. `packages.json` pins every downloaded package. Because
the host is Debian 12, `run.py` invokes Ubuntu's compiler and subprocesses with
Ubuntu's own dynamic loader and private runtime libraries. No compiler is rebuilt
or patched. `results.json` retains commands, binary hashes, full `-v` output,
return codes and the generated assembly filenames.

| Input | Ubuntu 13.3, production flags | Ubuntu 13.3, `-mstrict-align` | CE ELF 13.3, production flags |
| --- | --- | --- | --- |
| Integer divide-by-three reproducer | compiles | compiles | ICE |
| Variable `char` forwarding reproducer | compiles | compiles | compiles |
| Packed-member read/write control | compiles, odd-address longword accesses | same output | strict bytewise accesses |

The char reproducer crashes **CE GCC 16**, not CE GCC 13. The 13-version matrix
one directory above retains those results.

`probe_vm.py` materializes all 197 files from the exact saved clean-header CE VM
request and compiles its original, unmodified source with the same user flags,
including `-dP` and final RTL capture. The only compiler execution additions are
private sysroot/loader setup, output paths, and `-v`. It succeeds and generates
assembly plus final RTL; `vm-results.json` records hashes and the complete command.
This is a compile test, not a complete link or executable acceptance run.

Reproduction from the repository root:

```sh
python3 tests/real-builds/ice/ubuntu-ci/fetch.py  # explicit network download
python3 tests/real-builds/ice/ubuntu-ci/run.py
python3 tests/real-builds/ice/ubuntu-ci/probe_vm.py
```

## Target difference explaining the missing ICE

The upstream GCC 13.3
[Linux target configuration](https://github.com/gcc-mirror/gcc/blob/releases/gcc-13.3.0/gcc/config/m68k/linux.h#L25-L33)
overrides these definitions:

```c
#define PREFERRED_STACK_BOUNDARY 32
#define STRICT_ALIGNMENT 0
#define M68K_HONOR_TARGET_STRICT_ALIGNMENT 0
```

The [generic m68k target](https://github.com/gcc-mirror/gcc/blob/releases/gcc-13.3.0/gcc/config/m68k/m68k.h#L291-L306)
used by CE's `m68k-unknown-elf` instead honors target strict alignment. The 68000
selects strict alignment, and `-malign-int` exposes the insufficiently aligned
argument-copy path with its null type. The earlier `workarounds.results.json`
confirms that disabling strict alignment on the ELF compiler avoids this ICE.
Linux avoids that path by target definition; it does not need the GCC 14 backport
to compile these inputs. Its `-mstrict-align` flag cannot override the hardcoded
`STRICT_ALIGNMENT` macro, consistent with the measured identical packed-access
output.

This difference also matters for machine-code safety: both Ubuntu profiles emit
`move.l 1(%a0),%d0` and `move.l 8(%sp),1(%a0)` in the synthetic packed-member
control, despite `-m68000`; the production profile includes `-fno-store-merging`.
That control demonstrates a compiler configuration hazard, not that this pattern
exists in any shipped applet. Auditing an actual release requires its actual
instructions, data alignment, and executable tests. This investigation changes no
CPU/ABI flags or optimization eligibility.

## Historical v0.3 provenance boundary

[Run 44842982464](https://github.com/betawise/betawise/actions/runs/44842982464)
corresponds exactly to tag commit `e2a900a0feeef2b10814ae439e8b8cd57eecbc78`.
Saved run/job metadata confirm a successful Ubuntu 24.04 job and successful
"Build library and applets" step on 2026-11-21. The tagged workflow installs the
unversioned `gcc-m68k-linux-gnu` metapackage. Ubuntu Noble selects GCC 13; the
compiler package currently selected is the exact package tested above.

The public log download endpoint returned HTTP 403, and the tagged workflow does
not explicitly record compiler identity. Thus the historical package revision
has **not** been independently recovered from that run's logs. Do not conflate
verified current package reproduction with verified historical binary identity.
Run/job and release metadata are retained beside this report. No release artifact
was modified or republished.
