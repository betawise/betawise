"""Conservative NZVC liveness for the adapter's generated stack-push TSTs.

Only instructions known to overwrite all four affected flags prove them dead.
Ordinary C calls also kill incoming NZVC. Bounded local jumps may be followed;
conditional flag uses, status/control accesses and unknown operations stop it. X need not be killed: neither MOVE nor TST
changes it. Original instructions are never removed.
"""

from functools import lru_cache
import os
import re

from instruction_facts import flag_effect as effect


def enabled():
    return (
        os.environ.get("OS3K_CLEANUP", "1") == "1"
        and os.environ.get("OS3K_TST_CLEANUP", "1") == "1"
    )


@lru_cache(maxsize=1024)
def _removable(assembly, specifications):
    import bounded_flags

    record = {
        "assembly": assembly,
        "sites": [
            {"token": token, "label": label, "kind": kind, "register": register}
            for token, label, kind, register in specifications
        ],
    }
    return frozenset(
        label
        for label, (ok, _) in bounded_flags.prove(
            record, calls=True, cfg=True, arithmetic=True, limit=32, jumps=4
        ).items()
        if ok
    )


def removable_sites(record):
    if not enabled() or os.environ.get("OS3K_POST_CLEANUP", "1") != "1":
        return frozenset()
    specifications = tuple(
        (
            s["token"],
            s["label"],
            (
                "opaque"
                if s.get("fold") or s.get("arithmetic")
                else s.get("kind", "call")
            ),
            s["register"],
        )
        for s in record["sites"]
    )
    return _removable(record["assembly"], specifications)


def site_delta(site, removable, rom=False):
    if site.get("kind", "call") == "call":
        return -site.get('call_saved', 2)
    if site.get("push_math"):
        import push_math

        return 0 if push_math.enabled() else 2
    if site.get("arithmetic"):
        return 2
    import operand_folding

    if (
        operand_folding.enabled()
        and site.get("fold")
        and (not rom or site["fold"]["pc"])
    ):
        return operand_folding.delta(site)
    if re.fullmatch(r"%(?:a[0-7]|sp)", site["register"].strip()):
        return 0
    if site["register"].strip() == "-(%sp)" and site["label"] in removable:
        return 0
    return 2
