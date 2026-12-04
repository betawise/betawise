"""Invocation-scoped rendering cache, including cleanup-report side effects."""

from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
import json
import os

_ACTIVE = ContextVar("os3k_render_cache", default=None)
_MISSING = object()


class RenderCache:
    def __init__(self, enabled=True):
        self.enabled = enabled
        self.entries = {}
        self.stats = dict(requests=0, hits=0, computations=0, uncacheable=0, entries=0)

    def render(self, record, disabled, rom_labels, compute, reports):
        self.stats["requests"] += 1
        key = None
        if self.enabled:
            labels = [site["label"] for site in record["sites"]]
            settings = tuple(sorted(
                (name, value) for name, value in os.environ.items()
                if name.startswith("OS3K_") or name in {"ROM_REFERENCES", "CROSS_COMPILE"}
            ))
            try:
                key = (
                    compute,
                    json.dumps(record, sort_keys=True, separators=(",", ":")),
                    tuple(label for label in labels if label in disabled),
                    tuple(label for label in labels if label in rom_labels),
                    settings,
                )
                hash(key)
            except (TypeError, ValueError):
                # Preserve the existing API for non-JSON custom records.
                self.stats["uncacheable"] += 1
            if key in self.entries:
                text, saved = self.entries[key]
                identity = record["object"]
                for table, (present, rows) in zip(reports, saved):
                    if present:
                        table[identity] = deepcopy(rows)
                    else:
                        table.pop(identity, None)
                self.stats["hits"] += 1
                return text
        self.stats["computations"] += 1
        text = compute(record, disabled, rom_labels)
        if key is not None:
            identity = record["object"]
            saved = []
            for table in reports:
                value = table.get(identity, _MISSING)
                saved.append((value is not _MISSING, deepcopy(value) if value is not _MISSING else None))
            self.entries[key] = text, saved
            self.stats["entries"] = len(self.entries)
        return text


def current():
    return _ACTIVE.get()


@contextmanager
def scope():
    existing = current()
    if existing is not None:
        yield existing
        return
    cache = RenderCache(os.environ.get("OS3K_RENDER_CACHE", "1") != "0")
    token = _ACTIVE.set(cache)
    try:
        yield cache
    finally:
        _ACTIVE.reset(token)
        cache.entries.clear()
        import post_cleanup
        post_cleanup._nodes.cache_clear()
        import a5_cleanup
        a5_cleanup._function_outcome.cache_clear()
        import assembly_analysis
        assembly_analysis.analyze.cache_clear()
        assembly_analysis.context.cache_clear()
        assembly_analysis.line_context.cache_clear()
        assembly_analysis.instruction.cache_clear()
        import instruction_facts
        instruction_facts._operands.cache_clear()
        instruction_facts.register_effect.cache_clear()
        instruction_facts.flag_effect.cache_clear()
