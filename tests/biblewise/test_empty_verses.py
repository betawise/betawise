"""Empty canonical slots survive encoding but emit no native verse marker."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

APP = Path(__file__).resolve().parents[2] / 'applets/BibleWise'
sys.path.insert(0, str(APP))
from format_data import inline_formatting
from convert_source import encode_native


class EmptyVerses(unittest.TestCase):
    def test_leading_internal_trailing_and_entirely_empty_slots(self):
        for raw, verses, headings in [
            (b'\nAlpha\n\n\nBeta\n\n', [(2, 'Alpha'), (5, 'Beta')], [(1, 4, 'Title')]),
            (b'\n\n\n', [], []),
        ]:
            atoms = []
            offset = 0
            for verse, text in verses:
                offset = raw.index(text.encode(), offset)
                atoms.append(dict(text=text, verse=verse, byte=offset,
                                  first=True, style=0, layout=0))
                offset += len(text)
            data = dict(atoms=[atoms], headings=[headings], blocks=[raw], default_layout=0)
            blocks, tokens = inline_formatting(data)
            expected = raw
            if verses and headings:
                expected = b'\nAlpha\n\n\n\x03\x14Title\x04Beta\n\n'
            self.assertEqual(blocks, [expected])
            self.assertEqual(blocks[0].count(b'\n'), raw.count(b'\n'))
            self.assertTrue(blocks[0].endswith(b'\n'))
            self.assertEqual(encode_native(''.join(tokens[0])), expected)

    def test_native_writer_numbers_only_populated_verses(self):
        source = (APP / 'BibleWise.c').read_text()
        marker = source[source.index('static int BufferVerseNumber('):source.index('static unsigned VerseTextOffset(')]
        writer = source[source.index('typedef struct {\n    uint8_t* bytes;'):source.index('static int DecodeChapterToFile(')]
        definitions = '\n'.join(line for line in source.splitlines()
                                if line.startswith(('#define VERSE_', '#define READER_REGION_', '#define READER_TEXT_WIDTH')))
        code = '''#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <assert.h>
#include "Formatting.h"
typedef struct {int unused;} FontHeader_t;
typedef int NeoSmallCapsStyle;
#define NEO_SMALLCAPS_ITALIC 1
#define NEO_SMALLCAPS_BOLD 2
#define NEO_SMALLCAPS_REGULAR 0
static unsigned GlyphWidth(FontHeader_t* f,unsigned c){(void)f;(void)c;return 1;}
static int NeoSmallCapsEncodeByte(unsigned c,int v,uint8_t* g){(void)c;(void)v;(void)g;return 0;}
static unsigned HeadingRegionFlags(void){return 0;}
static FontHeader_t g_verse_font, *g_body_fonts[4];
static struct {bool verse_numbers,italics;} g_settings;
static unsigned g_verse_count=7;
static bool g_rich_typography;
''' + definitions + '\n' + marker + writer + '''
int main(void) {
 for(unsigned visible=0;visible<2;++visible) {
  g_settings.verse_numbers=visible;
  uint8_t bytes[512];
  ChapterOutput out={0}; out.bytes=bytes;out.capacity=sizeof(bytes);
  out.verse=out.first_atom=out.line_start=1;
  for(unsigned verse=1;verse<=7;++verse) {
   unsigned before=out.written;
   if(verse==2 || verse==5) {
    BibleFormatEvent atom={BIBLE_FORMAT_ATOM,0,0,1,(const uint8_t*)"X"};
    uint8_t expected[32];unsigned size=0;
    assert(WriteChapterEvent(&out,&atom));
    BufferVerseNumber(verse,expected,&size);
    unsigned start=before+(verse==5); /* inter-verse space */
    assert(out.written==start+size+1);
    assert(!memcmp(bytes+start,expected,size));
    assert(bytes[out.written-1]=='X');
   }
   BibleFormatEvent end={BIBLE_FORMAT_SPACE,0,0,1,(const uint8_t*)"\\n"};
   unsigned after=out.written;
   assert(WriteChapterEvent(&out,&end));
   assert(out.written==after); /* no marker or blank line for empty slots */
   if(verse!=2 && verse!=5) assert(out.written==before);
  }
  assert(out.verse==8);
 }
 return 0;
}
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / 'test.c').write_text(code)
            subprocess.run(['cc', '-std=c99', '-Wall', '-Wextra', '-Werror',
                            '-I'+str(APP), str(path/'test.c'), '-o', str(path/'test')], check=True)
            subprocess.run([str(path/'test')], check=True)


if __name__ == '__main__':
    unittest.main()
