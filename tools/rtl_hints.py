"""Fail-closed GCC final-RTL register liveness for optional m68k rewrites.

Only caller-clobbered D0/D1/A0/A1 may be borrowed. Final RTL IDs from -dP must
map one-to-one or to a verified physical instruction group. Unknown control
flow, asm and abnormal returns disable a function. Condition-code information is not consumed:
physical flag proofs remain the responsibility of assembly_analysis.
MOVE-based helpers always preserve X.
"""

import re
from collections import Counter

CALLER = {0, 1, 8, 9}
CC = 1 << 32
REG_NAMES = {0: "%d0", 1: "%d1", 8: "%a0", 9: "%a1"}


class Unsupported(Exception):
    pass


def strip_debug(text):
    lines = []
    mapping = {}
    function = None
    uid = None
    uid_function = None
    inline = False
    for line in text.splitlines():
        if line.lstrip().startswith("|"):
            m = re.match(
                r"\|\((?:insn|jump_insn|call_insn)(?:/\w+)*\s+(\d+)\b", line.lstrip()
            )
            if m:
                uid = int(m[1])
                uid_function = function
            continue
        # A data string can contain text resembling a -dp comment. Only machine
        # instruction lines may carry annotations; preserve directives verbatim.
        instruction_line = bool(re.match(r"^\s+[A-Za-z][\w.]*\s*", line))
        annotation = re.search(r"\|\s+(\d+)\s+\[", line) if instruction_line else None
        if annotation:
            uid = int(annotation[1])
            uid_function = function
        clean = line.split("|", 1)[0].rstrip() if annotation else line.rstrip()
        m = re.match(r"\s*\.type\s+([\w.$]+),\s*@function", clean)
        if m:
            function = m[1]
            uid = None
            uid_function = None
        if clean.strip() == "#APP":
            inline = True
        instruction = bool(
            re.match(r"^\s+[A-Za-z][\w.]*\s*", clean)
        ) and not clean.lstrip().startswith(("#", "|"))
        if instruction and not inline:
            ident = int(annotation[1]) if annotation else uid
            if (
                ident is not None
                and function
                and (uid_function == function or annotation)
            ):
                mapping[len(lines)] = (function, ident)
        lines.append(clean)
        if clean.strip() in {"#NO_APP", "#NOAPP"}:
            inline = False
            uid = None
        if function and re.match(
            r"\s*\.size\s+" + re.escape(function) + r"\s*,", clean
        ):
            function = None
            uid = None
    # Normal GCC output starts with this assembler directive; -dP omits it.
    if not lines or lines[0] != "#NO_APP":
        lines.insert(0, "#NO_APP")
        mapping = {i + 1: v for i, v in mapping.items()}
    return "\n".join(lines) + "\n", mapping


def roots(text):
    text = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith(";"))
    start = None
    depth = 0
    quoted = False
    escape = False
    for i, c in enumerate(text):
        if quoted:
            if escape:
                escape = False
            elif c == "\\":
                escape = True
            elif c == '"':
                quoted = False
            continue
        if c == '"':
            quoted = True
            continue
        if c == "(":
            if depth == 0:
                start = i
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0 and start is not None:
                yield text[start : i + 1]
                start = None
            if depth < 0:
                raise Unsupported("unbalanced-RTL")
    if depth or quoted:
        raise Unsupported("incomplete-RTL")


_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|[()\[\]]|[^\s()\[\]]+')


def tree(text):
    """Read one RTL expression, keeping vectors distinct and failing closed.

    Regex is only the lexer; nesting and delimiter validation are structural.
    Atoms retain their spelling (including modes/flags and quoted strings), so
    this does not change the semantic rules or optimization eligibility.
    """
    stack = []
    closers = []
    result = None
    tokens = _TOKEN.findall(text)
    if len(tokens) > 1000000:
        raise Unsupported("tree-token-budget")
    for token in tokens:
        if token in {"(", "["}:
            if len(stack) >= 256:
                raise Unsupported("tree-depth-budget")
            node = [] if token == "(" else ["vector"]
            if stack:
                stack[-1].append(node)
            elif result is not None or token != "(":
                raise Unsupported("bad-tree")
            else:
                result = node
            stack.append(node)
            closers.append(")" if token == "(" else "]")
        elif token in {")", "]"}:
            if not stack or token != closers.pop():
                raise Unsupported("bad-tree")
            stack.pop()
        elif stack:
            if '"' in token and not (
                token.startswith('"') and token.endswith('"') and len(token) >= 2
            ):
                raise Unsupported("bad-string")
            stack[-1].append(token)
        else:
            raise Unsupported("bad-tree")
    if stack or not isinstance(result, list) or not result:
        raise Unsupported("bad-tree")
    return result


def head(n):
    return (
        n[0].split(":")[0].split("/")[0]
        if isinstance(n, list) and n and isinstance(n[0], str)
        else ""
    )


def reg_bits(n):
    if head(n) != "reg":
        return 0
    try:
        number = int(n[1])
        mode = n[0].split(":")[1]
    except (ValueError, IndexError):
        raise Unsupported("register-format")
    if number == 24 and "%argptr" in n:
        return 1 << 15
    if number >= 24:
        raise Unsupported("unresolved-pseudo")
    if number >= 16:
        return 0
    size = {
        "QI": 1,
        "HI": 2,
        "SI": 4,
        "DI": 8,
        "TI": 16,
        "SF": 4,
        "DF": 8,
        "XF": 12,
        "TF": 16,
    }.get(mode)
    if size is None:
        raise Unsupported("register-mode:" + mode)
    return sum(1 << r for r in range(number, min(16, number + (size + 3) // 4)))


def refs(n):
    if not isinstance(n, list):
        return 0
    if head(n) == "reg":
        return reg_bits(n)
    if head(n) == "cc0":
        return CC
    if head(n) in {"asm_input", "asm_operands"}:
        raise Unsupported("inline-assembly")
    return sum_bits(refs(c) for c in n if isinstance(c, list))


def sum_bits(items):
    bits = 0
    for value in items:
        bits |= value
    return bits


def effects(n):
    kind = head(n)
    if kind == "set":
        if len(n) != 3:
            raise Unsupported("set-format")
        dst, src = n[1:3]
        uses = refs(src)
        defs = 0
        if head(dst) == "reg":
            defs = reg_bits(dst)
            if dst[0].split(":")[1] in {"QI", "HI"}:
                uses |= defs
        elif head(dst) == "cc0":
            defs = CC
        elif head(dst) in {"subreg", "strict_low_part", "zero_extract", "sign_extract"}:
            uses |= refs(dst)
            defs |= refs(dst) & 0xFFFF
        else:
            uses |= refs(dst)
        return uses, defs
    if kind == "clobber":
        # A memory clobber does not overwrite its address registers.
        return (0, refs(n[1])) if head(n[1]) == "reg" else (refs(n[1]), 0)
    if kind in {"parallel", "vector"}:
        children = n[1:]
        pairs = [effects(x) for x in children if isinstance(x, list)]
        return sum_bits(p[0] for p in pairs), sum_bits(p[1] for p in pairs)
    return refs(n), 0


def find(n, tag):
    if not isinstance(n, list):
        return []
    return ([n] if head(n) == tag else []) + [
        v for x in n if isinstance(x, list) for v in find(x, tag)
    ]


def parse_function(text):
    if re.search(
        r'REG_SETJMP|NONLOCAL|nonlocal_goto|eh_return|asm_operands|asm_input|"(?:[^"\n]*setjmp|nlr_push)"',
        text,
    ):
        raise Unsupported("abnormal-or-asm-function")
    regions = re.findall(r"REG_EH_REGION\s+\(const_int (-?\d+)", text)
    if any(int(r) not in {0, -2147483648} for r in regions):
        raise Unsupported("exception-region")
    exit_line = re.search(r";;\s+exit block uses\s+([^\n]*)", text)
    if not exit_line:
        raise Unsupported("missing-exit-summary")
    exits = sum_bits(
        1 << int(x) for x in re.findall(r"(\d+)\s+\[", exit_line[1]) if int(x) < 16
    )
    exits |= sum_bits(1 << x for x in [2, 3, 4, 5, 6, 7, 10, 11, 12, 13, 14, 15])
    nodes = []
    for raw in roots(text):
        n = tree(raw)
        kind = head(n)
        if kind not in {"insn", "jump_insn", "call_insn", "code_label", "barrier", "jump_table_data"}:
            continue
        uid = int(n[1])
        pattern = next((v for v in n[4:] if isinstance(v, list)), None)
        if kind in {"code_label", "barrier", "jump_table_data"}:
            uses = defs = 0
        elif "{blockage}" in raw:
            uses = defs = 0
        elif pattern is None:
            raise Unsupported("missing-pattern")
        else:
            uses, defs = effects(pattern)
        usage_uses = usage_defs = 0
        if kind == "call_insn":
            for extra in n[n.index(pattern) + 1 :]:
                if (
                    isinstance(extra, list)
                    and head(extra) == "expr_list"
                    and not extra[0].startswith("expr_list:REG_")
                ):
                    for value in find(extra, "use"):
                        usage_uses |= refs(value)
                    for value in find(extra, "clobber"):
                        usage_defs |= refs(value)
            uses |= usage_uses
            defs |= usage_defs
        dead = 0
        for note in find(n, "expr_list"):
            if note and note[0] == "expr_list:REG_DEAD":
                dead |= refs(note[1])
        nodes.append(
            dict(
                uid=uid,
                kind=kind,
                pattern=pattern,
                uses=uses,
                defs=defs,
                all_refs=refs(pattern) if pattern else 0,
                dead=dead,
                call_usage=usage_uses,
                tail=kind == "call_insn" and "/j" in n[0],
                raw=raw,
                label_name=('.L'+str(int(n[4]))) if kind=='code_label' else None,
            )
        )
    if not nodes or len(nodes) > 20000:
        raise Unsupported("node-budget")
    byuid = {n["uid"]: i for i, n in enumerate(nodes)}
    if len(byuid)!=len(nodes):raise Unsupported('duplicate-UID')
    import rtl_tables
    tables=rtl_tables.collect(nodes)

    def target(x, i):
        if head(x) == "label_ref":
            if int(x[1]) not in byuid or nodes[byuid[int(x[1])]]['kind']!='code_label':
                raise Unsupported("missing-label")
            if int(x[1]) in tables:raise Unsupported('branch-to-jump-table')
            return [byuid[int(x[1])]]
        if head(x) == "pc":
            return [i + 1] if i + 1 < len(nodes) else []
        if head(x) == "if_then_else":
            return target(x[2], i) + target(x[3], i)
        return rtl_tables.successors(nodes[i], tables, byuid)

    for i, n in enumerate(nodes):
        if (
            n["kind"] in {"barrier", "jump_table_data"}
            or n["tail"]
            or find(n["pattern"], "return")
            or find(n["pattern"], "simple_return")
        ):
            succ = []
        elif n["kind"] == "jump_insn":
            sets = [x for x in find(n["pattern"], "set") if head(x[1]) == "pc"]
            if len(sets) != 1:
                raise Unsupported("unknown-jump")
            succ = target(sets[0][2], i)
        else:
            succ = [i + 1] if i + 1 < len(nodes) else []
        n["succ"] = list(dict.fromkeys(succ))
        n["before"] = n["after"] = 0
    if any(nodes[i]['uid'] in tables for n in nodes for i in n['succ']):
        raise Unsupported('fallthrough-to-jump-table')
    for iteration in range(128):
        changed = False
        for n in reversed(nodes):
            after = (
                sum_bits(nodes[i]["before"] for i in n["succ"]) if n["succ"] else exits
            )
            before = n["uses"] | (after & ~n["defs"])
            if after != n["after"] or before != n["before"]:
                changed = True
                n["after"] = after
                n["before"] = before
        if not changed:
            break
    else:
        raise Unsupported("liveness-budget")
    return {n["uid"]: n for n in nodes}


def analyze(dump, assembly, mapping):
    pieces = re.split(r"^;; Function\s+([^\s(]+)[^\n]*\n", dump, flags=re.M)
    functions = {}
    errors = {}
    for name, text in zip(pieces[1::2], pieces[2::2]):
        try:
            functions[name] = parse_function(text)
        except (Unsupported, ValueError, IndexError, RecursionError) as error:
            errors[name] = str(error)
    counts = Counter(mapping.values())
    positions_by_uid = {}
    for line, ident in mapping.items():positions_by_uid.setdefault(ident,[]).append(line)
    lines = assembly.splitlines()
    result = {}
    import rtl_tables
    for name, nodes in functions.items():
        for uid, node in nodes.items():
            if 'table' in node:
                positions=positions_by_uid.get((name,uid),[])
                if not rtl_tables.verify(node,lines,positions):errors[name]='assembly-table-mismatch'
    import rtl_groups
    grouped = {}
    for name, nodes in functions.items():
        labels = {uid:n['label_name']for uid,n in nodes.items()if n['kind']=='code_label'}
        for uid, node in nodes.items():
            positions=positions_by_uid.get((name,uid),[])
            if len(positions)>1:
                facts=rtl_groups.analyze(node,lines,sorted(positions),labels)
                if facts:grouped.update(facts)
    for line, (name, uid) in mapping.items():
        if name not in functions or uid not in functions[name]:
            continue
        n = functions[name][uid]
        actual = 0
        for register in re.findall(r"%(?:[ad][0-7]|sp|fp)\b", lines[line]):
            number = (
                15
                if register == "%sp"
                else (
                    14
                    if register == "%fp"
                    else int(register[2:]) + (8 if register[1] == "a" else 0)
                )
            )
            actual |= 1 << number
        # Stack operations and return implicitly use SP. All other explicit GP uses
        # must be accounted for by the mapped RTL pattern.
        if actual & ~(n["all_refs"] | n["call_usage"] | (1 << 15)):
            errors[name] = "unaccounted-assembly-register"
            continue
        if re.match(r"\s*(?:rte|rtr|rtd|rtm)\b", lines[line]):
            errors[name] = "non-C-return"
            continue
        if counts[name, uid] != 1 and line not in grouped:
            continue
        free = [
            r
            for r in sorted(CALLER)
            if not (
                (n["before"] | n["after"] | n["all_refs"] | n["call_usage"]) & (1 << r)
            )
        ]
        result[line] = {
            "uid": uid,
            "function": name,
            "free": free,
            "before": n["before"] & 0xFFFF,
            "after": n["after"] & 0xFFFF,
            "uses": n["uses"] & 0xFFFF,
            "defs": n["defs"] & 0xFFFF,
            "dead": n["dead"] & 0xFFFF,
            "call_usage": n["call_usage"] & 0xFFFF,
            "call": n["kind"] == "call_insn",
            "cc_live_out": bool(n["after"] & CC),
        }
        if line in grouped:
            result[line].update(grouped[line])
            # No RTL condition-code lifetime is exported inside a group.
            # Existing physical assembly flag proofs remain mandatory.
            result[line]['cc_live_out'] = True
            if line != max(positions_by_uid[name,uid]):
                result[line]['dead'] = 0
    # A mismatch anywhere invalidates every proof in that function.
    result = {i: r for i, r in result.items() if r["function"] not in errors}
    return result, {
        "functions": len(functions),
        "rejected": errors,
        "mapped_instructions": len(result),
        "assembly_instructions": len(mapping),
        "multi_instruction_groups": len({(r['function'],r['uid'])for r in result.values()if r.get('group_size',0)>1}),
    }
