# Fizmo upstream and patch maintenance

The repository gitlinks select the upstream commits. `upstream.json` records
which commits this patch series was reviewed against, their origin URLs and
nearest release ancestors. Preparation requires the checkout to match that
base, and rejects dirty upstream sources by default. Keep both submodules
pristine; all Neo glue belongs in the parent applet directory.

## Why these revisions?

These were the upstream default-branch heads cloned for the initial Neo port,
not release tags:

| Library | Reviewed commit | Release ancestor | Distance |
| --- | --- | --- | ---: |
| libfizmo | `e618b946626542f001ee45e1023a4d4879765d01` | `libfizmo_0-7-15` | 99 commits |
| libmonospaceif | `366364cfaff299a33eced4566c03cff9f46f3fb2` | `libmonospaceif_0-7-15` | 10 commits |

The release ancestors date to September 2017. Post-release libfizmo changes
include throw/catch, restore stack-frame and overflow fixes, as well as the
precompiled locale/CMake migration and WASI guards. The current series and
Neo acceptance were developed against these later snapshots. Retain them
for this update; moving to the old tags would require a separate refresh and
qualification, not merely a more readable version label.

Prefer a suitable upstream release for future upgrades, but review its fixes
and regressions before selecting it. A submodule always records an exact
commit, even when checked out using a tag. Record the tag and its resolved
commit in the update; do not add a moving branch to `.gitmodules`, auto-update
to upstream HEAD, or create a second patched-fork source of truth.

## Series contract

Each non-comment line in `series` contains a phase and a library-relative
patch path. Patches are applied in listed order within a phase:

1. `before-locales` modifies the locale generators, while host filesystem
   helpers are still pristine. The generators emit immutable English tables.
2. English locales are generated in the temporary tree with `HOSTCC`.
3. `after-locales` applies embedded platform adaptations, memory limits,
   generic correctness fixes and VM memory access changes.

Every patch has `Subject`, `Base-Commit`, `Upstream-Status` and `Tests`
headers. `Base-Commit` names the library's original series base; preceding
patches in the series are also prerequisites. Upstream status distinguishes
unsubmitted generic fixes from downstream Neo policy. No upstream submission
is implied. Keep history correctness fixes separate from buffer-size tuning.

Preparation rejects missing/unlisted/duplicate patches, failed hunks, fuzz and
line offsets. Successful patch diagnostics are visible. Generate locale
constness in the generator itself; do not patch generated table contents.

## Editing and refreshing

Do not hand-edit diff hunks. Use a disposable Git clone/worktree of the
appropriate library at its recorded base. Apply the preceding patches with
`git apply --directory=src PATCH`, and record each logical patch as its own
scratch commit. Edit the source, then regenerate the diff from those commits
with paths relative to `src`, for example:

```
git diff --relative=src PREVIOUS_COMMIT PATCH_COMMIT -- src > /tmp/refreshed.patch
```

Add the metadata headers above that diff, retaining the logical patch's
purpose/status and updating its tests. For a new upstream base, rebase the
scratch commits, resolve changes deliberately, and regenerate all affected
patches. Inspect the resulting diffs; do not increase fuzz or silently accept
offsets to make an upgrade apply. Generic history and i18n fixes should be
proposed upstream independently when ready; remove them locally only once
the selected upstream commit contains the equivalent fix.

For an upstream update, update the submodule gitlink, `upstream.json` base and
release provenance, and each affected patch's `Base-Commit` together. Stage
the gitlink with the refreshed series in the same parent-repository commit.
Preparation's reviewed-base check intentionally rejects an unrefreshed checkout.

`python3 prepare.py --allow-dirty-upstream` is an explicit development escape
hatch for a scratch checkout. It never bypasses the reviewed revision check,
and the receipt records its use. Do not use it for release validation. Normal
Make and CI do not pass this option.

## Incremental invalidation and qualification

Make checks preparation on every invocation. `build/prepared` is a successful
input/output receipt, not just a timestamp. Its inputs include both upstream
commits, all source filenames/content, the series/metadata/patches, preparation
code, Makefile, selected locales and host compiler command/version. File
additions, deletions and edits invalidate it even with old mtimes. Missing or
modified prepared outputs also invalidate it. An unchanged receipt keeps its
mtime so interpreter objects remain incremental. Failed preparation leaves no
valid receipt and does not publish a partially patched source tree. Concurrent
preparation is serialized; inputs changing during preparation cause failure.

Initialize submodules and build the pinned toolchain with `make toolchain`.
After final changes, run from the Betawise root:

```
make clean
make all
make check-all
```

Also run both modes of `applets/Fizmo/tests/zork.py` with the documented Zork
fixture, compare memory results and verify that the normal image contains no
embedded fixture. Keep concise results and reproducible inputs/procedures;
dispose of raw runs. A patch refresh stays experimental until the applet's
remaining hardware, font and story-loading qualifications are completed.
