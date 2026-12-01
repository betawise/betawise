"""Bounded object-order evaluation from one resolved discovery ELF.

This is an approximate placement model, not a replacement for GNU ld. Actual
ranges, selected symbol providers and relocation-table size must be checked.
"""

import bisect
import copy
import os
from elf_reader import Image, GOT_OFFSETS
import time
import object_order
from layout_model import read_model, rom_sites, overflowing, got_storage_delta


def _evaluate(model, state, order, margin=128, rom_addresses=True, projection=False):
    groups = [g for g in state["groups"] if g["size"]]
    by_id = {g["id"]: g for g in groups}
    bulk = [g["id"] for g in groups if g["bulk"]]
    bulk_ids = set(bulk)
    order = [k for k in order if k in by_id and k not in bulk_ids]
    present = set(order)
    order += [g["id"] for g in groups if g["id"] not in present and not g["bulk"]]
    order += bulk
    intervals = sorted((g["start"], g["end"], g["id"]) for g in groups)
    starts = [g[0] for g in intervals]

    def owner(address):
        i = bisect.bisect_right(starts, address) - 1
        return intervals[i][2] if i >= 0 and address < intervals[i][1] else None

    lo, hi = min(starts), max(g[1] for g in intervals)
    events = {k: [] for k in by_id}
    for label, address in model["addresses"].items():
        key = owner(address)
        if key:
            events[key].append((address, label))
    for key in events:
        events[key].sort()
    positions = {k: [a for a, _ in events[k]] for k in events}
    rom = rom_sites(model, rom_addresses)
    enabled = model["ram"] | rom
    rounds = 0
    while True:
        rounds += 1
        prefix = {}
        bases = {}
        cursor = lo
        for key in order:
            p = [0]
            for _, label in events[key]:
                p.append(p[-1] + (model["deltas"][label] if label in enabled else 0))
            prefix[key] = p
            bases[key] = cursor
            cursor += by_id[key]["size"] + p[-1]

        def moved(address):
            key = owner(address)
            if key:
                return (
                    bases[key]
                    + address
                    - by_id[key]["start"]
                    + prefix[key][bisect.bisect_left(positions[key], address)]
                )
            if address >= hi:
                return address + cursor - hi
            return address

        bad = overflowing(model, enabled, rom, moved, margin)
        if not bad:
            break
        enabled -= bad
        if rounds > len(rom) + 1:
            raise RuntimeError("Nonmonotonic order evaluation")
    slots = sum(
        any(label is None or label not in enabled for label in users)
        for users in model["slots"].values()
    )
    oldgot = model["values"]["__os3k_got_size"]
    # Account for GOT entries without a visible GOT relocation. Do not assume
    # a smaller count if the discovery ELF does not support our slot model.
    residual = max(0, oldgot // 4 - 3 - len(model["slots"])) if oldgot else 0
    got = 4 * (3 + slots + residual) if slots + residual else 0
    storage_delta = got_storage_delta(model["values"], got)
    ram = model["values"]["__os3k_ram_size"] + storage_delta
    rom_size = model["values"]["__os3k_rom_size"] + storage_delta + cursor - hi
    result = dict(
        order=order,
        disabled=set(model["sites"]) - enabled,
        rom_labels=enabled & rom,
        sizes={"ram": ram, "rom": rom_size, "got": got},
        iterations=rounds,
        direct=len(enabled),
    )
    if projection:
        result["moved"] = moved
        result["groups"] = [
            dict(
                by_id[key],
                start=bases[key],
                end=bases[key] + by_id[key]["size"] + prefix[key][-1],
                size=by_id[key]["size"] + prefix[key][-1],
            )
            for key in order
        ]
    return result


class LayoutResults:
    """One frozen discovery snapshot; returned containers are never shared.

    Construct a new instance for a new discovery ELF/model or group geometry.
    No filename cache or filesystem checks are involved in candidate lookup.
    """
    def __init__(self, model, state, enabled=None):
        self.model = copy.deepcopy(model)
        self._state = copy.deepcopy(state)
        self.enabled = os.environ.get("OS3K_LAYOUT_CACHE", "1") != "0" if enabled is None else enabled
        self._groups = [g for g in self._state["groups"] if g["size"]]
        self._ids = {g["id"] for g in self._groups}
        self._bulk = [g["id"] for g in self._groups if g["bulk"]]
        self._bulk_ids = set(self._bulk)
        self._flat_metadata = all(
            type(value) in (str, int, float, bool, type(None))
            for group in self._groups for value in group.values()
        )
        self._results = {}
        self.stats = dict(requests=0, hits=0, computations=0, entries=0)

    def evaluate(self, order, margin=128, rom_addresses=True, projection=False):
        self.stats["requests"] += 1
        normalized = [key for key in order if key in self._ids and key not in self._bulk_ids]
        present = set(normalized)
        normalized += [g["id"] for g in self._groups if g["id"] not in present and not g["bulk"]]
        normalized += self._bulk
        key = tuple(normalized), margin, bool(rom_addresses)
        if self.enabled and key in self._results:
            self.stats["hits"] += 1
            result = self._results[key]
        else:
            self.stats["computations"] += 1
            result = _evaluate(self.model, self._state, normalized, margin, rom_addresses,
                               projection=True if self.enabled else projection)
            if not self.enabled:
                if projection and not self._flat_metadata:
                    result["groups"] = copy.deepcopy(result["groups"])
                return result
            self._results[key] = result
            self.stats["entries"] = len(self._results)
        output = {k: v for k, v in result.items() if k not in {"groups", "moved"}}
        for name in ["order", "disabled", "rom_labels", "sizes"]:
            output[name] = result[name].copy()
        if projection:
            output["groups"] = (
                [dict(group) for group in result["groups"]]
                if self._flat_metadata else copy.deepcopy(result["groups"])
            )
            output["moved"] = result["moved"]
        return output


def evaluate(model, state, order, margin=128, rom_addresses=True, projection=False, cache=None):
    if cache is not None:
        return cache.evaluate(order, margin, rom_addresses, projection)
    return _evaluate(model, state, order, margin, rom_addresses, projection)


def choose(elf, records, state, seed=None, margin=128, rom_addresses=True, cache=None):
    start = time.perf_counter()
    if not any(group["size"] for group in state["groups"]):
        import fast_layout

        disabled, rom, report = fast_layout.predict(elf, records, margin, rom_addresses)
        report.update(selected_order="fixed-entry", internal_order_candidates=[])
        return disabled, rom, state["order"], report
    if cache is None:
        cache = LayoutResults(read_model(elf, records), state)
    model = cache.model
    candidates = [("discovery", state["order"]), ("input", [])]
    if seed is not None:
        candidates.append(("saved-seed", seed))
    candidates += object_order.candidate_orders(state)
    evaluated = []
    seen = set()
    for name, order in candidates:
        r = evaluate(model, state, order, margin, rom_addresses, cache=cache)
        signature = tuple(r["order"])
        if signature in seen:
            continue
        seen.add(signature)
        r["name"] = name
        evaluated.append(r)
    winner = min(
        enumerate(evaluated),
        key=lambda p: (p[1]["sizes"]["ram"], p[1]["sizes"]["rom"], p[0]),
    )[1]
    report = {
        "layout_cache": cache.stats,
        "internal_order_candidates": [
            {
                "name": r["name"],
                "order": r["order"],
                "sizes": r["sizes"],
                "iterations": r["iterations"],
            }
            for r in evaluated
        ],
        "selected_order": winner["name"],
        "prediction_seconds": time.perf_counter() - start,
        "predicted_sizes": winner["sizes"],
        "internal_iterations": winner["iterations"],
        "margin": margin,
        "predicted_direct": winner["direct"],
        "live_sites": len(model["addresses"]),
    }
    return winner["disabled"], winner["rom_labels"], winner["order"], report


def project(elf, records, state, order, margin=128, rom_addresses=True, model=None, cache=None):
    """Predict remaining GOT references/boundaries without another linker call.

    The global ROM shift from GOT/table sizing cancels from branch distances.
    Unknown cleanup/alignment drift is covered by the island planning margin,
    with a checked final link and a plain-PIC retry on any failed prediction.
    """
    from types import SimpleNamespace

    image = Image(elf)
    if not any(g["size"] for g in state["groups"]):
        return image, state
    if cache is not None:
        model = cache.model
    elif model is None:
        model = read_model(image, records)
    placement = evaluate(model, state, order, margin, rom_addresses, projection=True, cache=cache)
    moved = placement["moved"]
    values = dict(image.values)
    values.update({name: moved(value) for name, value in model["addresses"].items()})
    values.update({name: moved(value) for name, value in image.values.items() if name.startswith('__bw_targetpc_')})
    places = {value + 2: name for name, value in model["addresses"].items()}
    relocations = []
    for rel in image.relocations:
        if rel.kind not in GOT_OFFSETS:
            continue
        label = places.get(rel.offset)
        if label is not None and label not in placement["disabled"]:
            continue  # Already-direct users do not retain a GOT slot.
        target = (
            moved(rel.target)
            if image.sections.get(rel.symbol.section) == ".rom"
            else rel.target
        )
        relocations.append(
            SimpleNamespace(
                kind=rel.kind,
                symbol=rel.symbol,
                addend=rel.addend,
                target=target,
                offset=values[label] + 2 if label is not None else moved(rel.offset),
            )
        )
    direct_ranges = [
        dict(
            label=label,
            source=moved(model["addresses"][label]) + model.get('pc_offsets',{}).get(label,2),
            target=moved(model["targets"][label]),
        )
        for label in placement["rom_labels"]
    ]
    projected = SimpleNamespace(
        values=values,
        sections=image.sections,
        relocations=relocations,
        direct_ranges=direct_ranges,
    )
    return projected, dict(state, groups=placement["groups"], order=placement["order"])
