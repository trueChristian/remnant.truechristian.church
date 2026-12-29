"""Reader ink must only apply to reviewed image bytes, including retained assets."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from article_ink import ink_markup, load_ink_profiles

NAME = '00000000-0000-4000-9000-000000000001-1.jpg'
SRC = '/images/articles/' + NAME
DATA = b'reviewed ink'
DIGEST = hashlib.sha256(DATA).hexdigest()


class ArticleInkTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.file = self.root / SRC.lstrip('/')
        self.file.parent.mkdir(parents=True)
        self.file.write_bytes(DATA)

    def profiles(self, document):
        registry = self.root / 'test.json'
        registry.write_text(json.dumps(document), encoding='utf-8')
        return load_ink_profiles(registry, self.root)

    def test_replacement_and_unrelated_photographs_do_not_inherit_a_filter(self):
        retained = f'/images/articles/retained/{DIGEST}/{NAME}'
        copy = self.root / retained.lstrip('/')
        copy.parent.mkdir(parents=True)
        copy.write_bytes(DATA)
        self.file.write_bytes(b'replacement photo')
        profiles = self.profiles({'scan': {'paper': 169, 'ink': 52, 'images': {NAME: DIGEST}}})
        self.assertEqual(set(profiles), {retained})
        self.assertEqual(ink_markup([{'public_path': SRC}], profiles), ('', ''))
        styles, svg = ink_markup([{'public_path': retained}, {'public_path': SRC}], profiles)
        self.assertIn(retained, styles)
        self.assertNotIn(SRC, styles)
        self.assertIn('article-ink-scan', svg)
        self.assertEqual(copy.read_bytes(), DATA)
        self.assertEqual(self.file.read_bytes(), b'replacement photo')

    def test_stroke_coverage_continuous_in_both_directions_and_zero_outside_image(self):
        for paper, ink in [(169, 52), (88, 227)]:
            profiles = self.profiles({'scan': {'paper': paper, 'ink': ink, 'images': {NAME: DIGEST}}})
            styles, svg = ink_markup([{'public_path': SRC}, {'src': SRC}], profiles)
            self.assertIn('url(#article-ink-scan)', styles)
            filters = ET.fromstring(svg).findall('defs/filter')
            self.assertEqual(len(filters), 1)
            matrix = list(map(float, filters[0].find('feColorMatrix').get('values').split()))
            self.assertEqual(len(matrix), 20)
            self.assertEqual(matrix[-1], 0)
            for tone, expected in [(paper, 0), ((paper + ink) / 2, .5), (ink, 1)]:
                self.assertAlmostEqual(sum(matrix[15:18]) * tone / 255 + matrix[18], expected, places=5)

    def test_native_transparency_only_adapts_to_the_theme(self):
        profiles = self.profiles({'transparent': {'images': {NAME: DIGEST}}})
        styles, svg = ink_markup([{'src': SRC}], profiles)
        self.assertIn('--article-ink-theme', styles)
        self.assertNotIn('url(', styles)
        self.assertEqual(svg, '')

    def test_registry_rejects_invalid_or_ambiguous_profiles(self):
        native = {'images': {NAME: DIGEST}}
        for invalid in [
            {'scan': {'paper': 255, 'ink': 255, **native}},
            {'scan': {'paper': 256, 'ink': 0, **native}},
            {'bad"selector': native},
            {'transparent': {'images': {'../' + NAME: DIGEST}}},
            {'transparent': {'images': {NAME: 'unknown'}}},
            {'transparent': native, 'white-ink': native},
        ]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.profiles(invalid)
