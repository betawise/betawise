"""Read-only oracle for linker-generated fixups and packaged OS3K images."""
from io import BytesIO
from pathlib import Path
import struct
from elftools.elf.elffile import ELFFile
from elftools.elf.relocation import RelocationSection

RAM = 0x80000000


def fixups(path):
    image = ELFFile(BytesIO(Path(path).read_bytes()))
    symbols = {s.name: s['st_value'] for s in image.get_section_by_name('.symtab').iter_symbols()}
    initialized = symbols['__os3k_image_size']
    rom, ram = symbols['__os3k_rom_size'], symbols['__os3k_ram_size']
    headers = {4: rom, 8: ram, 0x84: symbols['Os3kEntry']}
    offsets = set()
    for section in image.iter_sections():
        if not isinstance(section, RelocationSection):
            continue
        target = image.get_section(section['sh_info'])
        if not target['sh_flags'] & 2:
            continue
        table = image.get_section(section['sh_link'])
        for rel in section.iter_relocations():
            kind, index = rel['r_info_type'], rel['r_info_sym']
            if 7 <= kind <= 18:
                raise ValueError('GOT/PLT relocation in OS3K image')
            if kind != 1 or not index:
                continue
            sym = table.get_symbol(index)
            if sym['st_shndx'] == 'SHN_ABS':
                continue
            site, value = rel['r_offset'], sym['st_value'] + rel['r_addend']
            if site in headers and value == headers[site]:
                continue
            offset = site - RAM
            if not 0 <= offset <= initialized - 4 or offset & 1:
                raise ValueError(f'absolute pointer outside initialized data: {site:#x}')
            if not (0 <= value <= rom or RAM <= value <= RAM + ram):
                raise ValueError(f'pointer outside ROM/RAM: {value:#x}')
            if offset in offsets:
                raise ValueError('duplicate fixup')
            offsets.add(offset)
    return sorted(offsets)


def validate(path):
    path = Path(path)
    image = ELFFile(BytesIO(path.read_bytes()))
    values = {s.name: s['st_value'] for s in image.get_section_by_name('.symtab').iter_symbols()}
    table = image.get_section_by_name('.data.reloc')
    actual = table.data() if table else b''
    expected = b''.join(struct.pack('>I', n) for n in fixups(path))
    assert actual == expected, f'{path}: fixup table disagrees with oracle'
    for name in ('.got', '.got.plt', '.got.os3k', '.forbidden.got'):
        section = image.get_section_by_name(name)
        assert not section or not section['sh_size'], (path, name)
    flat = path.with_suffix('.OS3KApp').read_bytes()
    assert flat[:4] == bytes.fromhex('c0ffeead'), path
    assert len(flat) == values['__os3k_rom_size'] == int.from_bytes(flat[4:8], 'big'), path
    assert int.from_bytes(flat[8:12], 'big') == values['__os3k_ram_size'], path
    assert int.from_bytes(flat[0x84:0x88], 'big') == values['Os3kEntry'], path
    return dict(rom=len(flat), ram=values['__os3k_ram_size'], fixups=len(expected)//4)


if __name__ == '__main__':
    import sys
    for argument in sys.argv[1:]:
        print(argument, validate(argument))
