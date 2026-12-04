"""Reviewed CSB section introductions belong before the next chapter's headings."""
from pathlib import Path
import json
import sys
import unittest

APP = Path(__file__).resolve().parents[2] / 'applets/BibleWise'
sys.path.insert(0, str(APP))
from format_data import read_formatting, inline_formatting


class CSBHeadings(unittest.TestCase):
    def test_all_ten_section_boundaries(self):
        data = read_formatting('csb', APP / 'upstream')
        keys = [(book['book'], chapter)
                for book in json.loads((APP/'upstream/data/books.json').read_bytes())
                for chapter in range(1, book['numChapters'] + 1)]
        cases = [
            ('Job', 4, [(5, 'First Series of Speeches'), (4, 'Eliphaz Speaks')]),
            ('Job', 15, [(5, 'Second Series of Speeches'), (4, 'Eliphaz Speaks')]),
            ('Job', 22, [(5, 'Third Series of Speeches'), (4, 'Eliphaz Speaks')]),
            ('Psalm', 42, [(5, 'BOOK II'), (6, '(Psalms 42-72)'), (4, 'Longing for God')]),
            ('Psalm', 73, [(5, 'BOOK III'), (6, '(Psalms 73-89)'), (4, 'God’s Ways Vindicated')]),
            ('Psalm', 90, [(5, 'BOOK IV'), (6, '(Psalms 90-106)'), (4, 'Eternal God and Mortal Man')]),
            ('Psalm', 107, [(5, 'BOOK V'), (6, '(Psalms 107-150)'), (4, 'Thanksgiving for God’s Deliverance')]),
            ('Jeremiah', 46, [(5, 'Prophecies against the Nations')]),
            ('Ezekiel', 25, [(5, 'Prophecies Against the Nations'), (4, 'Judgment against Ammon')]),
            ('Revelation', 2, [(5, 'The Letters to the Seven Churches'), (4, 'The Letter to Ephesus')]),
        ]
        for book, chapter, expected in cases:
            with self.subTest(book=book, chapter=chapter):
                ci = keys.index((book, chapter))
                self.assertEqual(data['headings'][ci][:len(expected)],
                                 [(0, level, title) for level, title in expected])
                for _, title in expected[:2] if book == 'Psalm' else expected[:1]:
                    self.assertNotIn(title, [h[2] for h in data['headings'][ci-1]])
        self.assertEqual(sum(map(len, data['headings'])), 3004)
        for atoms, headings in zip(data['atoms'], data['headings']):
            self.assertTrue(all(0 <= position < len(atoms) for position, _, _ in headings))
        blocks, _ = inline_formatting(data)
        self.assertTrue(all(block.endswith(b'\n') for block in blocks))

    def test_chapter_end_headings_are_rejected(self):
        for raw, atoms in [(b'\n', []),
                           (b'Word\n', [dict(text='Word', byte=0, first=True, style=0, layout=0)])]:
            data = dict(atoms=[atoms], headings=[[(len(atoms), 4, 'End')]],
                        blocks=[raw], default_layout=0)
            with self.assertRaisesRegex(ValueError, 'Heading must precede'):
                inline_formatting(data)


if __name__ == '__main__':
    unittest.main()
