"""Complete inputs for compiler metadata and link-only optimizer stamps."""

import hashlib
import json
import os

COMPILE_FILES = (
    "call_flow.py",
    "assembly_analysis.py",
    "asm_liveness.py",
    "bounded_flags.py",
    "compiler_driver.py",
    "got_addends.py",
    "compiler_records.py",
    "flag_cleanup.py",
    "instruction_facts.py",
    "operand_folding.py",
    "push_math.py",
    "relative_calls.py",
    "render_cache.py",
    "link_cache.py",
    "rtl_hints.py",
    "rtl_tables.py",
    "rtl_groups.py",
    "toolchain.py",
)
LINK_FILES = COMPILE_FILES + (
    "archive_order.py",
    "a5_cleanup.py",
    "elf_reader.py",
    "elf_snapshot.py",
    "fast_layout.py",
    "layout_model.py",
    "object_order.py",
    "linker_layout.py",
    "order_solver.py",
    "full_search.py",
    "chain_layout.py",
    "search_score.c",
    "section_layout.py",
    "image_package.py",
    "pc_islands.py",
    "post_cleanup.py",
)
COMPILE_OPTIONS = ("OS3K_FIXUPS", "CROSS_COMPILE", "OS3K_RTL_HINTS", "OS3K_ASM_CFG")
LINK_OPTIONS = (
    "OS3K_FIXUPS",
    "CROSS_COMPILE",
    "ROM_REFERENCES",
    "RODATA_LAYOUT",
    "MAX_RELAX_PASSES",
    "OBJECT_ORDER",
    "OS3K_OPTIMIZE",
    "HOSTCC",
    "OS3K_CLUSTER",
    "OS3K_LINK_CACHE",
    "OS3K_LAYOUT_SOLVER",
    "OS3K_LAYOUT_MARGIN",
    "OS3K_INTERNAL_ORDERS",
    "OS3K_PACKAGE_SOLVER",
    "OS3K_ORDER_SEED",
    "OS3K_CLEANUP",
    "OS3K_TST_CLEANUP",
    "OS3K_A5_CLEANUP",
    "OS3K_ASM_LIVENESS",
    "OS3K_ASM_CFG",
    "OS3K_FOLD",
    "OS3K_POST_CLEANUP",
    "OS3K_PC_ISLANDS",
    "OS3K_ISLAND_RAM_WEIGHT",
    "OS3K_ISLAND_MAX_DEPTH",
    "OS3K_ISLAND_MARGIN",
)


def signature(stage, tools, environ):
    files = COMPILE_FILES if stage == "compile" else LINK_FILES
    options = COMPILE_OPTIONS if stage == "compile" else LINK_OPTIONS
    return (
        json.dumps(
            {
                "options": {name: environ.get(name, "") for name in options},
                "sources": {
                    name: hashlib.sha256((tools / name).read_bytes()).hexdigest()
                    for name in (*files, "build_modes.py", "compiler_mode.py")
                },
            },
            sort_keys=True,
        )
        + "\n"
    )


def update(path, contents):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_text() != contents:
        temporary = path.with_name(path.name + "." + str(os.getpid()) + ".tmp")
        temporary.write_text(contents)
        temporary.replace(path)
