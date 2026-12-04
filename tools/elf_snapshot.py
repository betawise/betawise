"""Bounded invocation-local reuse of immutable ELF metadata by exact bytes."""
from collections import OrderedDict
from contextlib import contextmanager
from contextvars import ContextVar

_ACTIVE = ContextVar('os3k_elf_snapshots', default=None)
LIMIT = 64 * 1024 * 1024


class Cache:
    def __init__(self):
        self.entries = OrderedDict()
        self.bytes = 0
        self.stats = dict(hits=0, misses=0, peak_input_bytes=0, evictions=0)

    def get(self, data, parse):
        if data in self.entries:
            self.stats['hits'] += 1
            self.entries.move_to_end(data)
            return self.entries[data]
        self.stats['misses'] += 1
        result = parse()
        if len(data) <= LIMIT:
            while self.entries and (self.bytes + len(data) > LIMIT or len(self.entries) >= 32):
                old, _ = self.entries.popitem(last=False)
                self.bytes -= len(old)
                self.stats['evictions'] += 1
            self.entries[data] = result
            self.bytes += len(data)
            self.stats['peak_input_bytes'] = max(self.stats['peak_input_bytes'], self.bytes)
        return result


def current():
    return _ACTIVE.get()


@contextmanager
def scope():
    existing = current()
    if existing is not None:
        yield existing
        return
    cache = Cache()
    token = _ACTIVE.set(cache)
    try:
        yield cache
    finally:
        _ACTIVE.reset(token)
        cache.entries.clear()
        cache.bytes = 0
