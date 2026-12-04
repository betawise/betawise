"""Keep discovery's archive selection/order while adding island references."""
from contextlib import contextmanager
from pathlib import Path
import re
import tempfile
import link_cache


def selected(map_file, command):
    """Read GNU ld's extraction preamble, not discarded-section/map entries."""
    text = Path(map_file).read_text()
    if not text.startswith("Archive member included to satisfy reference by file (symbol)"):
        return {}
    for heading in ("\nAllocating common symbols", "\nDiscarded input sections", "\nMemory Configuration"):
        text = text.split(heading, 1)[0]
    archives = {str(arg) for arg in command if str(arg).endswith('.a')}
    result = {}
    for line in text.splitlines():
        if line.startswith(' ') or '(' not in line or not line.endswith(')'):
            continue
        archive, member = line[:-1].rsplit('(', 1)
        if archive not in archives:
            continue
        if not re.fullmatch(r'[\w.+-]+', member):
            raise ValueError('Unsupported extracted archive member: ' + member)
        members = result.setdefault(archive, [])
        if member in members:
            raise ValueError('Duplicate extracted archive member: ' + line)
        members.append(member)
    return result


@contextmanager
def frozen(command, selection, ar, run, directory):
    """Temporarily rebuild private archives with only the discovered members.

    Whole-archive on this selected subset preserves its order without allowing
    new island undefined symbols to reorder extraction. Paths stay identical
    for linker-script selectors and the mandatory provider comparison. Restore
    every archive before another assembly trial or the existing PIC fallback.
    """
    command = list(command)
    saved = {}
    try:
        for archive, members in selection.items():
            if archive not in command:
                continue
            path = Path(archive)
            saved[path] = path.read_bytes()
            with tempfile.TemporaryDirectory(dir=directory) as temporary:
                contents = dict(link_cache.members(archive, ar, run)) if link_cache.enabled() else None
                files = []
                for member in members:
                    data = contents[member] if contents is not None else run([ar, 'p', archive, member], check=True, capture_output=True).stdout
                    target = Path(temporary) / member
                    target.write_bytes(data)
                    files.append(target)
                path.unlink()
                run([ar, 'rcs', archive, *files], check=True, capture_output=True)
            # An archive can occur more than once in the command.
            command = [item for arg in command for item in (
                ['--whole-archive', arg, '--no-whole-archive'] if arg == archive else [arg]
            )]
        yield command
    finally:
        for path, data in saved.items():
            path.write_bytes(data)
