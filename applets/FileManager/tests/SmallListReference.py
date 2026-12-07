"""Independent native nine-pixel font/geometry oracle; never reads a capture."""
import struct
from PIL import Image


def Render(rom, title, footer, rows, choice=None, first=None):
    # Reviewed Neo 3.15 built-in small font, also used by picker_reference.py.
    base = 0x410000
    height, maximum, stride, _, widths, offsets, pixels = struct.unpack_from(
        '>4BIII', rom, 0x44d592-base)
    assert height == 9 and 0 < maximum <= 16
    image = Image.new('L', (264, 64), 255)

    def Text(y, text):
        x = 6
        for code in text.encode('latin1'):
            width = rom[widths-base+code] if widths else maximum
            offset = struct.unpack_from('>H', rom, offsets-base+2*code)[0] if offsets else code*stride
            if x+width > 258:
                break
            for dy in range(height):
                for dx in range(width):
                    if rom[pixels-base+offset+dy//8*width+dx] >> (dy % 8) & 1:
                        image.putpixel((x+dx, y+dy), 0)
            x += width

    def Invert(y):
        for yy in range(y, y+9):
            for xx in range(264):
                image.putpixel((xx, yy), 255-image.getpixel((xx, yy)))

    Text(0, title)
    Invert(0)
    if first is None:
        first = max(0, choice-4) if choice is not None else 0
    for row, label in enumerate(rows[first:first+5]):
        y = 10+9*row
        Text(y, label)
        if first+row == choice:
            Invert(y)
    Text(55, footer)
    return image
