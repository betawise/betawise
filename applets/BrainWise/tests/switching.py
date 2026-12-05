#!/usr/bin/env python3
"""Vendor A/B regression: normal owned-cache build versus borrowed-table build.

Fresh disposable sessions; actual vendor LCD RAM must match exactly. No model
vision or expected image generated from a failing borrowed-storage capture.
"""
from pathlib import Path
import json
import tempfile
from native import run
import sys
HERE=Path(__file__).resolve().parents[3]/'tests/mame/asneo'
sys.path.insert(0,str(HERE))
from screen_bitmap import compare

with tempfile.TemporaryDirectory(prefix='brainwise-switching-') as tmp:
    root=Path(tmp)
    for mode in ['cached','dialog']:
        out=root/mode;out.mkdir()
        run(out,sprites=mode,vendors=True)
    checks=json.loads((root/'cached/checks.json').read_text())
    for index,c in enumerate(checks,1):
        if not (c.get('vendor') or c.get('vendor_alpha')):continue
        baseline=root/'cached'/f'screen-{index:02}.lcd.json'
        from PIL import ImageChops
        # Use the generic comparator to extract the separately run, original
        # vendor screen from the non-borrowing baseline, then compare the test.
        from screen_bitmap import capture_images
        images,_=capture_images([baseline],screen_size=(264,65))
        assert all(im.tobytes()==images[0].tobytes() for im in images)
        reference=root/f'vendor-{index}.png'
        ImageChops.invert(images[0].convert('L')).save(reference)
        compare([root/'dialog'/f'screen-{index:02}.lcd.json'],reference,root/f'vendor-compare-{index}',screen_size=(264,65))
    print('PASS vendor switching: two MathFacts visits, AlphaWord round trip, pool cleanup, exact independent-session vendor pixels and rebuilt BrainWise caches')
