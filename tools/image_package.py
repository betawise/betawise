"""Package checked ELF output, retaining relocation-sizing fallback."""

import json
import os
from pathlib import Path
import struct
from elf_reader import Image
from got_addends import repair as repair_got_addends


def package_image(args, *, linker, run, prefix, fixup_module):
    """Produce a checked ELF and image, reusing discovery for table sizing."""
    output = Path(args[args.index("-o") + 1])
    Path(str(output) + ".calls.json").unlink(missing_ok=True)
    old_single = os.environ.get("OS3K_SINGLE_STAGE")
    os.environ["OS3K_SINGLE_STAGE"] = "1"
    try:
        result = linker(args)
    finally:
        if old_single is None:
            os.environ.pop("OS3K_SINGLE_STAGE", None)
        else:
            os.environ["OS3K_SINGLE_STAGE"] = old_single
    if result:
        return result
    module = fixup_module()
    metadata = Image(output)
    offsets = module.fixups(metadata)
    values = metadata.values
    report_path = Path(str(output) + ".calls.json")
    first_report = (
        json.loads(report_path.read_text())
        if report_path.exists()
        else {"total_link_passes": 1}
    )
    calls = first_report["total_link_passes"]
    resized = values["__os3k_reloc_size"] != len(offsets)
    if resized:
        retry = args.copy()
        index = next(
            i for i, a in enumerate(retry) if a.startswith("__os3k_reloc_size=")
        )
        retry[index] = "__os3k_reloc_size=" + str(len(offsets))
        result = linker(retry)
        if result:
            return result
        final_offsets = module.fixups(output)
        if len(final_offsets) != len(offsets):
            raise RuntimeError("Relocation count changed during fallback sizing")
        offsets = final_offsets
        retry_report = Path(str(output) + ".calls.json")
        calls += (
            json.loads(retry_report.read_text())["total_link_passes"]
            if retry_report.exists()
            else 1
        )
    got_addends = repair_got_addends(output)
    table = Path(str(output) + ".reloc")
    table.write_bytes(b"".join(struct.pack(">I", offset) for offset in offsets))
    # ld reserves the table as NOBITS; materialize only nonempty tables.
    if offsets:
        run(
            [prefix + "objcopy", "--set-section-flags", ".data.reloc=alloc,load,readonly,data,contents", "--update-section", ".data.reloc=" + str(table), output],
            check=True,
        )
    run(
        [prefix + "objcopy", "-O", "binary", output, output.with_suffix(".OS3KApp")],
        check=True,
    )
    Path(str(output) + ".package.json").write_text(
        json.dumps(
            {
                "total_link_calls": calls,
                "relocation_count": len(offsets),
                "sizing_retry": resized,
                "got_addends": got_addends,
            }
        )
        + "\n"
    )
    table.unlink()
    return 0
