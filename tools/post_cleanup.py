"""Cleanup adapter-generated address sequences after scratch substitution.

Keep stores and data-register copies. Forward only an adjacent full-width
reload into an address register. Memory folding reuses the bounded operand
proof and the original site's checked relocation/GOT fallback. A single final
TST sweep masks every candidate helper, preventing circular flag proofs.
"""

import os
import re
from types import MappingProxyType
from functools import lru_cache
import asm_liveness as live
import assembly_analysis as analysis
import operand_folding
import flag_cleanup

REPORTS = {}
TST_MARK = "| __bw_generated_tst "


_A5_MARKER = re.compile(r"__bw_a5_[0-9a-f]{24}")
_VISIBILITY = re.compile(r"\.(?:globl|hidden) __bw_(?:call_\w+|a5_[0-9a-f]{24})")
_DESTINATION = re.compile(r"%a[0-6]")
_STACK_SLOT = re.compile(r"(-?\d+)?\(%(sp|fp)\)")
_DATA_REGISTER = re.compile(r"%d[0-7]")
_FRAME_LINK = re.compile(r"\s*link(?:\.w)? %fp,#-?\d+")
_FOLD_REGISTER = re.compile(r"%a[0-46]")


def enabled():
    return (
        os.environ.get("OS3K_CLEANUP", "1") == "1"
        and os.environ.get("OS3K_POST_CLEANUP", "1") == "1"
    )


def nodes(record, text):
    return _nodes(text, frozenset(s["label"] for s in record["sites"]))


@lru_cache(maxsize=2)
def _nodes(text, sites):
    # Adjacent cleanup passes commonly inspect the same text. Keep only a few
    # immutable views, rather than retaining every rendered instruction graph.
    facts = analysis.analyze(text)
    result = []
    boundary = True
    owner = None
    for i, raw in enumerate(facts.lines):
        line = raw.strip()
        if i in facts.inline or i not in facts.scopes:
            boundary = True
            owner = None
            continue
        if not line or line.startswith("|"):
            continue
        if line.endswith(":"):
            name = line[:-1]
            if name in sites:
                owner = name
            elif _A5_MARKER.fullmatch(name):
                pass
            else:
                boundary = True
                owner = None
            continue
        if _VISIBILITY.fullmatch(line):
            continue
        if (
            line.startswith((".reloc ", ".set "))
            and live.effect(line, "%a0") == "preserve"
        ):
            if result and line.startswith(".reloc .-2,"):
                result[-1]["reloc"] = (i, line)
            continue
        parsed = analysis.instruction(line)
        if parsed is None:
            boundary = True
            owner = None
            continue
        operation, operands = parsed
        args = operands
        result.append(
            dict(
                line=i,
                text=line,
                op=operation,
                args=args,
                boundary=boundary,
                owner=owner,
                scope=facts.scopes[i],
            )
        )
        boundary = False
        owner = None
    result = tuple(MappingProxyType(node) for node in result)
    return result


def material(node, sites, disabled):
    site = sites.get(node["owner"])
    if (
        not site
        or site["label"] in disabled
        or site.get("kind") != "address"
        or node["op"] not in {"lea", "pea"}
        or "reloc" not in node
    ):
        return None
    if node["args"][0] not in {"(0:w,%a5)", "(0:w,%pc)"}:
        return None
    return site


def forward(record, text, disabled, details):
    code = nodes(record, text)
    lines = analysis.analyze(text).lines
    edits = {}
    sites = {s["label"]: s for s in record["sites"]}
    for i, node in enumerate(code[:-2]):
        site = material(node, sites, disabled)
        if not site or node["op"] != "lea":
            continue
        store, load = code[i + 1 : i + 3]
        if (
            store["boundary"]
            or load["boundary"]
            or node["scope"] != store["scope"]
            or node["scope"] != load["scope"]
            or store["op"] != "move.l"
            or load["op"] not in {"move.l", "movea.l"}
            or len(store["args"]) != 2
            or len(load["args"]) != 2
        ):
            continue
        source = node["args"][1]
        slot = store["args"][1]
        dest = load["args"][1]
        if (
            store["args"][0] != source
            or load["args"][0] != slot
            or not _DESTINATION.fullmatch(dest)
        ):
            continue
        stack = _STACK_SLOT.fullmatch(slot)
        data = _DATA_REGISTER.fullmatch(slot)
        if not stack and not data:
            continue
        if stack:
            displacement = int(stack[1] or 0)
            if stack[2] == "sp" and displacement < 0:
                continue
            if stack[2] == "fp" and not any(
                _FRAME_LINK.fullmatch(s)
                for s in lines[node["scope"][0] : node["line"]]
            ):
                continue
            size = 4 if displacement else 2
        else:
            size = 2
        saving = size if source == dest else size - 2
        if saving <= 0:
            continue
        edits[load["line"]] = (
            "" if source == dest else "\tmove.l " + source + "," + dest
        )
        details.append(
            dict(
                label=site["label"],
                kind="stack-reload" if stack else "register-copy",
                bytes=saving,
            )
        )
    if edits:
        lines = list(lines)
        for index, replacement in edits.items():
            lines[index] = replacement
    return "\n".join(lines) + "\n"


def fold_memory(record, text, disabled, details):
    if not operand_folding.enabled():
        return text
    sites = {s["label"]: s for s in record["sites"]}
    # Every accepted rewrite consumes one generated LEA. Fresh analysis after
    # each edit gives a finite worklist without carrying stale register facts.
    for _ in range(len(sites)):
        code = nodes(record, text)
        edit = None
        offsets = None
        for i, node in enumerate(code):
            site = material(node, sites, disabled)
            if not site or node["op"] != "lea":
                continue
            reg = node["args"][1]
            if not _FOLD_REGISTER.fullmatch(reg):
                continue
            if offsets is None:
                offsets = analysis.analyze(text).line_offsets
            for use in code[i + 1 : i + 17]:
                if use["boundary"] or use["scope"] != node["scope"]:
                    break
                candidate = operand_folding.candidate(
                    text, operand_folding.Use(offsets[use["line"]] - 1, reg), {}, text
                )
                rom = node["args"][0] == "(0:w,%pc)"
                if candidate and (not rom or candidate["pc"]):
                    edit = (node, use, site, candidate, rom)
                    break
                if (
                    analysis.analyze(text).register_effect(use["text"], reg)
                    != "preserve"
                ):
                    break
            if edit:
                break
        if not edit:
            break
        node, use, site, fold, rom = edit
        replacement = operand_folding.render(dict(site, fold=fold), rom)
        lines = list(analysis.analyze(text).lines)
        lines[node["line"]] = ""
        lines[node["reloc"][0]] = ""
        lines[use["line"]] = replacement
        text = "\n".join(lines) + "\n"
        details.append(
            dict(
                label=site["label"],
                kind="memory-fold",
                bytes=-operand_folding.delta(dict(fold=fold)),
                field=fold["field"],
            )
        )
    return text


def remove_tst(record, text, disabled, details):
    if not flag_cleanup.enabled() or TST_MARK not in text:
        return text
    facts = analysis.analyze(text)
    lines = facts.lines
    allowed = {s["label"] for s in record["sites"] if s["label"] not in disabled}
    candidates = {}
    for i, line in enumerate(lines[:-1]):
        stripped = line.strip()
        if not stripped.startswith(TST_MARK):
            continue
        label = stripped[len(TST_MARK):]
        if (
            label in allowed
            and lines[i + 1].strip() == "tst.l (%sp)"
            and i + 1 in facts.scopes
            and i not in facts.inline
        ):
            candidates[i + 1] = label
    if not candidates:
        return text
    proof = list(lines)
    for i, line in enumerate(lines):
        if i in candidates:
            proof[i] = "\tnop"
        elif (
            line.strip().startswith((".reloc ", ".set "))
            and live.effect(line, "%a0") == "preserve"
        ):
            proof[i] = ""
    results = analysis.flags_dead(
        dict(assembly="\n".join(proof), sites=[]),
        calls=True,
        cfg=True,
        arithmetic=True,
        limit=64,
        jumps=4,
        query_lines=tuple(candidates),
    )
    removed = {i for i, (ok, _) in results.items() if ok}
    for i in sorted(removed):
        details.append(dict(label=candidates[i], kind="TST", bytes=2))
    return (
        "\n".join("" if i in removed else line for i, line in enumerate(lines)) + "\n"
    )


def transform(record, text, disabled):
    details = []
    if enabled():
        material = any(s.get("kind") == "address" and s["label"] not in disabled
                       for s in record["sites"])
        if material:
            text = forward(record, text, disabled, details)
            text = fold_memory(record, text, disabled, details)
        else:
            # Neither pass can edit without an enabled address owner. Preserve
            # forward's newline normalization, and still run the TST proof.
            text = "\n".join(text.splitlines()) + "\n"
        text = remove_tst(record, text, disabled, details)
    REPORTS[record["object"]] = details
    # This is internal provenance, not assembler input: GCC invokes m68k gas
    # with --bitwise-or, where a standalone | is not a comment delimiter.
    if TST_MARK not in text:
        return "\n".join(text.splitlines()) + "\n"
    markers = {TST_MARK + s["label"] for s in record["sites"]}
    return (
        "\n".join(line for line in text.splitlines() if line.strip() not in markers)
        + "\n"
    )


def stats(records, disabled, image):
    rows = [
        s
        for r, _, _ in records
        for s in REPORTS.get(r["object"], [])
        if s["label"] in image.values and s["label"] not in disabled
    ]
    return dict(
        enabled=enabled(),
        instruction_bytes_removed=sum(s["bytes"] for s in rows),
        sites=rows,
    )
