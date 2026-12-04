"""Disposable object and archive bytes shared only within one linker invocation."""
from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

_ACTIVE = ContextVar('os3k_link_cache', default=None)


class Cache:
    def __init__(self):
        self.objects = {}
        self.archives = {}
        self.stats = dict(object_hits=0, object_misses=0, archive_hits=0, archive_misses=0, object_bytes=0, archive_bytes=0, assembly_key_bytes=0, peak_payload_bytes=0)

    def remember_object(self, key, data):
        if key not in self.objects:
            self.stats['object_bytes'] += len(data)
            self.stats['assembly_key_bytes'] += len(key[3].encode())
        self.objects[key] = data
        self._peak()

    def remember_archive(self, key, contents):
        self.archives[key] = contents
        self.stats['archive_bytes'] += sum(len(data) for _, data in contents)
        self._peak()

    def _peak(self):
        self.stats['peak_payload_bytes'] = max(self.stats['peak_payload_bytes'],
            sum(self.stats[k] for k in ('object_bytes', 'archive_bytes', 'assembly_key_bytes')))


def current():
    return _ACTIVE.get()


def enabled():
    return current() is not None and os.environ.get("OS3K_LINK_CACHE", "1") != "0"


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
        cache.objects.clear()
        cache.archives.clear()


def object_key(identity, text, input_hash):
    if not enabled():
        return None
    # External includes/macros and implicit source filenames can make identical
    # text depend on its temporary path or on mutable external files.
    if not re.search(r'^\s*\.file\s', text, re.M) or re.search(
            r'\.(?:include|incbin|macro)\b|#APP\b', text):
        return None
    return (identity, str(Path.cwd()), input_hash, text, tuple(sorted(os.environ.items())))


def members(archive, ar, run=subprocess.run):
    """Return ordered member bytes; mutations invalidate by actual content.

    Thin archives and duplicate names retain ar p's existing semantics. Bulk
    extraction is confined to validated, unique, flat regular-archive members.
    """
    path = Path(archive).resolve()
    data = path.read_bytes()
    # GNU ar expands thin member paths relative to the archive argument.
    # Keep the caller's spelling for those uncached external references.
    query = path if data.startswith(b'!<arch>\n') else archive
    cache = current()
    use_cache = enabled()
    ar = os.path.abspath(shutil.which(str(ar)) or ar)
    key = (ar, hashlib.sha256(data).digest(), tuple(sorted(os.environ.items())))
    if use_cache and key in cache.archives:
        cache.stats['archive_hits'] += 1
        return cache.archives[key]
    if cache is not None:
        cache.stats['archive_misses'] += 1
    names = run([ar, 't', str(query)], check=True, capture_output=True).stdout.decode().splitlines()
    for name in names:
        if name in {'.', '..'} or not re.fullmatch(r'[\w.+-]+', name):
            raise ValueError('Unsupported archive member name: ' + name)
    regular = data.startswith(b'!<arch>\n') and len(names) == len(set(names))
    if use_cache and regular:
        with tempfile.TemporaryDirectory(prefix='bw-archive-') as tmp:
            run([ar, 'x', str(path)], cwd=tmp, check=True, capture_output=True)
            result = tuple((name, (Path(tmp) / name).read_bytes()) for name in names)
        cache.remember_archive(key, result)
        return result
    return tuple((name, run([ar, 'p', str(query), name], check=True,
                            capture_output=True).stdout) for name in names)
