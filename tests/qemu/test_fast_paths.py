"""Fast paths match library decoding and sequential rendering semantics."""
from io import BytesIO
from pathlib import Path
import os
import struct
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools'))
from elftools.elf.elffile import ELFFile
import elf_reader
import relative_calls
import a5_cleanup

class FastPaths(unittest.TestCase):
    def test_token_replacement_matches_sequential_even_with_cascades(self):
        cases=[('__BW_TOKEN_0__ __BW_TOKEN_1__ __BW_TOKEN_99__',[('__BW_TOKEN_0__','A'),('__BW_TOKEN_1__','B')]),
               ('__BW_TOKEN_0__ __BW_TOKEN_1__',[('__BW_TOKEN_0__','__BW_TOKEN_1__'),('__BW_TOKEN_1__','B')]),
               ('__BW_TOKEN_0__',[('__BW_TOKEN_0__','first'),('__BW_TOKEN_0__','second')]),
               ('onetwo',[('one','two'),('two','done')]),
               ('__BW_TOKEN_0__TOKEN_1__',[('__BW_TOKEN_0__','__BW_'),('__BW_TOKEN_1__','joined')]),
               ('__BW___BW_TOKEN_0__TOKEN_1__',[('__BW_TOKEN_0__',''),('__BW_TOKEN_1__','joined')]),('abc',[])]
        for text,entries in cases:
            expected=text
            for token,value in entries:expected=expected.replace(token,value)
            self.assertEqual(relative_calls._substitute(text,entries),expected)

    def test_a5_outcomes_are_isolated_and_rejections_cached(self):
        a5_cleanup._function_outcome.cache_clear()
        body=' move.l %a5,-(%sp)\n move.l (%sp)+,%a5\n rts'
        text,stats=a5_cleanup.function(body)
        original=stats.copy();stats['restores']=999
        self.assertEqual(a5_cleanup.function(body),(text,original))
        for _ in range(2):
            with self.assertRaises(a5_cleanup.Unsafe):a5_cleanup.function(' movem.l %d0-%d2,-(%sp)')
        self.assertEqual(a5_cleanup._function_outcome.cache_info().hits,2)

    def test_bulk_symbol_fields_and_relocations_match_pyelftools(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'x.s';obj=root/'x.o'
            source.write_text('.text\n.globl named\n.type named,@function\nnamed: rts\n.data\n.long named-4\n')
            subprocess.run([os.environ.get('CROSS_COMPILE','m68k-linux-gnu-')+'as',source,'-o',obj],check=True)
            original=obj.read_bytes();elf=ELFFile(BytesIO(original));symtab=elf.get_section_by_name('.symtab')
            named=next(i for i,s in enumerate(symtab.iter_symbols())if s.name=='named')
            for kind in range(16):
                for target in [0,1,0xff00,0xff1f,0xfff1,0xfff2,0xffff]:
                    data=bytearray(original);offset=symtab['sh_offset']+named*16
                    data[offset+12]=(15<<4)|kind;data[offset+13]=255
                    struct.pack_into('>H',data,offset+14,target)
                    view=ELFFile(BytesIO(data));actual=elf_reader.Image.from_bytes(bytes(data))
                    for index,section in enumerate(view.iter_sections()):
                        if section['sh_type']=='SHT_SYMTAB':
                            expected=[((index,j),s.name,s['st_value'],s['st_shndx'],s['st_info']['type'])for j,s in enumerate(section.iter_symbols())]
                            self.assertEqual([(s.key,s.name,s.value,s.section,s.kind)for s in actual.symbols],expected)
                        elif section['sh_type']=='SHT_RELA':
                            expected=[(r['r_offset'],r['r_info_type'],r['r_addend'])for r in section.iter_relocations()]
                            self.assertEqual([(r.offset,r.kind,r.addend)for r in actual.relocations],expected)

    def test_truncated_tables_are_not_silently_shortened(self):
        class Strings:
            def __getitem__(self,key):return 0
            def data(self):return b'\0'
        class Truncated:
            stringtable=Strings()
            def __init__(self,size):self.size=size
            def __getitem__(self,key):return {'sh_flags':0,'sh_entsize':self.size,'sh_size':self.size*2}[key]
            def data(self):return bytes(self.size)
            def iter_symbols(self):raise ValueError('truncated symbols')
            def iter_relocations(self):raise ValueError('truncated relocations')
        with self.assertRaisesRegex(ValueError,'truncated symbols'):elf_reader._symbols(Truncated(16),0)
        with self.assertRaisesRegex(ValueError,'truncated relocations'):elf_reader._relocations(Truncated(12),[None])

    def test_nonstandard_entries_keep_library_fallback(self):
        class Symbol:
            name='fallback'
            def __getitem__(self,key):return {'st_value':3,'st_shndx':'SHN_ABS','st_info':{'type':'STT_OBJECT'}}[key]
        class Strings:
            def __getitem__(self,key):return 0
        class Section:
            stringtable=Strings()
            def __getitem__(self,key):return {'sh_entsize':20,'sh_flags':0}[key]
            def data(self):raise AssertionError('nonstandard layout used bulk path')
            def iter_symbols(self):return iter([Symbol()])
        symbols=elf_reader._symbols(Section(),4)
        self.assertEqual((symbols[0].key,symbols[0].name),((4,0),'fallback'))

if __name__=='__main__':unittest.main()
