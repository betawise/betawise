"""Shared immutable assembly facts for bounded register and CCR proofs.

All consumers use the same file snapshot. Rewritten text obtains a new cached
analysis; no liveness proof is carried across an edit by instruction position.
"""

import re
from bisect import bisect_right
from functools import lru_cache, cached_property

import instruction_facts
from instruction_facts import (
    LABEL,
    CONDITION,
    CALL,
    JUMP,
    ADDRESS,
    _REGISTERS,
    _ORDINARY,
)


class Analysis:
    def __init__(self, assembly):
        self.lines, self.inline, self.scopes, self.labels = context(assembly)
        self.register_effects = {}
        self.flag_effects = {}

    @cached_property
    def line_offsets(self):
        offsets = []
        position = 0
        for line in self.lines:
            offsets.append(position)
            position += len(line) + 1
        return tuple(offsets)

    def register_effect(self, text, register):
        key = (text, register)
        if key not in self.register_effects:
            self.register_effects[key] = instruction_facts.register_effect(
                text, register
            )
        return self.register_effects[key]

    def flag_effect(self, text):
        if text not in self.flag_effects:
            self.flag_effects[text] = instruction_facts.flag_effect(text)
        return self.flag_effects[text]


@lru_cache(maxsize=256)
def analyze(assembly):
    return Analysis(assembly)


_LABEL_LINE = re.compile(r"\s*(" + LABEL + r"):\s*")
_TYPE_LINE = re.compile(r"\s*\.type\s+(" + LABEL + r"),\s*@function\s*")
_SIZE_LINE = re.compile(r"\s*\.size\s+(" + LABEL + r")\s*,")
_OPAQUE_LINE = re.compile(r"\s*\.(?:type|cfi\w*)\b")


@lru_cache(maxsize=65536)
def line_context(line):
    """Only text-local syntax is shared across edited assembly variants."""
    label = _LABEL_LINE.fullmatch(line)
    function = _TYPE_LINE.fullmatch(line)
    size = _SIZE_LINE.match(line)
    return (label[1] if label else None, function[1] if function else None,
            size[1] if size else None, bool(_OPAQUE_LINE.match(line)))


_INSTRUCTION = re.compile(r"([a-z][a-z0-9]*(?:\.[bwl])?)(?:\s+(.+))?")


@lru_cache(maxsize=65536)
def instruction(line):
    match = _INSTRUCTION.fullmatch(line)
    if not match:
        return None
    args = instruction_facts._operands(match[2]) if match[2] else ()
    return None if args is None else (match[1], args)


@lru_cache(maxsize=256)
def context(assembly):
    lines = assembly.splitlines()
    inline = set()
    inside = False
    labels, sizes = {}, {}
    facts = []
    opaque = [0]
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped == "#APP":
            inside = True
        if inside:
            inline.add(i)
        if stripped in {"#NO_APP", "#NOAPP"}:
            inside = False
        fact = line_context(line)
        facts.append(fact)
        label, _, size, blocked = fact
        if label is not None:
            labels[label] = i
        if size is not None:
            sizes.setdefault(size, []).append(i)
        opaque.append(opaque[-1] + blocked)
    scopes = {}
    for i, (_, name, _, _) in enumerate(facts):
        if name is None:
            continue
        ends = sizes.get(name, ())
        index = bisect_right(ends, i)
        if index == len(ends):
            continue
        end = ends[index]
        entry = next((j for j in range(i + 1, end)
                      if lines[j].strip() == name + ":"), None)
        if entry is None or opaque[end] != opaque[entry + 1]:
            continue
        for j in range(entry + 1, end):
            scopes[j] = (entry + 1, end)
    return lines, inline, scopes, labels


def register_dead(assembly, sites, start, register, cfg=True, limit=64, jumps=4):
    facts = analyze(assembly)
    lines, inline, scopes, labels = (
        facts.lines,
        facts.inline,
        facts.scopes,
        facts.labels,
    )
    scope = scopes.get(start)
    if scope is None:
        return False, "missing-or-opaque-function"
    if start in inline:
        return False, "inline-assembly"
    tokens = {s["token"]: s for s in sites}

    def walk(pos, steps, hops, visiting):
        if steps >= limit:
            return False, "line-budget"
        if not scope[0] <= pos < scope[1]:
            return False, "function-boundary"
        if pos in visiting:
            return False, "cycle"
        if pos in inline:
            return False, "inline-assembly"
        raw = lines[pos].strip()
        site = tokens.get(raw)
        if site:
            if site.get("kind", "call") == "call":
                return False, "call-token"  # Its target load may be removed.
            raw = site["original"].strip()
        if any(c in raw for c in (";", "/*", "*/")):
            return False, "compound-assembly"
        text = raw.split("|", 1)[0].strip()
        if re.match(r"(?:jsr|jbsr|bsr)(?:\.[bswl])?\b", text):
            return False, "call"
        if re.match(r"(?:rts|rte|rtr|rtd|rtm)\b", text):
            return False, "return"
        jump = re.fullmatch(r"(?:jra|bra(?:\.[bswl])?|jmp)\s+(" + LABEL + r")", text)
        conditional = re.fullmatch(
            r"(?:j|b)" + CONDITION + r"(?:\.[bswl])?\s+(" + LABEL + r")", text
        )
        loop = re.fullmatch(
            r"db(?:ra|" + CONDITION + r")\s+%d[0-7],(" + LABEL + r")", text
        )
        active = visiting | {pos}
        if jump or conditional or loop:
            if not cfg:
                return False, "control-flow"
            if hops >= jumps:
                return False, "jump-budget"
            target = labels.get((jump or conditional or loop)[1])
            if target is None or not scope[0] <= target < scope[1]:
                return False, "unresolved-jump"
            lo, hi = sorted((pos, target))
            if any(
                re.match(r"\s*\.(?:size|type|section|text|data|bss)\b", s)
                for s in lines[lo : hi + 1]
            ):
                return False, "section-boundary"
            result = walk(target, steps + 1, hops + 1, active)
            if not result[0] or jump:
                return result
            return walk(pos + 1, steps + 1, hops + 1, active)
        operation = analyze(assembly).register_effect(text, register)
        if operation == "kill":
            return True, "full-overwrite"
        if operation != "preserve":
            return False, operation + ":" + (text.split()[0] if text else "")
        return walk(pos + 1, steps + 1, hops, active)

    return walk(start + 1, 0, 0, set())


def flags_dead(
    record, calls=False, cfg=False, arithmetic=False, limit=64, jumps=8, query_lines=()
):
    facts = analyze(record["assembly"])
    lines, labels, inline = facts.lines, facts.labels, facts.inline
    tokens = {s["token"]: s for s in record["sites"]}

    def walk(start):
        pos = start
        visited = set()
        hops = 0
        steps = 0
        while 0 <= pos < len(lines):
            if steps >= limit:
                return False, "instruction-budget"
            if pos in visited:
                return False, "cycle"
            visited.add(pos)
            steps += 1
            if pos in inline:
                return False, "inline-asm"
            line = lines[pos].strip()
            site = tokens.get(line)
            if site:
                if site.get("kind") == "opaque":
                    return False, "opaque-rewrite"
                if site.get("kind", "call") == "call":
                    return (True, "C-call") if calls else (False, "call")
                line = "move.l __address," + site["register"]
            if calls and CALL.match(line):
                return True, "C-call"
            if cfg:
                match = JUMP.fullmatch(line)
                if match:
                    target = match[1]
                    if target not in labels:
                        return False, "unresolved-jump"
                    if hops >= jumps:
                        return False, "jump-budget"
                    # Crossing a function or section boundary is not allowed.
                    destination = labels[target]
                    lo, hi = sorted((pos, destination))
                    if any(
                        re.match(r"\.(?:size|section|text|data|bss)\b", s.strip())
                        for s in lines[lo : hi + 1]
                    ):
                        return False, "section-boundary"
                    pos = destination
                    hops += 1
                    continue
            if arithmetic:
                words = line.lower().split(None, 1)
                op = words[0] if words else ""
                operands = words[1] if len(words) > 1 else ""
                if (
                    re.fullmatch(r"(?:add|sub|addq|subq)\.[bwl]", op)
                    and "," in operands
                ):
                    # Address-register aliases ADDA/SUBA preserve NZVC; data
                    # arithmetic overwrites all NZVC without reading old NZVC.
                    dest = operands.rsplit(",", 1)[1].strip()
                    if set(_REGISTERS.findall(operands)) - _ORDINARY:
                        return False, "special-register"
                    if not ADDRESS.fullmatch(dest):
                        return True, "arithmetic-overwrite"
                    pos += 1
                    continue
            effect = facts.flag_effect(line)
            if effect == "write":
                return True, "overwrite"
            if effect == "barrier":
                return False, "barrier:" + line.split(None, 1)[0]
            pos += 1
        return False, "end"

    result = {}
    for i, line in enumerate(lines):
        site = tokens.get(line.strip())
        if (
            site
            and site.get("kind") == "address"
            and site["register"].strip() == "-(%sp)"
        ):
            result[site["label"]] = walk(i + 1)
    for index in query_lines:
        result[index] = walk(index + 1)
    return result
