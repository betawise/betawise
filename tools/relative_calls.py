#!/usr/bin/env python3
"""Checked compiler/linker adapters for PIC calls and data references."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import importlib.util
from elf_reader import Image, R_68K_16, R_68K_PC16, R_68K_GOT16O
from elftools.common.exceptions import ELFError
import flag_cleanup
import a5_cleanup
import asm_liveness
import operand_folding
import push_math
import compiler_driver
import got_addends
from compiler_records import make_record
import image_package
import toolchain
import post_cleanup
import pc_islands
import elf_snapshot
import link_cache
import archive_order
import render_cache

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / ".relative-calls"
PREFIX = os.environ.get("CROSS_COMPILE", "m68k-linux-gnu-")
CC = PREFIX + "gcc"
LD = PREFIX + "ld"
AR = PREFIX + "ar"


def run(args, **kwargs):
    result = subprocess.run([str(a) for a in args], **kwargs)
    if result.returncode == 0 and str(args[0]) == CC and "-c" in args and "-o" in args:
        got_addends.mark(args[args.index("-o") + 1], PREFIX + "objcopy")
    return result


def digest(data):
    return hashlib.sha256(data).hexdigest()


_TOKEN = re.compile(r"__BW_TOKEN_[0-9]+__")


def _substitute(text, replacements):
    # Ordinary compiler tokens are disjoint; retain sequential semantics for
    # custom tokens, duplicates, or replacements containing another token.
    if not replacements:
        return text
    table = dict(replacements)
    if (len(table) == len(replacements)
            and all(_TOKEN.fullmatch(token) for token in table)
            and not any(_TOKEN.search(value) for value in table.values())):
        class Sequential(Exception):
            pass
        def replace(match):
            if match[0] not in table:
                return match[0]
            # Whole-line compiler tokens cannot create a new token by joining
            # a replacement to neighboring text. Inline/custom uses can.
            if ((match.start() and text[match.start()-1] != "\n")
                    or (match.end() < len(text) and text[match.end()] != "\n")):
                raise Sequential
            return table[match[0]]
        try:
            return _TOKEN.sub(replace, text)
        except Sequential:
            pass
    for token, value in replacements:
        text = text.replace(token, value)
    return text


def _render_uncached(record, disabled, rom_labels=()):
    text = record["assembly"]
    replacements = []
    for site in record["sites"]:
        if site["label"] in record.get("pc_island_calls", {}):
            replacement = ("\tbra.w " if site.get("tail") else "\tbsr.w ") + record[
                "pc_island_calls"
            ][site["label"]]
            if site.get("tail_restore"):
                replacement = "\tmove.l (%sp)+,%a5\n" + replacement
                replacement += "\n.set " + site["label"] + "__ea,.-2"
        elif site["label"] in disabled:
            replacement = site["original"]
        elif site.get("kind", "call") == "call":
            replacement = ("\tbra.w " if site.get("tail") else "\tbsr.w ") + site[
                "target"
            ]
            if site.get("tail_restore"):
                replacement = "\tmove.l (%sp)+,%a5\n" + replacement
                # The restored-A5 tail may start its branch two bytes later.
                replacement += "\n.set " + site["label"] + "__ea,.-2"
        else:
            folded = operand_folding.render(site, site["label"] in rom_labels)
            destination = site["register"].strip()
            rom = site["label"] in rom_labels
            base = "%pc" if rom else "%a5"
            relocation = "R_68K_PC16" if rom else "R_68K_16"
            target = site["target"] if rom else site["target"] + "-0x80000000"
            address_register = re.fullmatch(r"%(?:a[0-7]|sp)", destination)
            if address_register:
                instruction = "\tlea (0:w," + base + ")," + destination
                finish = ""
            else:
                instruction = "\tpea (0:w," + base + ")"
                # MOVE evaluates its source postincrement before its destination
                # EA, restoring SP before stack-relative destinations are formed.
                # The final MOVE also reproduces NZVC while preserving X.
                if destination == "-(%sp)":
                    finish = (
                        "\n" + post_cleanup.TST_MARK + site["label"] + "\n\ttst.l (%sp)"
                    )
                else:
                    finish = "\n\tmove.l (%sp)+," + destination
            replacement = (
                instruction + "\n\t.reloc .-2," + relocation + "," + target + finish
            )
            if site.get("arithmetic"):
                replacement = (
                    "\tpea (0:w,"
                    + base
                    + ")\n\t.reloc .-2,"
                    + relocation
                    + ","
                    + target
                    + "\n\t"
                    + site["arithmetic"]
                    + ".l (%sp)+,"
                    + destination
                )
                if site.get("push_math") and "\n" in site["original"]:
                    replacement += "\n" + site["original"].split("\n", 1)[1]
            if site.get("fold"):
                replacement = folded or replacement + "\n" + "\n".join(
                    site["fold"].get("gap", []) + [site["fold"]["instruction"]]
                )
        if (
            site.get("push_math")
            and push_math.enabled()
            and site["label"] not in disabled
        ):
            base = "%pc" if site["label"] in rom_labels else "%a5"
            kind = "R_68K_PC16" if site["label"] in rom_labels else "R_68K_16"
            target = (
                site["target"]
                if site["label"] in rom_labels
                else site["target"] + "-0x80000000"
            )
            replacement = (
                "\tpea (0:w,"
                + base
                + ")\n\t.reloc .-2,"
                + kind
                + ","
                + target
                + "\n\tadd.l "
                + site["register"]
                + ",(%sp)"
            )
        if site.get('call_proof'):
            marker = site['label'].replace('__bw_call_', '__bw_targetpc_')
            declaration = '.globl ' + marker + '\n.hidden ' + marker + '\n' + marker + ':\n'
            if site['label'] in disabled:
                prefix, final_call = replacement.rsplit('\n', 1)
                replacement = prefix + '\n' + declaration + final_call
            else:
                replacement = '\n'.join(site['call_gap'] + [declaration + replacement])
                replacement += '\n.set ' + site['label'] + '__ea,.-2'
        replacements.append((
            site["token"],
            ".globl "
            + site["label"]
            + "\n.hidden "
            + site["label"]
            + "\n"
            + site["label"]
            + ":\n"
            + replacement,
        ))
    text = _substitute(text, replacements)
    if a5_cleanup.enabled() and "input_sha256" in record:
        text = a5_cleanup.transform(text, record["object"])
    text = asm_liveness.transform(record, text, disabled)
    return pc_islands.append_stubs(
        record, post_cleanup.transform(record, text, disabled)
    )


def render(record, disabled, rom_labels=()):
    cache = render_cache.current()
    if cache is None:
        return _render_uncached(record, disabled, rom_labels)
    return cache.render(record, disabled, rom_labels, _render_uncached,
                        (a5_cleanup.REPORTS, asm_liveness.REPORTS, post_cleanup.REPORTS))


def _render_stats():
    cache = render_cache.current()
    return dict(cache.stats) if cache is not None else {}


def compile_record(record, output, disabled, rom_labels=()):
    asm = Path(str(output) + ".s")
    text = render(record, disabled, rom_labels)
    asm.write_text(text)
    invocation = link_cache.current()
    object_key = link_cache.object_key(toolchain.assembler_identity(CC), text,
                                       record.get("input_sha256", "")) if link_cache.enabled() else None
    if object_key is not None:
        if object_key in invocation.objects:
            invocation.stats["object_hits"] += 1
            output.write_bytes(invocation.objects[object_key])
            return subprocess.CompletedProcess([], 0, "", "")
        invocation.stats["object_misses"] += 1
    cache = os.environ.get("ORDER_ASM_CACHE")
    cache_file = None
    if cache:
        identity = toolchain.assembler_identity(CC)
        key = digest(
            (
                identity + str(Path.cwd()) + record.get("input_sha256", "") + text
            ).encode()
        )
        cache_file = Path(cache) / (key + ".o")
        if cache_file.exists():
            output.write_bytes(cache_file.read_bytes())
            if got_addends.mark(output, PREFIX + "objcopy"):
                temporary = cache_file.with_suffix("." + str(os.getpid()) + ".tmp")
                temporary.write_bytes(output.read_bytes())
                temporary.replace(cache_file)
            if object_key is not None:
                invocation.remember_object(object_key, output.read_bytes())
            return subprocess.CompletedProcess([], 0, "", "")
    result = run(
        [CC, "-m68000", "-c", asm, "-o", output], capture_output=True, text=True
    )
    if object_key is not None and result.returncode == 0 and not result.stdout and not result.stderr:
        invocation.remember_object(object_key, output.read_bytes())
    if cache_file and result.returncode == 0:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        temporary = cache_file.with_suffix("." + str(os.getpid()) + ".tmp")
        temporary.write_bytes(output.read_bytes())
        temporary.replace(cache_file)
    return result


def compiler(args):
    return compiler_driver.compile_source(
        args,
        cc=CC,
        registry=REGISTRY,
        make_record=make_record,
        compile_record=compile_record,
        run=run,
    )


def overflow_sites(elf, labels, eligible_data=None, eligible_rom=None):
    image = Image(elf)
    sections = {s.name: s.section for s in image.symbols}
    addresses = {
        image.values.get(s.name + "__ea", s.value + 2): s.name
        for s in image.symbols
        if s.name in labels
    }
    bad = set()
    for rel in image.relocations:
        place = rel.offset
        if (
            rel.kind not in {R_68K_16, R_68K_PC16, R_68K_GOT16O}
            or place not in addresses
        ):
            continue
        value = rel.target
        target_section = rel.symbol.section
        ram_target = image.sections.get(target_section) in {
            ".ram",
            ".rom.ram",
            ".data",
            ".bss",
            ".got",
        }
        source_section = sections.get(addresses[place])
        if rel.kind == R_68K_GOT16O:
            if eligible_data is not None and ram_target:
                eligible_data.add(addresses[place])
            if (
                eligible_rom is not None
                and isinstance(source_section, int)
                and source_section == target_section
            ):
                eligible_rom.add(addresses[place])
        elif rel.kind == R_68K_16:
            # ELF32 addends wrap: (RAM symbol - A5 - field) can cross the
            # signed-addend boundary even when its resolved offset is small.
            value = (value + 0x80000000) % 0x100000000 - 0x80000000
            if not ram_target or not (-32768 <= value < 32768):
                bad.add(addresses[place])
        elif (
            not isinstance(source_section, int)
            or source_section != target_section
            or not (-32768 <= value - place < 32768)
        ):
            bad.add(addresses[place])
    return bad


def _linker(args):
    if "-o" not in args or not any(a.endswith(".o") or a.endswith(".a") for a in args):
        return run([LD, *args]).returncode
    import linker_layout

    records = []
    groups = []
    optimize = os.environ.get("OS3K_OPTIMIZE", "full")
    if optimize not in {"objects", "full"}:
        raise ValueError("OS3K_OPTIMIZE must be objects or full")
    import full_search
    context = full_search.current()
    full_search_requested = optimize == "full" and context is not None and context['phase'] == 'selected'
    internal_requested = os.environ.get("OS3K_INTERNAL_ORDERS") == "1" or optimize == "full"
    script_path = Path(args[args.index("-T") + 1]).resolve() if "-T" in args else None
    # Generated policy scripts are supported only when they exactly match the
    # canonical renderer; arbitrary custom layouts keep their existing path.
    internal_orders = internal_requested and linker_layout.is_builtin(
        script_path, ROOT
    )
    ordering = os.environ.get("OBJECT_ORDER") or ("input" if internal_orders else None)
    with tempfile.TemporaryDirectory(prefix="bw-relative-") as temporary:
        work = Path(temporary)
        native_command = args.copy()
        legacy = (ROOT / "os3k/os3k-grouped.lds").resolve()
        if script_path == legacy:
            policy_script = work / "grouped.lds"
            policy_script.write_text(
                linker_layout.render(
                    (ROOT / "os3k/os3k.lds").read_text(), "grouped"
                )
            )
            native_command[native_command.index("-T") + 1] = str(policy_script)
        command = native_command.copy()
        for index, name in enumerate(args):
            if not name.endswith((".o", ".a")) or not Path(name).is_file():
                continue
            source = Path(name)
            target = work / (str(index) + "-" + source.name)
            if source.suffix == ".o":
                data = source.read_bytes()
                target.write_bytes(data)
                key = REGISTRY / (digest(data) + ".json")
                if key.exists():
                    record = json.loads(key.read_text())
                    record["input_sha256"] = key.stem
                    records.append((record, target, None))
                command[index] = str(target)
                groups.append(
                    {
                        "id": "g" + str(index),
                        "origin": name,
                        "selector": "*/" + target.name,
                        "provider": str(target),
                        "sha256": digest(data),
                        "bulk": source.name == "Resources.o",
                    }
                )
            else:
                contents = link_cache.members(source, AR)
                members = [member for member, _ in contents]
                archive_dir = work / str(index)
                archive_dir.mkdir()
                archive = target
                for ordinal, (member, data) in enumerate(contents):
                    if not re.fullmatch(r"[\w.+-]+", member):
                        raise ValueError("Unsupported archive member name: " + member)
                    member_file = archive_dir / member
                    member_file.write_bytes(data)
                    key = REGISTRY / (digest(data) + ".json")
                    if key.exists():
                        record = json.loads(key.read_text())
                        record["input_sha256"] = key.stem
                        records.append((record, member_file, archive))
                    groups.append(
                        {
                            "id": "g" + str(index) + "m" + str(ordinal),
                            "origin": name + "(" + member + ")",
                            "selector": "*/" + archive.name + ":" + member,
                            "provider": str(archive) + "(" + member + ")",
                            "sha256": digest(data),
                            "bulk": member == "Resources.o",
                        }
                    )
                command[index] = str(archive)
                run(
                    [AR, "rcs", archive, *[archive_dir / m for m in members]],
                    check=True,
                )
        preferred = None
        boundary_filter = None
        if full_search_requested and internal_orders:
            import section_layout
            groups,preferred,edges = section_layout.selected(
                groups,context['model'],context['order'],context['parent_order'])
            boundary_filter = section_layout.boundaries(edges)
        template = (ROOT / "os3k/os3k.lds").read_text() if ordering else None
        order = []
        full_plan = None
        if ordering:
            import object_order

            specification = ({} if preferred is not None else
                ({} if ordering == "input" else json.loads(Path(ordering).read_text())))
            script = work / "ordered.lds"
            order = object_order.generate_script(
                groups,
                specification,
                template,
                script,
            )
            command[command.index("-T") + 1] = str(script)
        if not records:
            return run([LD, *native_command]).returncode
        if a5_cleanup.enabled():
            # Discovery and final link must see identical frame changes and
            # zero-byte provenance labels; original input objects stay usable.
            archives = set()
            for record, target, archive in records:
                assembled = compile_record(
                    record, target, {s["label"] for s in record["sites"]}
                )
                if assembled.returncode:
                    sys.stderr.write(assembled.stderr)
                    return assembled.returncode
                if archive:
                    archives.add(archive)
            for archive in archives:
                members = [target for _, target, owner in records if owner == archive]
                run([AR, "r", archive, *members], check=True, stdout=subprocess.DEVNULL)
        labels = {s["label"] for record, _, _ in records for s in record["sites"]}
        data_labels = {
            s["label"]
            for record, _, _ in records
            for s in record["sites"]
            if s.get("kind") == "address"
        }
        fast_attempt = None
        if os.environ.get("OS3K_LAYOUT_SOLVER") == "1" or internal_orders:
            import fast_layout

            started = time.perf_counter()
            output = Path(args[args.index("-o") + 1])
            discovery = output.with_name(output.name + ".discovery")
            discovery_command = command.copy()
            discovery_command[discovery_command.index("-o") + 1] = str(discovery)
            discovery_map = Path(str(discovery) + ".map")
            import object_order

            found = run(
                [LD, *discovery_command, "--cref", "-Map", discovery_map],
                capture_output=True,
                text=True,
            )
            fast_attempt = {"link_calls": 1, "accepted": False}
            if found.returncode == 0:
                discovery_metadata = Image(discovery)
                discovery_providers = object_order.resolution_providers(
                    discovery_map, groups
                )
                discovery_providers.pop("_GLOBAL_OFFSET_TABLE_", None)
                if internal_orders:
                    import order_solver

                    discovery_state = object_order.describe(
                        discovery_metadata, discovery_map, groups, records, order
                    )
                    layout_cache = order_solver.LayoutResults(
                        order_solver.read_model(discovery_metadata, records), discovery_state
                    )
                    if full_search_requested:
                        result = layout_cache.evaluate(preferred,
                            int(os.environ.get("OS3K_LAYOUT_MARGIN") or "128"),
                            os.environ.get("ROM_REFERENCES", "1") == "1")
                        predicted_disabled,predicted_rom,order = result['disabled'],result['rom_labels'],result['order']
                        prediction = dict(selected_order='original-sections',
                            predicted_sizes=result['sizes'],predicted_direct=result['direct'],
                            internal_order_candidates=[],layout_cache=layout_cache.stats)
                    else:
                        # Existing object-mode seed support is unchanged. Full
                        # mode derives its own baseline and never consumes it.
                        seed_file = os.environ.get("OS3K_ORDER_SEED") if optimize != 'full' else None
                        saved = json.loads(Path(seed_file).read_text()) if seed_file else None
                        predicted_disabled,predicted_rom,order,prediction = order_solver.choose(
                            discovery_metadata,records,discovery_state,saved['order'] if saved else None,
                            int(os.environ.get("OS3K_LAYOUT_MARGIN") or "128"),
                            os.environ.get("ROM_REFERENCES", "1") == "1",cache=layout_cache)
                    script = work / "selected-order.lds"
                    order = object_order.generate_script(
                        groups,
                        {"order": order},
                        template,
                        script,
                    )
                    command[command.index("-T") + 1] = str(script)
                else:
                    predicted_disabled, predicted_rom, prediction = fast_layout.predict(
                        discovery_metadata,
                        records,
                        int(os.environ.get("OS3K_LAYOUT_MARGIN") or "128"),
                        os.environ.get("ROM_REFERENCES", "1") == "1",
                    )
                original_reloc_definition = None
                relocation_count = None
                if os.environ.get("OS3K_SINGLE_STAGE") == "1":
                    relocation_count = len(fixup_module().fixups(discovery_metadata))
                    index = next(
                        i
                        for i, a in enumerate(command)
                        if a.startswith("__os3k_reloc_size=")
                    )
                    original_reloc_definition = (index, command[index])
                    command[index] = "__os3k_reloc_size=" + str(relocation_count)
                    prediction["predicted_relocation_count"] = relocation_count
                    previous_count = int(
                        original_reloc_definition[1].split("=", 1)[1], 0
                    )
                    table_growth = 4 * (relocation_count - previous_count)
                    if "predicted_sizes" in prediction:
                        prediction["predicted_sizes"] = dict(
                            prediction["predicted_sizes"]
                        )
                        prediction["predicted_sizes"]["rom"] += table_growth
                        for candidate in prediction["internal_order_candidates"]:
                            candidate["sizes"]["rom"] += table_growth
                fast_attempt.update(prediction)
                base_disabled, base_rom = set(predicted_disabled), set(predicted_rom)
                base_script = (
                    command[command.index("-T") + 1] if "-T" in command else None
                )
                island_plans = []
                island_report = None
                if internal_orders and pc_islands.enabled():
                    projected, projected_state = order_solver.project(
                        discovery_metadata,
                        records,
                        discovery_state,
                        order,
                        int(os.environ.get("OS3K_LAYOUT_MARGIN") or "128"),
                        os.environ.get("ROM_REFERENCES", "1") == "1",
                        cache=layout_cache,
                    )
                    if full_plan is not None:
                        island_plans, island_report = full_plan
                    else:
                        island_plans, island_report = pc_islands.plan(
                            projected, records, projected_state, base_disabled,
                            int(os.environ.get("OS3K_ISLAND_MARGIN") or "512"),
                            boundary_filter=boundary_filter,
                        )
                    island_report.update(
                        enabled=True,
                        planning="discovery",
                        accepted=False,
                        predicted_pic_sizes=prediction.get("predicted_sizes"),
                        history=[],
                    )
                    fast_attempt["pc_islands"] = island_report
                # Merged strings can change representatives when islands alter
                # the link. Repair only diagnosed data references, with bounded
                # retries, before abandoning the entire island plan for PIC.
                archive_selection = archive_order.selected(discovery_map, command) if island_plans else {}
                trials = [(island_plans, set())] + ([([], set())] if island_plans else [])
                repairs = 0
                data_labels = {
                    site["label"] for record, _, _ in records
                    for site in record["sites"] if site["kind"] == "address"
                }
                for trial_index, (active_islands, retained_got) in enumerate(trials):
                    pc_islands.configure(records, active_islands)
                    chosen = {label for p in active_islands for label in p["labels"]}
                    predicted_disabled, predicted_rom = (
                        (base_disabled | retained_got) - chosen,
                        (base_rom - retained_got) | chosen,
                    )
                    if base_script is not None:
                        command[command.index("-T") + 1] = base_script
                    if active_islands:
                        island_script = work / "discovery-islands.lds"
                        pc_islands.script_with_islands(
                            Path(base_script), island_script, active_islands
                        )
                        command[command.index("-T") + 1] = str(island_script)
                    good = True
                    archives = set()
                    for record, target, archive in records:
                        assembled = compile_record(
                            record, target, predicted_disabled, predicted_rom
                        )
                        if assembled.returncode:
                            good = False
                            fast_attempt["rejected"] = "assembly"
                            break
                        if archive:
                            archives.add(archive)
                    if not good:
                        if island_report is not None:
                            island_report["history"].append(
                                {
                                    "phase": "islands" if active_islands else "PIC",
                                    "error": "assembly",
                                }
                            )
                        continue
                    for archive in archives:
                        members = [
                            target for _, target, owner in records if owner == archive
                        ]
                        run(
                            [AR, "r", archive, *members],
                            check=True,
                            stdout=subprocess.DEVNULL,
                        )
                    map_file = Path(str(output) + ".map")
                    with archive_order.frozen(
                        command, archive_selection if active_islands else {}, AR, run, work
                    ) as checked_command:
                        final = run(
                            [LD, *checked_command, "--cref", "-Map", map_file],
                            capture_output=True,
                            text=True,
                        )
                    fast_attempt["link_calls"] += 1
                    # Reuse this immutable snapshot until the next ld/objcopy write.
                    final_metadata = Image(output) if final.returncode == 0 else None
                    final_bad = (
                        overflow_sites(final_metadata, labels)
                        if final.returncode == 0
                        else set()
                    )
                    bad_islands = (
                        pc_islands.validate(final_metadata, active_islands)
                        if final.returncode == 0
                        else []
                    )
                    final_providers = (
                        object_order.resolution_providers(map_file, groups)
                        if final.returncode == 0
                        else {}
                    )
                    final_providers.pop("_GLOBAL_OFFSET_TABLE_", None)
                    for p in active_islands:
                        final_providers.pop(p["name"], None)
                    providers_match = (
                        final.returncode == 0 and final_providers == discovery_providers
                    )
                    fast_attempt["symbol_providers_preserved"] = providers_match
                    relocations_match = True
                    if final.returncode == 0 and relocation_count is not None:
                        try:
                            actual_count = len(fixup_module().fixups(final_metadata))
                            relocations_match = actual_count == relocation_count
                            fast_attempt["final_relocation_count"] = actual_count
                        except (ValueError, KeyError) as error:
                            relocations_match = False
                            fast_attempt["relocation_error"] = str(error)
                    ram_guard = True
                    if (
                        active_islands
                        and final.returncode == 0
                        and prediction.get("predicted_sizes")
                    ):
                        ram_guard = (
                            final_metadata.values["__os3k_ram_size"]
                            <= prediction["predicted_sizes"]["ram"]
                        )
                    if island_report is not None:
                        island_report["RAM_guard_passed"] = ram_guard
                        island_report["history"].append(
                            dict(
                                phase="islands" if active_islands else "PIC",
                                link_returncode=final.returncode,
                                bad_sites=sorted(final_bad),
                                bad_islands=bad_islands,
                                retained_got=sorted(retained_got),
                                diagnostic=final.stderr[-3000:] if final.returncode else "",
                            )
                        )
                    if (
                        final.returncode == 0
                        and not final_bad
                        and not bad_islands
                        and providers_match
                        and relocations_match
                        and ram_guard
                    ):
                        if island_report is not None:
                            island_report.update(
                                accepted=bool(active_islands),
                                islands=active_islands,
                                remaining_islands=len(active_islands),
                                converted_calls=len(chosen),
                                both_hops_checked=True,
                                actual_sizes=pc_islands.sizes(final_metadata),
                                PIC_retry=bool(island_plans and not active_islands),
                                archive_order_frozen=bool(active_islands and archive_selection),
                                data_repair_attempts=repairs,
                                retained_got=sorted(retained_got),
                            )
                        import object_order

                        state = object_order.describe(
                            final_metadata, map_file, groups, records, order
                        )
                        # Resolution is preserved by retaining command/archive order.
                        # The final checked link and displacement check are mandatory.
                        for key in (
                            "rejected",
                            "bad_sites",
                            "diagnostic",
                            "final_returncode",
                        ):
                            fast_attempt.pop(key, None)
                        fast_attempt["accepted"] = True
                        fast_attempt["total_seconds"] = time.perf_counter() - started
                        report = {
                            "candidates": len(labels),
                            "fallback": len(predicted_disabled),
                            "direct": len(labels - predicted_disabled),
                            "relaxation_passes": 1,
                            "total_link_passes": fast_attempt["link_calls"],
                            "safety_fallback": False,
                            "rom_references": os.environ.get("ROM_REFERENCES", "1"),
                            "pass_history": [
                                {"pass": 1, "phase": "discovery"},
                                {"pass": 2, "phase": "checked-final"},
                            ],
                            "fast_layout": fast_attempt,
                            "invocation": args,
                            "cwd": str(Path.cwd()),
                            "object_order": ordering or "incumbent",
                        }
                        if island_report is not None:
                            report["pass_history"] = [{"pass": 1, "phase": "discovery"}]
                            for entry in island_report["history"]:
                                report["pass_history"].append({
                                    "pass": len(report["pass_history"]) + 1,
                                    "phase": "checked-" + entry["phase"],
                                })
                                if "diagnostic_link_returncode" in entry:
                                    report["pass_history"].append({
                                        "pass": len(report["pass_history"]) + 1,
                                        "phase": "diagnostic-only",
                                    })
                        report["render_cache"] = _render_stats()
                        report["tst_cleanup"] = cleanup_stats(
                            records, predicted_disabled, final_metadata
                        )
                        Path(str(output) + ".order.json").write_text(
                            json.dumps(state) + "\n"
                        )
                        Path(str(output) + ".calls.json").write_text(
                            json.dumps(report) + "\n"
                        )
                        with Path(str(output) + ".passes.jsonl").open("a") as log:
                            log.write(json.dumps(report) + "\n")
                        discovery.unlink(missing_ok=True)
                        sys.stderr.write(final.stderr)
                        return 0
                    fast_attempt["rejected"] = "final-link-or-displacement"
                    fast_attempt["bad_sites"] = sorted(final_bad)[:20]
                    if final.returncode == 0:
                        shutil.copy2(output, str(output) + ".fast-rejected")
                        shutil.copy2(discovery, str(output) + ".fast-discovery")
                    fast_attempt["diagnostic"] = final.stderr[-3000:]
                    fast_attempt["final_returncode"] = final.returncode
                    if active_islands and repairs < 2:
                        diagnostic_metadata = final_metadata
                        if final.returncode:
                            # Never package or execute this possibly truncated ELF.
                            # It exists only to inspect resolved relocation targets.
                            diagnostic_path = work / "island-diagnostic.elf"
                            diagnostic_command = command.copy()
                            diagnostic_command[diagnostic_command.index("-o") + 1] = str(diagnostic_path)
                            with archive_order.frozen(
                                diagnostic_command, archive_selection, AR, run, work
                            ) as checked_command:
                                diagnostic = run(
                                    [LD, *checked_command, "--noinhibit-exec"],
                                    capture_output=True, text=True,
                                )
                            fast_attempt["link_calls"] += 1
                            island_report["history"][-1]["diagnostic_link_returncode"] = diagnostic.returncode
                            if diagnostic.returncode == 0 and diagnostic_path.exists():
                                try:
                                    diagnostic_metadata = Image(diagnostic_path)
                                except (OSError, ValueError, KeyError, ELFError):
                                    diagnostic_metadata = None
                        if diagnostic_metadata is not None:
                            bad_data = overflow_sites(diagnostic_metadata, labels)
                            # Calls/hops and unknown linker failures retain the
                            # established whole-PIC fallback. No semantic proof
                            # or optimization eligibility is relaxed here.
                            if (
                                bad_data and bad_data <= data_labels
                                and not bad_data & (predicted_disabled | chosen)
                                and not pc_islands.validate(diagnostic_metadata, active_islands)
                            ):
                                repairs += 1
                                trials.insert(trial_index + 1, (active_islands, retained_got | bad_data))
                                island_report["history"][-1]["repair_data_sites"] = sorted(bad_data)
                # No island symbols/sections may leak into the established
                # iterative fallback after a failed fast prediction.
                pc_islands.configure(records, [])
                if base_script is not None:
                    command[command.index("-T") + 1] = base_script
                predicted_disabled, predicted_rom = base_disabled, base_rom
            else:
                fast_attempt["rejected"] = "discovery-link"
            if found.returncode == 0 and original_reloc_definition is not None:
                command[original_reloc_definition[0]] = original_reloc_definition[1]
            discovery.unlink(missing_ok=True)
        disabled = set(data_labels)
        classified_data = False
        rom_labels = set()
        history = []
        safety_fallback = False
        max_passes = max(1, int(os.environ.get("MAX_RELAX_PASSES", "8")))
        output = Path(args[args.index("-o") + 1])
        while True:
            if len(history) >= max_passes:
                disabled = set(labels)
                safety_fallback = True
            archives = set()
            for record, target, archive in records:
                result = compile_record(record, target, disabled, rom_labels)
                if result.returncode:
                    # An assembler-resolved same-section call may overflow before ld.
                    local = {s["label"] for s in record["sites"]}
                    if local <= disabled:
                        sys.stderr.write(result.stderr)
                        return result.returncode
                    disabled.update(local)
                    result = compile_record(record, target, disabled, rom_labels)
                    if result.returncode:
                        sys.stderr.write(result.stderr)
                        return result.returncode
                if archive:
                    archives.add(archive)
            for archive in archives:
                objects = [target for _, target, a in records if a == archive]
                run([AR, "r", archive, *objects], check=True, stdout=subprocess.DEVNULL)
            result = run(
                [LD, *command, "--noinhibit-exec"], capture_output=True, text=True
            )
            history.append(
                {
                    "pass": len(history) + 1,
                    "disabled_candidates": len(disabled),
                    "phase": "classification" if not classified_data else "range-check",
                }
            )
            if not output.exists():
                sys.stderr.write(result.stderr)
                return result.returncode or 1
            if not classified_data:
                eligible = set()
                eligible_rom = set()
                overflow_sites(output, labels, eligible, eligible_rom)
                if os.environ.get("ROM_REFERENCES", "1") == "1":
                    rom_labels = eligible_rom & data_labels
                enabled = (eligible & data_labels) | rom_labels
                if not safety_fallback:
                    disabled -= enabled
                classified_data = True
                history[-1]["ram_candidates"] = len(eligible & data_labels)
                history[-1]["rom_candidates"] = len(rom_labels)
                if enabled and not safety_fallback:
                    continue
            bad = overflow_sites(output, labels) - disabled
            if (
                not bad
                and result.returncode == 0
                and "relocation truncated to fit" not in result.stderr
            ):
                sys.stderr.write(result.stderr)
                break
            if not bad:
                sys.stderr.write(result.stderr)
                return result.returncode or 1
            history[-1]["new_range_fallbacks"] = len(bad)
            disabled.update(bad)
        # Re-link normally, so unrelated failures always fail the build.
        map_file = Path(str(output) + ".map")
        result = run([LD, *command, "--cref", "-Map", map_file])
        if result.returncode == 0:
            report = {
                "candidates": len(labels),
                "fallback": len(disabled),
                "direct": len(labels - disabled),
                "relaxation_passes": len(history),
                "total_link_passes": len(history) + 1,
                "safety_fallback": safety_fallback,
                "rom_references": os.environ.get("ROM_REFERENCES", "1"),
                "pass_history": history,
                "invocation": args,
                "cwd": str(Path.cwd()),
            }
            import object_order

            state = object_order.describe(output, map_file, groups, records, order)
            Path(str(output) + ".order.json").write_text(
                json.dumps(state, indent=2) + "\n"
            )
            if fast_attempt:
                report["fast_layout"] = fast_attempt
                report["total_link_passes"] += fast_attempt["link_calls"]
            report["render_cache"] = _render_stats()
            report["tst_cleanup"] = cleanup_stats(records, disabled, output)
            report["object_order"] = ordering or "incumbent"
            Path(str(output) + ".calls.json").write_text(
                json.dumps(report, indent=2) + "\n"
            )
            with Path(str(output) + ".passes.jsonl").open("a") as log:
                log.write(json.dumps(report) + "\n")
        return result.returncode


def _dispatch_full(args, callback):
    if os.environ.get('OS3K_OPTIMIZE','full') == 'full':
        import full_search
        import linker_layout
        script = Path(args[args.index('-T')+1]).resolve() if '-T' in args else None
        if full_search.current() is None and linker_layout.is_builtin(script,ROOT):
            return full_search.optimize(args,callback)
    return callback(args)


def linker(args):
    with render_cache.scope(), link_cache.scope(), elf_snapshot.scope():
        return _dispatch_full(args,_linker)


def cleanup_stats(records, disabled, output):
    image = Image(output)
    folds = [
        s
        for r, _, _ in records
        for s in r["sites"]
        if s.get("fold") and s["label"] + "__ea" in image.values
    ]
    tails = [
        s
        for r, _, _ in records
        for s in r["sites"]
        if s.get("tail") and s["label"] in image.values and s["label"] not in disabled
    ]
    post = post_cleanup.stats(records, disabled, image)
    removed_tst = sum(s["kind"] == "TST" for s in post["sites"])
    return {
        "enabled": flag_cleanup.enabled(),
        "removed_live_tst": removed_tst,
        "instruction_bytes_removed": 2 * removed_tst,
        "operand_folding": {
            "enabled": operand_folding.enabled(),
            "folded": len(folds),
            "field_offsets": sum(s["fold"]["field"] != 0 for s in folds),
            "instruction_bytes_removed": -sum(operand_folding.delta(s) for s in folds),
            "tail_jumps": len(tails),
            "rtl_proofs": sum(s["fold"]["proof"] == "rtl-dead-after" for s in folds),
        },
        "a5_cleanup": a5_cleanup.live_stats(records, Image(output)),
        "asm_liveness": asm_liveness.live_stats(records, disabled, Image(output)),
        "post_cleanup": post,
    }


def fixup_module():
    spec = importlib.util.spec_from_file_location(
        "os3k_fixups", ROOT / "os3k/fixups.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _package_once(args):
    return image_package.package_image(
        args,linker=linker,run=run,prefix=PREFIX,fixup_module=fixup_module)


def package(args):
    with render_cache.scope(), link_cache.scope() as cache, elf_snapshot.scope() as elf_cache:
        status = _dispatch_full(args,_package_once)
        if status == 0:
            report = Path(str(args[args.index("-o") + 1]) + ".calls.json")
            if report.exists():
                linked = json.loads(report.read_text())
                linked["link_cache"] = dict(cache.stats)
                linked["elf_cache"] = dict(elf_cache.stats)
                report.write_text(json.dumps(linked) + "\n")
        return status


if __name__ == "__main__":
    mode, *arguments = sys.argv[1:]
    sys.exit(
        compiler(arguments)
        if mode == "cc"
        else package(arguments) if mode == "package" else linker(arguments)
    )
