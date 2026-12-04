"""Bounded GOT address/dereference folding for 68000, with per-site fallback.

Only replace a non-updating An indirect/displacement operand. The old An value
must be dead after the use. Original instructions are retained verbatim for GOT
fallback; instruction legality is further checked by the normal assembler.
"""

import os
import re
import asm_liveness


def enabled():
    return os.environ.get("OS3K_FOLD", "1") == "1"


# PC-relative modes are not data-alterable on 68000. TST/CMPI deliberately
# remain RAM-only. Instruction variants absent here keep their LEA + use.
SOURCES = re.compile(
    r"(?:move\.[bwl]|movea\.[wl]|cmp\.[bwl]|cmpa\.[wl]|"
    r"add\.[bwl]|adda\.[wl]|sub\.[bwl]|suba\.[wl]|"
    r"and\.[bwl]|or\.[bwl]|muls\.w|mulu\.w|divs\.w|divu\.w)$"
)
RAM = re.compile(
    r"(?:move\.[bwl]|cmpi\.[bwl]|cmp\.[bwl]|"
    r"addq\.[bwl]|subq\.[bwl]|addi\.[bwl]|subi\.[bwl]|"
    r"andi\.[bwl]|ori\.[bwl]|eori\.[bwl]|"
    r"add\.[bwl]|sub\.[bwl]|and\.[bwl]|or\.[bwl]|eor\.[bwl]|"
    r"tst\.[bwl]|clr\.[bwl]|neg\.[bwl]|not\.[bwl]|"
    r"btst|bset|bclr|bchg|s(?:eq|ne|hi|ls|cc|cs|pl|mi|ge|lt|gt|le|vc|vs))$"
)


class Use:
    def __init__(self, position, register):
        self.position = position
        self.register = register

    def end(self):
        return self.position

    def __getitem__(self, index):
        assert index == 2
        return self.register


def find_candidate(assembly, match, hints, proof_assembly):
    register = match[2].strip()
    if not re.fullmatch(r"%a[0-46]", register):
        return None
    lines, inline, scopes, _ = asm_liveness.context(assembly)
    first = assembly.count("\n", 0, match.end())
    if first in inline or first not in scopes:
        return None
    position = match.end()
    gap = []
    for index in range(first + 1, min(len(lines), first + 17)):
        line = lines[index]
        if index in inline or scopes.get(index) != scopes[first]:
            break
        if "@GOT" in line or not re.match(r"\t[a-z]", line):
            break
        fold = candidate(assembly, Use(position, register), hints, proof_assembly)
        if fold:
            fold["gap"] = gap
            return fold
        if asm_liveness.effect(line, register) != "preserve":
            break
        # The original A5-relative base must still be available at the use.
        if asm_liveness.effect(line, "%a5") != "preserve":
            break
        gap.append(line)
        position += len(line) + 1
    return None


def candidate(assembly, match, hints, proof_assembly):
    register = match[2].strip()
    if not re.fullmatch(r"%a[0-46]", register):
        return None
    line = assembly.count("\n", 0, match.end()) + 1
    start = match.end() + 1
    end = assembly.find("\n", start)
    if end < 0:
        return None
    text = assembly[start:end]
    m = re.fullmatch(r"\t([a-z][a-z0-9]*(?:\.[bwl])?)\s+([^|;]+)", text)
    if not m:
        return None
    op = m[1]
    args = asm_liveness.operands(m[2])
    if args is None or len(args) not in {1, 2}:
        return None
    selected = []
    for index, operand in enumerate(args):
        modes = [
            re.fullmatch(r"\(" + re.escape(register) + r"\)", operand),
            re.fullmatch(r"(-?\d+)\(" + re.escape(register) + r"\)", operand),
            re.fullmatch(r"\((-?\d+)," + re.escape(register) + r"\)", operand),
        ]
        found = next((x for x in modes if x), None)
        if found:
            field = int(found[1]) if found.lastindex else 0
            # GAS shortens an explicit zero An displacement to (An).
            selected.append((index, field, bool(found.lastindex and field)))
    if len(selected) != 1:
        return None
    index, field, extension = selected[0]
    self_overwrite = (
        index == 0
        and len(args) == 2
        and args[1] == register
        and op in {"move.l", "move.w", "movea.l", "movea.w"}
    )
    if any(
        register in asm_liveness.REG.findall(a)
        for i, a in enumerate(args)
        if i != index and not (self_overwrite and i == 1)
    ):
        return None
    source = len(args) == 2 and index == 0 and SOURCES.fullmatch(op)
    # Operand position matters: source-only arithmetic requires a register dest.
    if source and not op.startswith(("move.", "movea.")):
        if not re.fullmatch(r"%[ad][0-7]", args[1]):
            return None
    ram = bool(source or (index == len(args) - 1 and RAM.fullmatch(op)))
    if not ram:
        return None
    # For destination memory, source must be a register or immediate: this
    # makes the EA extension the final word, including immediate ALU encodings.
    if (
        not source
        and len(args) == 2
        and not re.fullmatch(r"%[ad][0-7]|#[^,()]+", args[0])
    ):
        return None
    proof = hints.get(line, {}) if hints else {}
    number = asm_liveness.register_number(register)
    rtl = (
        os.environ.get("OS3K_RTL_HINTS", "1") == "1"
        and proof
        and not (proof["after"] & (1 << number))
    )
    ok, reason = asm_liveness.prove(
        proof_assembly, [], line, register, cfg=True, limit=64, jumps=4
    )
    if not ok and not rtl and not self_overwrite:
        return None
    return {
        "end": end,
        "instruction": text,
        "op": op,
        "args": args,
        "operand": index,
        "field": field,
        "field_extension": extension,
        "pc": bool(source),
        "proof": (
            "destination-overwrite"
            if self_overwrite
            else reason if ok else "rtl-dead-after"
        ),
    }


def render(site, rom):
    fold = site.get("fold")
    if not enabled() or not fold or (rom and not fold["pc"]):
        return None
    base = "%pc" if rom else "%a5"
    args = list(fold["args"])
    args[fold["operand"]] = "(0:w," + base + ")"
    target = site["target"] + ("" if rom else "-0x80000000")
    target += "+" + str(fold["field"])
    relocation = "R_68K_PC16" if rom else "R_68K_16"
    # Source EA is first extension; destination EA is last extension. This
    # remains correct for MOVE memory-to-memory and immediate-to-memory.
    source_extension = fold["operand"] == 0 and len(args) == 2
    marker = site["label"] + "__ea"
    gap = fold.get("gap", [])
    instruction = "\t" + fold["op"] + " " + ",".join(args)
    marker_line = "\n.set " + marker + ","
    body = (
        marker_line + ".+2\n" + instruction
        if source_extension
        else "\n" + instruction + marker_line + ".-2"
    )
    return (
        "\n".join(gap + [body.lstrip("\n")])
        + "\n\t.reloc "
        + marker
        + ","
        + relocation
        + ","
        + target
    )


def delta(site):
    fold = site.get("fold")
    return -4 if fold and fold["field_extension"] else -2
