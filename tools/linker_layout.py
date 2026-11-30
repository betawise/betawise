"""Render placement policies into the single canonical OS3K linker layout."""

import argparse
from pathlib import Path

from build_modes import update

BEGIN = "        /* OS3K_PLACEMENT_BEGIN */"
END = "        /* OS3K_PLACEMENT_END */"
FLAT = "        *(.text .text.*)\n        *(.rodata .rodata.*)"
GROUPED = """        /* Keep C code and its constants together. Large Bible resource
         * objects follow the ordinary code/constant groups. */
        EXCLUDE_FILE (*Resources.o) *(.text .text.* .rodata .rodata.*)
        *(.text .text.* .rodata .rodata.*)"""


def replace_placement(template, body):
    if BEGIN in template or END in template:
        if template.count(BEGIN) != 1 or template.count(END) != 1:
            raise ValueError("Missing or duplicate OS3K placement boundary")
        start = template.index(BEGIN) + len(BEGIN)
        end = template.index(END)
        if end <= start:
            raise ValueError("Reversed OS3K placement boundaries")
        return template[:start] + "\n" + body + "\n" + template[end:]
    # Read frozen SDK copies and historical experiments without maintaining a
    # second live layout. Only their recognized placement block is replaced.
    if "        /* Keep C code" in template:
        start = template.index("        /* Keep C code")
    elif FLAT in template:
        start = template.index(FLAT)
    else:
        raise ValueError("Unrecognized OS3K placement block")
    end = template.index("        . = ALIGN(2);", start)
    return template[:start] + body + "\n" + template[end:]


def render(template, policy):
    if policy not in {"flat", "grouped"}:
        raise ValueError("Unknown OS3K placement policy: " + policy)
    return replace_placement(template, FLAT if policy == "flat" else GROUPED)


def is_builtin(path, root):
    canonical = (root / "os3k/os3k.lds").resolve()
    if path in {canonical, (root / "os3k/os3k-grouped.lds").resolve()}:
        return True
    if path is None or not path.is_file():
        return False
    if not canonical.is_file():
        return False
    template = canonical.read_text()
    return path.read_text() in {render(template, "flat"), render(template, "grouped")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy", choices=["flat", "grouped"])
    parser.add_argument(
        "--template",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "os3k/os3k.lds",
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    update(args.output, render(args.template.read_text(), args.policy))


if __name__ == "__main__":
    main()
