"""Weighted PC-relative island networks; never changes canonical GOT objects.

Plan from the projected discovery layout, preserve object order/providers,
then check every hop in the final link. Each resolved target gets a bounded
shared BRA.W network. Unsupported or rejected sites retain their GOT sequence.
"""

import bisect
import copy
import hashlib
import os
from elf_reader import Image, GOT_OFFSETS, R_68K_PC16


def enabled():
    return os.environ.get("OS3K_PC_ISLANDS", "1") == "1"


def sizes(image):
    return {k: image.values["__os3k_" + k + "_size"] for k in ("ram", "rom", "got")}


class PlanCache:
    """Invocation-local immutable geometry and translated-network reuse."""
    def __init__(self):
        self.networks = {}
        self.geometries = {}
        self.stats = dict(network_requests=0, network_hits=0, geometry_hits=0)

    def adjacency(self, boundaries, margin):
        positions = tuple(b['address'] for b in boundaries)
        origin = positions[0] if positions else 0
        key = tuple(at - origin for at in positions), margin
        if key in self.geometries:
            self.stats['geometry_hits'] += 1
            return self.geometries[key]
        result = _adjacency(boundaries, margin)
        self.geometries[key] = result
        return result

    def network(self, group, others, boundaries, adjacency, margin, weight, cap):
        self.stats['network_requests'] += 1
        if not isinstance(adjacency, _Adjacency):
            return _network_candidates(group, others, boundaries, adjacency, margin, weight, cap)
        target = group[0]['target']
        key = (tuple((c['pc'] - target, c.get('site',{}).get('call_saved',2)) for c in group),
               tuple((b['address'] - target, b.get('padding', 0)) for b in boundaries),
               others, margin, weight, cap, adjacency.token)
        if key in self.networks:
            self.stats['network_hits'] += 1
            return copy.deepcopy(self.networks[key])
        result = _network_candidates(group, others, boundaries, adjacency, margin, weight, cap)
        self.networks[key] = copy.deepcopy(result)
        return result


class _Adjacency(list):
    def __init__(self, rows):
        super().__init__(rows)
        self.token = object()
        self.bits = [sum(1 << child for child in row) for row in self]


def _adjacency(boundaries, margin):
    positions = [b['address'] for b in boundaries]
    lower, upper = -32768 + margin, 32767 - margin
    if positions != sorted(positions):
        return _Adjacency([[j for j,b in enumerate(positions) if j != i and lower <= at-b-2 <= upper]
                for i,at in enumerate(positions)])
    return _Adjacency([[j for j in range(bisect.bisect_left(positions, at - upper - 2),
                              bisect.bisect_right(positions, at - lower - 2)) if j != i]
            for i, at in enumerate(positions)])


def _network_candidates(group, other_users, boundaries, adjacency, margin, weight, cap):
    """Bounded greedy trees; retain profitable prefixes and all shallower caps."""
    target = group[0]["target"]
    positions = [b["address"] for b in boundaries]
    n = len(group)
    all_calls = (1 << n) - 1

    def reaches(target, pc):
        return -32768 + margin <= target - pc <= 32767 - margin

    # Prefix bitsets answer caller-coverage intervals without scanning every
    # caller for every boundary. Preserve original caller indices for tie breaks.
    callers = sorted((c['pc'], j) for j, c in enumerate(group))
    pcs = [pc for pc, _ in callers]
    prefix = [0]
    for _, j in callers:
        prefix.append(prefix[-1] | (1 << j))
    lower, upper = -32768 + margin, 32767 - margin
    masks = [prefix[bisect.bisect_right(pcs, at - lower)] ^
             prefix[bisect.bisect_left(pcs, at - upper)] for at in positions]
    root_neighbors = (list(range(bisect.bisect_left(positions, target - upper - 2),
                                 bisect.bisect_right(positions, target - lower - 2)))
                      if positions == sorted(positions) else
                      [i for i, at in enumerate(positions) if reaches(target, at+2)])
    adjacency_bits = getattr(adjacency, "bits", None)
    root_bits = sum(1 << child for child in root_neighbors)
    best = None
    best_rank = (0, 0, 0)
    for depth_cap in range(1, cap + 1):
        parents = {}
        depths = {}
        covered = 0
        while covered != all_calls:
            choices = []
            # Existing nodes are possible zero-cost parents. A BFS from each
            # parent finds short new paths; no path can contain a repeated node.
            for parent in [None] + sorted(parents):
                parent_depth = depths[parent] if parent is not None else 0
                if parent_depth >= depth_cap:
                    continue
                visited = set(parents)
                visited_bits = sum(1 << child for child in parents)
                def children(node):
                    nonlocal visited_bits
                    if adjacency_bits is None:
                        result = []
                        for child in root_neighbors if node is None else adjacency[node]:
                            if child not in visited:
                                visited.add(child)
                                result.append(child)
                        return result
                    remaining = (root_bits if node is None else adjacency_bits[node]) & ~visited_bits
                    visited_bits |= remaining
                    result = []
                    while remaining:
                        bit = remaining & -remaining
                        result.append(bit.bit_length()-1)
                        remaining ^= bit
                    return result
                queue = [((child,), masks[child]) for child in children(parent)]
                for trail, mask in queue:
                    hits = mask & ~covered
                    if hits:
                        choices.append((trail, parent, parent_depth, hits))
                    if parent_depth + len(trail) >= depth_cap:
                        continue
                    for child in children(trail[-1]):
                        queue.append((trail + (child,), mask | masks[child]))
            if not choices:
                break
            primary = min(
                (-c[3].bit_count() / len(c[0]), len(c[0]), c[2] + len(c[0]))
                for c in choices
            )
            tied = [
                c
                for c in choices
                if (-c[3].bit_count() / len(c[0]), len(c[0]), c[2] + len(c[0]))
                == primary
            ]

            def tie(c):
                trail, parent, _, hits = c
                distance = sum(
                    min(abs(group[j]["pc"] - positions[i]) for i in trail)
                    for j in range(n)
                    if hits & (1 << j)
                )
                return distance, trail, -1 if parent is None else parent

            trail, parent, parent_depth, hits = min(tied, key=tie)
            for child in trail:
                parent_depth += 1
                parents[child] = parent
                depths[child] = parent_depth
                parent = child
            covered |= hits
            # Assign callers to the shortest available chain, then discard any
            # node that is neither an entry nor an ancestor of an entry.
            assignments = {}
            for j, c in enumerate(group):
                eligible = [i for i in parents if masks[i] & (1 << j)]
                if eligible:
                    assignments[j] = min(
                        eligible,
                        key=lambda i: (depths[i], abs(positions[i] - c["pc"]), i),
                    )
            used = set()
            for at in assignments.values():
                while at is not None and at not in used:
                    used.add(at)
                    at = parents[at]
            complete = not other_users and len(assignments) == n
            ram = 4 if complete else 0
            padding = sum(boundaries[i].get("padding", 0) for i in used)
            rom = sum(group[j].get('site',{}).get('call_saved',2) for j in assignments) - 4 * len(used) - padding + ram
            score = weight * ram + rom
            rank = (score, -len(used), -sum(depths[i] for i in assignments.values()))
            if score > 0 and (complete or rom > 0) and rank > best_rank:
                best_rank = rank
                best = dict(
                    parents={i: parents[i] for i in used},
                    depths={i: depths[i] for i in used},
                    assignments=assignments,
                    ram=ram,
                    rom=rom,
                    score=score,
                    complete=complete,
                )
    return best


def _placement(image, state, plans):
    """Project only the additional code changes on top of the PIC projection."""
    import bisect

    groups = sorted((g for g in state["groups"] if g["size"]), key=lambda g: g["start"])
    if not groups:
        return lambda value: value, {}
    starts = [g["start"] for g in groups]

    def owner(value):
        index = bisect.bisect_right(starts, value) - 1
        return index if index >= 0 and value < groups[index]["end"] else None

    events = [[] for _ in groups]
    for p in plans:
        for label in p["labels"]:
            at = image.values[label]
            index = owner(at)
            if index is not None:
                events[index].append((at, p.get('call_savings',{}).get(label,2)))
    for group in events:
        group.sort()
    event_positions = [[at for at, _ in group] for group in events]
    prefixes = []
    for group in events:
        prefix = [0]
        for _, saving in group: prefix.append(prefix[-1] + saving)
        prefixes.append(prefix)
    inserts = {}
    for p in plans:
        inserts.setdefault((p["boundary"]["group"], p["boundary"]["side"]), []).append(
            p
        )
    bases = []
    cursor = starts[0]
    addresses = {}
    for g, changes in zip(groups, events):
        for side in ["start", "end"]:
            if side == "end":
                cursor += g["size"] - sum(saving for _, saving in changes)
            here = inserts.get((g["id"], side), [])
            if here:
                cursor = (cursor + 1) & ~1
                for p in sorted(here, key=lambda p: p["name"]):
                    addresses[p["name"]] = cursor
                    cursor += 4
            if side == "start":
                bases.append(cursor)
    hi = max(g["end"] for g in groups)

    def moved(value):
        index = owner(value)
        if index is not None:
            return (
                bases[index]
                + value
                - groups[index]["start"]
                - prefixes[index][bisect.bisect_left(event_positions[index], value)]
            )
        return value + cursor - hi if value >= hi else value

    return moved, addresses


def _prune_ranges(image, state, plans, margin):
    """Drop whole networks on predicted overflow; never add new GOT users."""
    # Pruning the first overflow affects later choices. Use address order,
    # independent of the set/hash order used to construct the projection.
    direct_ranges = sorted(
        getattr(image, "direct_ranges", []),
        key=lambda ref: (ref["source"], ref["target"], ref.get("label", "")),
    )
    removed = []
    while plans:
        moved, addresses = _placement(image, state, plans)
        by_name = {p["name"]: p for p in plans}
        bad = set()
        for p in plans:
            destination = p.get("destination", p["target_name"])
            target = (
                addresses[destination] if destination in by_name else moved(p["target"])
            )
            if (
                not -32768 + margin
                <= target - addresses[p["name"]] - 2
                <= 32767 - margin
            ):
                bad.add(p["network"])
            for label in p["labels"]:
                extra = p["call_pc_offsets"][label]
                if (
                    not -32768 + margin
                    <= addresses[p["name"]] - moved(image.values[label]) - extra
                    <= 32767 - margin
                ):
                    bad.add(p["network"])
        if not bad:
            for ref in direct_ranges:
                old = ref["target"] - ref["source"]
                new = moved(ref["target"]) - moved(ref["source"])
                if (
                    -32768 <= old <= 32767
                    and not min(-32768 + 128, old) <= new <= max(32767 - 128, old)
                ):
                    lo, hi = sorted((ref["source"], ref["target"]))
                    contributions = {}
                    for p in plans:
                        delta = 4 * int(lo <= p["boundary"]["address"] < hi)
                        delta -= sum(
                            p.get('call_savings',{}).get(label,2)
                            for label in p["labels"] if lo <= image.values[label] < hi
                        )
                        contributions[p["network"]] = (
                            contributions.get(p["network"], 0) + delta
                        )
                    candidates = [
                        (p["network_score"] / contributions[p["network"]], p["network"])
                        for p in plans
                        if contributions[p["network"]] > 0
                    ]
                    if candidates:
                        bad.add(min(candidates)[1])
                        break
        if not bad:
            return plans, removed
        removed.extend(sorted(bad))
        plans = [p for p in plans if p["network"] not in bad]
    return plans, removed


def plan(
    image,
    records,
    state,
    disabled,
    margin=512,
    ram_weight=None,
    max_depth=None,
    boundary_filter=None,
    context=None,
):
    ram_weight = (
        int(os.environ.get("OS3K_ISLAND_RAM_WEIGHT", "4"))
        if ram_weight is None
        else ram_weight
    )
    max_depth = (
        int(os.environ.get("OS3K_ISLAND_MAX_DEPTH", "2"))
        if max_depth is None
        else max_depth
    )
    if ram_weight < 0 or not 1 <= max_depth <= 4:
        raise ValueError("island RAM weight must be nonnegative and depth must be 1..4")
    sites = {s["label"]: (r, s) for r, _, _ in records for s in r["sites"]}
    places = {image.values[name] + 2: name for name in sites if name in image.values}
    users = {}
    calls = {}
    for rel in image.relocations:
        if rel.kind not in GOT_OFFSETS:
            continue
        key = (rel.symbol.key, rel.addend)
        label = places.get(rel.offset)
        users.setdefault(key, []).append(label)
        if label is None or label not in disabled:
            continue
        record, site = sites[label]
        if (
            site.get("kind", "call") != "call"
            or not isinstance(rel.symbol.section, int)
            or image.sections[rel.symbol.section] != ".rom"
        ):
            continue
        calls.setdefault(key, []).append(
            dict(
                label=label,
                site=site,
                record=record,
                pc=(image.values[label.replace('__bw_call_', '__bw_targetpc_')] - site['call_saved']
                    if site.get('call_proof') else image.values[label] + 2 + (2 if site.get("tail_restore") else 0)),
                target=rel.target,
                name=rel.symbol.name,
            )
        )
    unique = {}
    for group in state["groups"]:
        if not group["size"]:
            continue
        for side in ("start", "end"):
            if group["bulk"] and side == "end":
                continue
            at = (group[side] + 1) & ~1
            boundary = dict(
                group=group["id"], side=side, address=at, padding=at - group[side]
            )
            previous = unique.get(at)
            if previous is None or (boundary["padding"], boundary["group"], side) < (
                previous["padding"],
                previous["group"],
                previous["side"],
            ):
                unique[at] = boundary
    boundaries = [unique[at] for at in sorted(unique)]
    if boundary_filter is not None:
        boundaries = boundary_filter(boundaries)

    def reaches(target, pc):
        return -32768 + margin <= target - pc <= 32767 - margin

    adjacency = (context.adjacency(boundaries, margin) if context is not None
                 else _adjacency(boundaries, margin))
    result = []
    summaries = {}
    for key, group in sorted(
        calls.items(), key=lambda item: (item[1][0]["target"], str(item[0]))
    ):
        labels = {c["label"] for c in group}
        others = any(label not in labels for label in users[key])
        compute = context.network if context is not None else _network_candidates
        best = compute(group, others, boundaries, adjacency, margin, ram_weight, max_depth)
        if best is None:
            continue
        network = hashlib.sha256(str(key).encode()).hexdigest()[:20]
        selected = [group[i] for i in best["assignments"]]
        host = min(selected, key=lambda c: c["label"])
        names = {
            i: "__bw_pc_island_"
            + hashlib.sha256((str(key) + str(boundaries[i])).encode()).hexdigest()[:20]
            for i in best["parents"]
        }
        summary = dict(
            network=network,
            target=host["site"]["target"],
            estimated_ram_saved=best["ram"],
            estimated_rom_saved=best["rom"],
            score=best["score"],
            partial=not best["complete"],
            depth=max(best["depths"].values()),
            calls=len(selected),
            islands=len(names),
        )
        summaries[network] = summary
        for i, parent in sorted(best["parents"].items()):
            node_labels = sorted(
                group[j]["label"]
                for j, node in best["assignments"].items()
                if node == i
            )
            result.append(
                dict(
                    name=names[i],
                    section=".bw_pc_island_" + names[i].removeprefix("__bw_pc_island_"),
                    boundary=boundaries[i],
                    target=host["target"],
                    target_name=host["site"]["target"],
                    destination=(
                        names[parent] if parent is not None else host["site"]["target"]
                    ),
                    host=host["record"]["object"],
                    labels=node_labels,
                    network=network,
                    network_score=best["score"],
                    depth=best["depths"][i],
                    frees_slot=False,
                    call_savings={c['label']: c['site'].get('call_saved',2) for c in selected},
                    call_pc_offsets={
                        c["label"]: c["pc"] - image.values[c["label"]] for c in selected
                    },
                )
            )
    result, removed = _prune_ranges(image, state, result, margin)
    retained = {p["network"] for p in result}
    summaries = [summaries[key] for key in sorted(retained)]
    covered = {label for p in result for label in p["labels"]}
    return result, dict(
        far_call_sites=sum(map(len, calls.values())),
        eligible_targets=len(calls),
        boundary_count=len(boundaries),
        planned_islands=len(result),
        planned_calls=len(covered),
        estimated_slots_removed=sum(s["estimated_ram_saved"] // 4 for s in summaries),
        margin=margin,
        ram_weight=ram_weight,
        max_depth=max_depth,
        networks=summaries,
        layout_pruned_networks=removed,
        estimated_ram_saved=sum(s["estimated_ram_saved"] for s in summaries),
        estimated_rom_saved=sum(s["estimated_rom_saved"] for s in summaries),
    )


def script_with_islands(source, output, plans):
    text = source.read_text()
    inserts = {}
    for p in plans:
        boundary = p["boundary"]
        marker = (
            "        HIDDEN(__bw_group_"
            + boundary["group"]
            + "_"
            + boundary["side"]
            + " = .);"
        )
        inserts.setdefault((marker, boundary["side"]), []).append(p)
    for (marker, side), group in sorted(inserts.items()):
        if text.count(marker) != 1:
            raise ValueError("missing/duplicate island placement boundary")
        body = (
            "        . = ALIGN(2);\n"
            + "\n".join(
                "        KEEP(*(" + p["section"] + "))"
                for p in sorted(group, key=lambda p: p["name"])
            )
            + "\n"
        )
        text = text.replace(
            marker, (body + marker) if side == "start" else (marker + "\n" + body)
        )
    output.write_text(text)


def configure(records, plans):
    for record, _, _ in records:
        record.pop("pc_island_calls", None)
        record.pop("pc_island_stubs", None)
        mapping = {label: p["name"] for p in plans for label in p["labels"]}
        owned = {
            s["label"]: mapping[s["label"]]
            for s in record["sites"]
            if s["label"] in mapping
        }
        if owned:
            record["pc_island_calls"] = owned
        stubs = [p for p in plans if p["host"] == record["object"]]
        if stubs:
            record["pc_island_stubs"] = stubs


def append_stubs(record, text):
    for p in record.get("pc_island_stubs", []):
        name = p["name"]
        text += (
            "\n.pushsection "
            + p["section"]
            + ',"ax",@progbits\n.balign 2\n.globl '
            + name
            + "\n.hidden "
            + name
            + "\n.type "
            + name
            + ",@function\n"
            + name
            + ":\n\tbra.w "
            + p.get("destination", p["target_name"])
            + "\n.size "
            + name
            + ",.-"
            + name
            + "\n.popsection\n"
        )
    return text


def validate(image, plans):
    """Check every caller->island and island->target relocation after linking."""
    image = Image(image)
    relocs = {r.offset: r for r in image.relocations}
    broken = set()
    by_name = {p["name"]: p for p in plans}
    for p in plans:
        address = image.values.get(p["name"])
        rel = relocs.get(address + 2) if address is not None else None
        if (
            rel is None
            or rel.kind != R_68K_PC16
            or image.sections.get(rel.symbol.section) != ".rom"
            or not -32768 <= rel.target - rel.offset <= 32767
        ):
            broken.add(p["name"])
        destination = p.get("destination", p["target_name"])
        if destination in by_name and (
            rel is None or rel.target != image.values.get(destination)
        ):
            broken.add(p["name"])
        current = p
        seen = set()
        while current["name"] not in seen:
            seen.add(current["name"])
            following = current.get("destination", current["target_name"])
            if following not in by_name:
                break
            current = by_name[following]
        else:
            broken.add(p["name"])
        if len(seen) > 4:
            broken.add(p["name"])
        for label in p["labels"]:
            value = image.values.get(label)
            place = image.values.get(
                label + "__ea", value + 2 if value is not None else -1
            )
            source = relocs.get(place)
            if (
                source is None
                or source.kind != R_68K_PC16
                or source.target != address
                or not -32768 <= source.target - place <= 32767
            ):
                broken.add(p["name"])
    return sorted(broken)
