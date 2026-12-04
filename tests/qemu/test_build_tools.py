"""Incremental-build, tool identity and compiler-capture regressions."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import struct

TOOLS = Path(__file__).resolve().parents[2] / "tools"
sys.path.insert(0, str(TOOLS))
import build_modes
import compiler_driver
import relative_calls as adapter
import toolchain
import image_package


class BuildTools(unittest.TestCase):
    def test_complete_source_signatures_and_noop_update(self):
        self.assertTrue(
            {"flag_cleanup.py", "bounded_flags.py", "instruction_facts.py"}
            <= set(build_modes.COMPILE_FILES)
        )
        self.assertIn("object_order.py", build_modes.LINK_FILES)
        self.assertIn("linker_layout.py", build_modes.LINK_FILES)
        self.assertIn("render_cache.py", build_modes.COMPILE_FILES)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tools = root / "tools"
            shutil.copytree(TOOLS, tools, ignore=shutil.ignore_patterns("__pycache__"))
            for stage, names in [
                ("compile", build_modes.COMPILE_FILES),
                ("link", build_modes.LINK_FILES),
            ]:
                before = build_modes.signature(stage, tools, {})
                for name in names:
                    p = tools / name
                    original = p.read_text()
                    p.write_text(original + "\n# signature regression\n")
                    self.assertNotEqual(
                        before, build_modes.signature(stage, tools, {}), name
                    )
                    p.write_text(original)
            stamp = root / "mode"
            build_modes.update(stamp, "one")
            first = stamp.stat().st_mtime_ns
            build_modes.update(stamp, "one")
            self.assertEqual(first, stamp.stat().st_mtime_ns)
            build_modes.update(stamp, "two")
            self.assertEqual(stamp.read_text(), "two")
            self.assertEqual(list(root.glob("mode.*.tmp")), [])

    def test_make_rebuilds_only_the_required_stage(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tools = root / "tools"
            shutil.copytree(TOOLS, tools, ignore=shutil.ignore_patterns("__pycache__"))
            (root / "Makefile").write_text(""" .DEFAULT_GOAL := all
TARGET = build/probe.OS3KApp
OBJ = build/probe.o
CROSS_COMPILE = m68k-linux-gnu-
include tools/compiler-mode.mk
all: $(TARGET)
$(OBJ): $(OS3K_COMPILER_STAMP)
\t@test "$$OS3K_PACKAGE_SOLVER" = "1"
\t@test "$$OS3K_OPTIMIZE" = "full"
\t@echo compile >> counts
\t@touch $@
$(TARGET): $(OBJ)
\t@echo link >> counts
\t@touch $@
""".lstrip())
            env = {
                k: v
                for k, v in os.environ.items()
                if not k.startswith("OS3K_")
                and k not in {"MAKEFLAGS", "MFLAGS", "MAKEOVERRIDES"}
            }

            def make(*args):
                subprocess.run(
                    ["make", "-j2", *args],
                    cwd=root,
                    env=env,
                    check=True,
                    capture_output=True,
                )
                return (root / "counts").read_text().splitlines()

            self.assertEqual(make(), ["compile", "link"])
            self.assertEqual(make(), ["compile", "link"])
            p = tools / "flag_cleanup.py"
            p.write_text(p.read_text() + "\n# changed proof\n")
            self.assertEqual(make(), ["compile", "link"] * 2)
            p = tools / "object_order.py"
            p.write_text(p.read_text() + "\n# changed placement\n")
            self.assertEqual(make(), ["compile", "link"] * 2 + ["link"])
            self.assertEqual(
                make("OS3K_ISLAND_MAX_DEPTH=3"),
                ["compile", "link"] * 2 + ["link", "link"],
            )
            self.assertEqual(
                make("OS3K_ISLAND_MAX_DEPTH=3"),
                ["compile", "link"] * 2 + ["link", "link"],
            )
            self.assertEqual(
                make("OS3K_ISLAND_MAX_DEPTH=3", "OS3K_ASM_CFG=0"),
                ["compile", "link"] * 2 + ["link", "link", "compile", "link"],
            )

    def test_cache_identifies_actual_assembler_binary(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            assembler = root / "as"
            driver = root / "gcc"
            assembler.write_text("#!/bin/sh\necho assembler-version\n")
            driver.write_text(
                '#!/bin/sh\nif [ "$1" = "-print-prog-name=as" ]; then\necho "'
                + str(assembler)
                + '"\nelse\necho driver-version\nfi\n'
            )
            assembler.chmod(0o755)
            driver.chmod(0o755)
            toolchain.assembler_identity.cache_clear()
            first = toolchain.assembler_identity(str(driver))
            self.assertEqual(json.loads(first)["assembler"]["path"], str(assembler))
            assembler.write_text(
                assembler.read_text() + "# changed binary, identical version\n"
            )
            toolchain.assembler_identity.cache_clear()
            self.assertNotEqual(first, toolchain.assembler_identity(str(driver)))

    def test_no_candidate_reuses_assembly_without_recompiling_c(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "plain.c"
            source.write_text("int plain(int x) { return x+3; }\n")
            for rtl in ["0", "1"]:
                output = root / f"plain-{rtl}.o"
                calls = []

                def run(args, **kwargs):
                    calls.append([str(a) for a in args])
                    return adapter.run(args, **kwargs)

                with patch.dict(os.environ, {"OS3K_RTL_HINTS": rtl}):
                    result = compiler_driver.compile_source(
                        [
                            "-m68000",
                            "-msep-data",
                            "-Os",
                            "-c",
                            str(source),
                            "-o",
                            str(output),
                        ],
                        cc=adapter.CC,
                        registry=root / "records",
                        make_record=adapter.make_record,
                        compile_record=adapter.compile_record,
                        run=run,
                    )
                self.assertEqual(result, 0)
                self.assertEqual(sum(str(source) in c for c in calls), 1)
                self.assertTrue(
                    any("-c" in c and str(output) + ".original.s" in c for c in calls)
                )
                reference = root / "reference.o"
                subprocess.run(
                    [
                        adapter.CC,
                        "-m68000",
                        "-msep-data",
                        "-Os",
                        "-c",
                        str(source),
                        "-o",
                        str(reference),
                    ],
                    check=True,
                )

                def code(path):
                    return subprocess.check_output(
                        [
                            adapter.PREFIX + "objcopy",
                            "-O",
                            "binary",
                            "--only-section=.text",
                            str(path),
                            "/dev/stdout",
                        ]
                    )

                self.assertEqual(code(output), code(reference))

    def test_packaging_retains_checked_sizing_fallback(self):
        for reserved, offsets, expected_calls in [(2, [0, 4], 2), (0, [0, 4], 4), (0, [], 2)]:
            with (
                self.subTest(reserved=reserved, offsets=offsets),
                tempfile.TemporaryDirectory() as directory,
            ):
                output = Path(directory) / "image.elf"
                calls = []
                tables = []

                def linker(args):
                    calls.append(list(args))
                    Path(str(output) + ".calls.json").write_text(
                        json.dumps({"total_link_passes": 2})
                    )
                    return 0

                def run(args, **kwargs):
                    if "--update-section" in args:
                        tables.append(Path(str(output) + ".reloc").read_bytes())

                metadata = SimpleNamespace(values={"__os3k_reloc_size": reserved})
                fixups = SimpleNamespace(fixups=lambda _: offsets)
                args = ["--defsym", "__os3k_reloc_size=0", "-o", str(output)]
                with (
                    patch.object(image_package, "Image", return_value=metadata),
                    patch.object(image_package, "repair_got_addends", return_value={}),
                    patch.dict(os.environ, {"OS3K_SINGLE_STAGE": "previous"}),
                ):
                    self.assertEqual(
                        image_package.package_image(
                            args,
                            linker=linker,
                            run=run,
                            prefix="cross-",
                            fixup_module=lambda: fixups,
                        ),
                        0,
                    )
                    self.assertEqual(os.environ["OS3K_SINGLE_STAGE"], "previous")
                report = json.loads(Path(str(output) + ".package.json").read_text())
                self.assertEqual(report["total_link_calls"], expected_calls)
                self.assertEqual(report["sizing_retry"], reserved != len(offsets))
                self.assertEqual(tables, [struct.pack(">II", 0, 4)] if offsets else [])
                if reserved != len(offsets):
                    self.assertIn("__os3k_reloc_size=2", calls[-1])
                self.assertFalse(Path(str(output) + ".reloc").exists())


if __name__ == "__main__":
    unittest.main()
