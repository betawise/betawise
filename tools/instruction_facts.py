"""Instruction syntax and conservative register/flag effects for bounded proofs."""

import re
from functools import lru_cache

CALL = re.compile(r"^(?:jsr|bsr)(?:\.[bswl])?\s+")
JUMP = re.compile(r"^(?:jra|bra(?:\.[bswl])?|jmp)\s+([\w.$]+)$")
ADDRESS = re.compile(r"%(?:a[0-7]|sp|fp)$")

REG = re.compile(r"%(?:[ad][0-7]|sp|fp)\b")

LABEL = r"[A-Za-z_.$][\w.$]*"
BARE_REGISTER = re.compile(r"(?<![\w.%])(?:[ad][0-7]|sp|fp)(?![\w.])", re.I)
CONDITION = r"(?:hi|ls|cc|cs|hs|lo|ne|eq|vc|vs|pl|mi|ge|lt|gt|le|t|f)"
PLAIN = re.compile(
    r"(?:moveq|pea|nop|exg|link(?:\.w)?|unlk|"
    r"(?:move|movea|lea|add|adda|addq|sub|suba|subq|cmp|cmpa|cmpi|cmpm|"
    r"tst|clr|neg|not|and|or|eor|andi|ori|eori|muls|mulu|divs|divu|"
    r"ext|swap|asl|asr|lsl|lsr|rol|ror|roxl|roxr|btst|bset|bclr|bchg|"
    r"addx|subx|negx|abcd|sbcd|nbcd)(?:\.[bwl])?|s" + CONDITION + r")$"
)


_REGISTERS = re.compile(r"%([a-z][a-z0-9]*)")
_ORDINARY = {
    *(f"a{i}" for i in range(8)),
    *(f"d{i}" for i in range(8)),
    "sp",
    "fp",
    "pc",
}
_PRESERVE = {
    "lea",
    "pea",
    "movea.w",
    "movea.l",
    "movem.w",
    "movem.l",
    "adda.w",
    "adda.l",
    "suba.w",
    "suba.l",
    "nop",
    "link.w",
    "unlk",
}
_WRITE = {
    "moveq",
    "tst.b",
    "tst.w",
    "tst.l",
    "clr.b",
    "clr.w",
    "clr.l",
    "cmp.b",
    "cmp.w",
    "cmp.l",
    "cmpi.b",
    "cmpi.w",
    "cmpi.l",
    "cmpa.w",
    "cmpa.l",
}


def operands(text):
    result = _operands(text)
    return None if result is None else list(result)


@lru_cache(maxsize=65536)
def _operands(text):
    parts = []
    depth = 0
    start = 0
    for i, char in enumerate(text):
        if char in "([":
            depth += 1
        elif char in ")]":
            depth -= 1
        elif char == "," and not depth:
            parts.append(text[start:i].strip())
            start = i + 1
    if depth:
        return None
    parts.append(text[start:].strip())
    return tuple(parts)


def register_number(name):
    if name == "%sp":
        return 15
    if name == "%fp":
        return 14
    return int(name[2]) + (8 if name[1] == "a" else 0)


def register_list(text, reverse=False):
    if re.fullmatch(r"#(?:0x[0-9a-fA-F]+|\d+)", text):
        digits = text[1:]
        base = (
            16
            if digits.startswith("0x")
            else 8 if len(digits) > 1 and digits.startswith("0") else 10
        )
        try:
            value = int(digits, base)
        except ValueError:
            return None
        if not 0 <= value <= 65535:
            return None
        return {15 - i if reverse else i for i in range(16) if value & (1 << i)}
    result = set()
    for item in text.split("/"):
        if re.fullmatch(r"%(?:[ad][0-7]|sp|fp)", item):
            result.add(register_number(item))
            continue
        match = re.fullmatch(r"(%[ad][0-7])-(%[ad][0-7])", item)
        if not match or match[1][1] != match[2][1]:
            return None
        lo, hi = register_number(match[1]), register_number(match[2])
        if lo > hi:
            return None
        result.update(range(lo, hi + 1))
    return result


@lru_cache(maxsize=65536)
def register_effect(text, register):
    """Return kill/preserve/read/unknown for the old complete address value."""
    text = text.strip().split("|", 1)[0].strip()
    if not text or re.fullmatch(LABEL + ":", text):
        return "preserve"
    if ";" in text or "/*" in text or "*/" in text or text.startswith("#"):
        return "unknown"
    if re.match(r"\.(?:globl|global|hidden|local)\s", text):
        return "preserve"
    if re.fullmatch(r"\.reloc\s+\.-2,R_68K_(?:PC16|16),.+", text):
        return "preserve"
    if re.fullmatch(
        r"\.set (__bw_call_[0-9a-f]{16}_\d+)__ea,(?:\1\+2|\.(?:[+]2|-[12]))", text
    ):
        return "preserve"
    if re.fullmatch(
        r"\.reloc __bw_call_[0-9a-f]{16}_\d+__ea,R_68K_(?:PC16|16),.+", text
    ):
        return "preserve"
    words = text.split(None, 1)
    op = words[0]
    args = operands(words[1]) if len(words) == 2 else []
    if args is None:
        return "unknown"
    if re.search(r"%[A-Z]", text) or BARE_REGISTER.search(" ".join(args)):
        return "unknown"
    ordinary = {
        *(f"a{i}" for i in range(8)),
        *(f"d{i}" for i in range(8)),
        "sp",
        "fp",
        "pc",
    }
    if set(re.findall(r"%([a-z][a-z0-9]*)", " ".join(args))) - ordinary:
        return "unknown"
    if op in {"movem.l", "movem.w"}:
        if len(args) != 2:
            return "unknown"
        store = register_list(args[0], reverse=args[1].startswith("-("))
        load = register_list(args[1])
        if (store is None) == (load is None):
            return "unknown"
        memory = args[1] if store is not None else args[0]
        if register in REG.findall(memory):
            return "read"
        number = register_number(register)
        if store is not None:
            return "read" if number in store else "preserve"
        return "kill" if number in load else "preserve"
    if not PLAIN.fullmatch(op):
        return "unknown"
    # These address-register writes replace all 32 bits, including MOVEA.W's
    # sign extension. Source/destination EAs may still read the old register.
    if (
        op in {"move.l", "move.w", "movea.l", "movea.w", "lea"}
        and len(args) == 2
        and args[1] == register
    ):
        if register.startswith("%d") and op.endswith(".w"):
            return "read"  # The upper half retains the old data-register value.
        return "read" if register in REG.findall(args[0]) else "kill"
    return "read" if register in REG.findall(" ".join(args)) else "preserve"


@lru_cache(maxsize=65536)
def flag_effect(line):
    """Return write/preserve/barrier for the four flags, or skip for metadata."""
    line = line.strip()
    if not line:
        return "preserve"
    if line in {"#APP", "#NO_APP"}:
        return "barrier"
    if line.startswith(("#", "|")):
        return "preserve"
    # Inline comments are harmless; multi-line comments and multiple asm
    # statements are deliberately outside this small instruction recognizer.
    line = re.sub(r"/\*[^\n]*?\*/", "", line).strip()
    if "/*" in line or "*/" in line or ";" in line:
        return "barrier"
    line = line.split("|", 1)[0].strip()
    if not line or re.fullmatch(r"[\w.$]+:", line):
        return "preserve"
    if re.match(r"\.(?:globl|global|hidden)\s", line):
        return "preserve"
    words = line.lower().split(None, 1)
    op, operands = words[0], words[1] if len(words) == 2 else ""
    if set(_REGISTERS.findall(operands)) - _ORDINARY:
        return "barrier"
    if op in {"move.b", "move.w", "move.l"}:
        if "," not in operands:
            return "barrier"
        destination = operands.rsplit(",", 1)[1].strip()
        if destination.startswith("#"):
            return "barrier"
        return "preserve" if ADDRESS.fullmatch(destination) else "write"
    if op in _WRITE:
        return "write"
    if op in _PRESERVE:
        return "preserve"
    return "barrier"
