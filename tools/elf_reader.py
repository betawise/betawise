"""Read resolved m68k ELF metadata without binutils text output.

Relocations retain their linked symbol-table identity, including local symbols
with identical names. ld remains responsible for applying relocations.
"""

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from types import MappingProxyType
from struct import Struct
from elftools.elf.enums import ENUM_ST_INFO_TYPE, ENUM_ST_SHNDX
from elftools.elf.constants import SH_FLAGS
import elf_snapshot

try:
    from elftools.elf.elffile import ELFFile
    from elftools.elf.sections import SymbolTableSection
    from elftools.elf.relocation import RelocationSection
except ImportError as error:
    raise ImportError(
        "OS3K builds require pyelftools: install python3-pyelftools "
        "or run python3 -m pip install pyelftools in your build environment"
    ) from error


# Numeric ELF ABI types; parsing does not require relocation execution support.
R_68K_32, R_68K_16, R_68K_PC16 = 1, 2, 5
R_68K_GOT32O, R_68K_GOT16O, R_68K_GOT8O = 10, 11, 12
GOT_OFFSETS = {R_68K_GOT32O, R_68K_GOT16O, R_68K_GOT8O}


@dataclass(frozen=True)
class Symbol:
    key: tuple
    name: str
    value: int
    section: object
    kind: str


@dataclass(frozen=True)
class Relocation:
    offset: int
    kind: int
    symbol: Symbol
    addend: int

    @property
    def target(self):
        return self.symbol.value + self.addend


_SYM32 = Struct('>IIIBBH')
_RELA32 = Struct('>IIi')
_TYPES = {value: name for name, value in ENUM_ST_INFO_TYPE.items() if isinstance(value, int)}
_INDICES = {value: name for name, value in ENUM_ST_SHNDX.items() if isinstance(value, int)}


def _symbols(section, index):
    # Keep pyelftools' section/header handling and its nonstandard-layout path.
    # Only the already-validated big-endian ELF32 entry fields are bulk decoded.
    if (section['sh_entsize'] == _SYM32.size and not section['sh_flags'] & SH_FLAGS.SHF_COMPRESSED
            and not section.stringtable['sh_flags'] & SH_FLAGS.SHF_COMPRESSED):
        data, strings = section.data(), section.stringtable.data()
        if len(data) == section['sh_size'] and len(data) % _SYM32.size == 0:
            names = {}
            table = []
            for j, (offset, value, _, info, _, target) in enumerate(_SYM32.iter_unpack(data)):
                if offset not in names:
                    end = strings.find(b'\0', offset)
                    if not 0 <= offset < len(strings) or end < 0:
                        break  # Preserve the library's handling of unusual input.
                    names[offset] = strings[offset:end].decode('utf-8', errors='replace')
                table.append(Symbol((index, j), names[offset], value,
                                    _INDICES.get(target, target), _TYPES.get(info & 15, info & 15)))
            else:
                return table
    return [Symbol((index, j), sym.name, sym['st_value'], sym['st_shndx'],
                   sym['st_info']['type']) for j, sym in enumerate(section.iter_symbols())]


def _relocations(section, table):
    if section['sh_entsize'] == _RELA32.size and not section['sh_flags'] & SH_FLAGS.SHF_COMPRESSED:
        data = section.data()
        if len(data) == section['sh_size'] and len(data) % _RELA32.size == 0:
            return [Relocation(offset, info & 255, table[info >> 8], addend)
                    for offset, info, addend in _RELA32.iter_unpack(data)]
    return [Relocation(rel['r_offset'], rel['r_info_type'], table[rel['r_info_sym']],
                       rel['r_addend']) for rel in section.iter_relocations()]


class Image:
    def __init__(self, path):
        if isinstance(path, Image):
            self.__dict__.update(path.__dict__)
            return
        self.__dict__.update(Image.from_bytes(Path(path).read_bytes(), path).__dict__)

    @classmethod
    def from_bytes(cls, data, path="<bytes>"):
        self = object.__new__(cls)
        cache = elf_snapshot.current()
        if cache is not None:
            saved = cache.get(data, lambda: Image._parsed(data, path))
            self.__dict__.update(saved)
            return self
        self.__dict__.update(Image._parsed(data, path))
        return self

    @staticmethod
    def _parsed(data, path):
        self = object.__new__(Image)
        elf = ELFFile(BytesIO(data))
        if elf.elfclass != 32 or elf.little_endian or elf["e_machine"] != "EM_68K":
            raise ValueError(f"{path}: expected big-endian ELF32 m68k")
        sections = tuple(elf.iter_sections())
        self.sections = {
            i: section.name for i, section in enumerate(sections)
        }
        self.header = MappingProxyType({'e_type': elf['e_type']})
        self.section_headers = tuple(MappingProxyType(dict(section.header)) for section in sections)
        self.symbols = []
        tables = {}
        for i, section in enumerate(sections):
            if isinstance(section, SymbolTableSection):
                table = _symbols(section, i)
                tables[i] = table
                # Prefer the full symbol table over a duplicate dynamic table.
                if section["sh_type"] == "SHT_SYMTAB":
                    self.symbols.extend(table)
        self.values = {
            sym.name: sym.value
            for sym in self.symbols
            if sym.name and sym.section != "SHN_UNDEF"
        }
        self.all_symbols = tuple(symbol for table in tables.values() for symbol in table)
        self.relocation_groups = []
        self.relocations = []
        for section in sections:
            if not isinstance(section, RelocationSection):
                continue
            if not section.is_RELA():
                raise ValueError(
                    f"{path}: unsupported implicit-addend relocation section {section.name}"
                )
            table = tables[section["sh_link"]]
            group = _relocations(section, table)
            self.relocations.extend(group)
            self.relocation_groups.append((section['sh_info'], tuple(group)))
        self.relocation_groups = tuple(self.relocation_groups)
        self.sections = MappingProxyType(self.sections)
        self.symbols = tuple(self.symbols)
        self.values = MappingProxyType(self.values)
        self.relocations = tuple(self.relocations)
        return MappingProxyType(self.__dict__)
