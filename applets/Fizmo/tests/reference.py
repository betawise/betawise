"""Author the status reference from explicit text and the independent font.

Never reads a guest capture. Regeneration is only for deliberate reference edits.
"""
from pathlib import Path
import sys
from PIL import Image
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/'betawise/tests/mame/asneo'))
from neo_reader import bitmap,FONT
bits=bitmap(FONT,(1536,8))
line=' Test Room'.ljust(25)+'Score: 0  Turns: 0 '
assert len(line)==44
image=Image.new('1',(264,8))
# Reference PNG white=paper and black=ink. Status reverses each glyph cell.
image.putdata([255 if bits[y*1536+ord(line[x//6])*6+x%6] else 0
               for y in range(8) for x in range(264)])
if __name__=='__main__':
    image.save(Path(__file__).parent/'fixtures/status.png')
