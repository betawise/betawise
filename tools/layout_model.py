"""Shared resolved targets, candidate sizes and conservative range checks."""

from elf_reader import Image, GOT_OFFSETS
import flag_cleanup
import operand_folding


def read_model(elf, records, got_kinds=GOT_OFFSETS):
    image = Image(elf)
    names = image.sections
    sites = {s["label"]: s for record, _, _ in records for s in record["sites"]}
    values = image.values
    addresses = {s.name: s.value for s in image.symbols if s.name in sites}
    sources = {s.name: s.section for s in image.symbols if s.name in sites}
    places = {a + 2: key for key, a in addresses.items()}
    targets, sections, slots = {}, {}, {}
    for rel in image.relocations:
        if rel.kind not in got_kinds:
            continue
        slots.setdefault((rel.symbol.key, rel.addend), []).append(
            places.get(rel.offset)
        )
        if rel.offset in places:
            label = places[rel.offset]
            targets[label] = rel.target & 0xFFFFFFFF
            sections[label] = rel.symbol.section
    ram, rom = set(), set()
    for label, target in targets.items():
        s = sites[label]
        fold = s.get("fold") if operand_folding.enabled() else None
        is_ram = names.get(sections[label]) in {
            ".ram",
            ".rom.ram",
            ".data",
            ".bss",
            ".got",
        }
        if fold and (is_ram or fold["pc"]):
            target += fold["field"]
            targets[label] = target
        if names.get(sections[label]) in {".ram", ".rom.ram", ".data", ".bss", ".got"}:
            if s.get("kind") == "address" and 0 <= target - 0x80000000 <= 32767:
                ram.add(label)
        elif sections[label] == sources[label] and str(sections[label]).isdigit():
            rom.add(label)
    removable = set().union(
        *(flag_cleanup.removable_sites(record) for record, _, _ in records)
    )
    deltas = {
        key: flag_cleanup.site_delta(sites[key], removable, key in rom)
        for key in addresses
    }
    return dict(
        sites=sites,
        addresses=addresses,
        targets=targets,
        ram=ram,
        rom=rom,
        deltas=deltas,
        slots=slots,
        values=dict(values),
        pc_offsets={label: values[site['label'].replace('__bw_call_', '__bw_targetpc_')] - addresses[label] - site['call_saved']
                    for label, site in sites.items() if site.get('call_proof') and label in addresses},
    )


def rom_sites(model, rom_addresses):
    return {
        label
        for label in model["rom"]
        if rom_addresses or model["sites"][label].get("kind", "call") == "call"
    }


def overflowing(model, enabled, rom, moved, margin):
    return {
        label
        for label in enabled & rom
        if not -32768 + margin
        <= moved(model["targets"][label]) - moved(model["addresses"][label]) - model.get('pc_offsets', {}).get(label, 2)
        <= 32767 - margin
    }


def got_storage_delta(values, got):
    """Account for the change in initialized GOT storage."""
    return got - values["__os3k_got_size"]
