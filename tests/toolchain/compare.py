#!/usr/bin/env python3
"""Compare the saved checkpoint cohort with current independently checked images."""
import argparse
import hashlib
import json
from pathlib import Path
from image import validate

ROOT=Path(__file__).resolve().parents[2]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline',type=Path,default=Path(__file__).with_name('checkpoint-sizes.json'))
    parser.add_argument('--output',type=Path,help='explicitly retain machine-readable comparison')
    args=parser.parse_args()
    baseline=json.loads(args.baseline.read_text())
    rows=[]
    for before in baseline['images']:
        path=ROOT/before['image']
        if not path.is_file():
            raise RuntimeError(f'Missing {path}; build the full comparison cohort, including FileManager')
        now=validate(path)
        rows.append(dict(image=before['image'],checkpoint_rom=before['rom'],checkpoint_ram=before['ram'],
                         rom=now['rom'],ram=now['ram'],rom_delta=now['rom']-before['rom'],
                         ram_delta=now['ram']-before['ram'],sha256=hashlib.sha256(path.with_suffix('.OS3KApp').read_bytes()).hexdigest()))
    for row in rows:
        if row['image'].startswith('applets'):
            print(f"{row['image']}: ROM {row['rom']} ({row['rom_delta']:+}), RAM {row['ram']} ({row['ram_delta']:+})")
    font_rows=[r for r in rows if r['image'].startswith('fonts')]
    assert len(font_rows)==19
    print(f"Fonts: {len(font_rows)}, ROM delta {sum(r['rom_delta'] for r in font_rows):+}, RAM delta {sum(r['ram_delta'] for r in font_rows):+}")
    print(f"Common {len(rows)}-image measurement cohort: ROM {sum(r['rom_delta'] for r in rows):+}, RAM {sum(r['ram_delta'] for r in rows):+}; includes mutually exclusive MicroPython variants")
    if args.output:
        args.output.write_text(json.dumps(dict(baseline=baseline['checkpoint'],images=rows),indent=2)+'\n')


if __name__=='__main__':main()
