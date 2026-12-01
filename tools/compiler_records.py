"""Record candidate PIC rewrites without changing compiler instructions."""

import hashlib
import re
import asm_liveness
import operand_folding
import push_math
import call_flow

ARITHMETIC = re.compile(
    r"\t(add|adda|cmp|cmpa)\.l ([\w.$]+)@GOT\(%a5\),(%[ad][0-7])(?=\n)"
)
ADDRESS_PATTERN = re.compile(r"\tmove\.l ([\w.$]+)@GOT\(%a5\),([^\n]+)(?=\n)")
PATTERN = re.compile(r"\tmove\.l ([\w.$]+)@GOT\(%a5\),(%a[01])\n\tjsr \(\2\)")
TAIL_PATTERN = re.compile(
    r"\tmove\.l ([\w.$]+)@GOT\(%a5\),(%a[01])\n(?:\tmove\.l \(%sp\)\+,%a5\n)?\tjmp \(\2\)"
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def make_record(assembly, output, hints=None):
    record = {"assembly": assembly, "sites": [], "object": str(output.resolve())}
    prefix = digest(str(output.resolve()).encode())[:16]

    def replace(match, kind):
        index = len(record["sites"])
        token = "__BW_TOKEN_" + str(index) + "__"
        record["sites"].append(
            dict(
                token=token,
                label="__bw_call_" + prefix + "_" + str(index),
                kind=kind,
                register=match[2],
                target=match[1],
                original=match[0],
            )
        )
        if hints:
            proof = hints.get(assembly[: match.start()].count("\n"))
            if proof:
                record["sites"][-1]["rtl"] = proof
        return token

    # Discover both kinds against the same source so hint line numbers survive.
    calls = list(PATTERN.finditer(assembly))
    tails = list(TAIL_PATTERN.finditer(assembly))
    calls += tails
    extended = [m for m in call_flow.candidates(assembly, hints)
                if not any(m.start() < old.end() and old.start() < m.end() for old in calls)]
    calls += extended
    call_starts = {m.start() for m in calls}
    matches = [(m, "call") for m in calls]
    matches += [
        (m, "address")
        for m in ADDRESS_PATTERN.finditer(assembly)
        if not any(c.start() <= m.start() < c.end() for c in calls)
    ]
    # Proofs must see removed call-target definitions as removed, too. Keep
    # line numbers unchanged so RTL/assembly hints still identify the use.
    proof_assembly = PATTERN.sub(lambda m: "\tbsr " + m[1] + "\n", assembly)
    proof_assembly = TAIL_PATTERN.sub(
        lambda m: "\tbra " + m[1] + "\n" * m[0].count("\n"), proof_assembly
    )
    for m in reversed(extended):
        # Preserve line positions for every subsequent RTL proof.
        rows = proof_assembly.splitlines()
        for line in m.detail['call_removed_lines']: rows[line] = ''
        rows[m.detail['call_line']] = '\t' + ('bra ' if m.detail['tail'] else 'bsr ') + m[1]
        proof_assembly = '\n'.join(rows) + '\n'
    arithmetic = {m.start(2): m for m in ARITHMETIC.finditer(assembly) if m[3] != "%a7"}
    _, inline, scopes, _ = asm_liveness.context(assembly)
    edits = []
    for match, kind in sorted(matches, key=lambda item: item[0].start()):
        replacement = replace(match, kind)
        site = record["sites"][-1]
        end = match.end()
        if kind == "call":
            if hasattr(match, 'detail'):
                site.update(match.detail)
            if any(match.start() == m.start() for m in tails):
                site["tail"] = True
                site["tail_restore"] = "\tmove.l (%sp)+,%a5\n" in match[0]
        else:
            fold = operand_folding.find_candidate(
                assembly, match, hints, proof_assembly
            )
            if fold:
                end = fold.pop("end")
                site["fold"] = fold
                site["original"] = assembly[match.start() : end]
        edits.append((match.start(), end, replacement))
    for match in arithmetic.values():
        line = assembly.count("\n", 0, match.start())
        if line in inline or line not in scopes:
            continue
        index = len(record["sites"])
        token = "__BW_TOKEN_" + str(index) + "__"
        record["sites"].append(
            dict(
                token=token,
                label="__bw_call_" + prefix + "_" + str(index),
                kind="address",
                register=match[3],
                target=match[2],
                original=match[0],
                arithmetic=match[1],
            )
        )
        folded_push = push_math.candidate(assembly, match, hints or {}, proof_assembly)
        end = match.end()
        if folded_push:
            end = folded_push.pop("end")
            record["sites"][-1]["push_math"] = True
            record["sites"][-1]["original"] = assembly[match.start() : end]
        edits.append((match.start(), end, token))
    for start, end, replacement in sorted(edits, reverse=True):
        record["assembly"] = (
            record["assembly"][:start] + replacement + record["assembly"][end:]
        )
    return record
