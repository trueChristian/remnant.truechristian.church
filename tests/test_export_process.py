"""Exporter subprocesses retain evidence without owning the website summary."""
import json
import os
from pathlib import Path
import sys
import tempfile
import textwrap
import unittest
from unittest.mock import patch

from scripts.export_sources import ExportError, _run


class ExportProcessTests(unittest.TestCase):
    def test_large_export_preserves_manifest_without_overflowing_parent_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            summary = root / 'summary.md'
            summary.write_text('Website-owned summary\n', encoding='utf-8')
            script = textwrap.dedent('''
                import json, os
                from pathlib import Path
                manifest = {
                    'article_count': 10000,
                    'context': os.environ['EXPORT_TEST_CONTEXT'],
                    'files': {f'content/afr/articles/{i:036d}.html': f'{i:064d}'
                              for i in range(10000)},
                }
                output = json.dumps(manifest)
                Path('manifest.json').write_text(output, encoding='utf-8')
                if os.environ.get('GITHUB_STEP_SUMMARY'):
                    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as handle:
                        handle.write(output)
                print(output)
            ''')
            with patch.dict(os.environ, {'GITHUB_STEP_SUMMARY': str(summary),
                                        'EXPORT_TEST_CONTEXT': 'preserved'}):
                result = _run([sys.executable, '-c', script], root)
                self.assertEqual(os.environ['GITHUB_STEP_SUMMARY'], str(summary))
            manifest = root / 'manifest.json'
            self.assertGreater(manifest.stat().st_size, 1024 * 1024)
            self.assertEqual(result, json.loads(manifest.read_text(encoding='utf-8')))
            self.assertEqual(result['context'], 'preserved')
            self.assertEqual(summary.read_text(encoding='utf-8'), 'Website-owned summary\n')

    def test_exporter_failure_still_reports_error_without_writing_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            summary = root / 'summary.md'
            script = textwrap.dedent('''
                import os, sys
                from pathlib import Path
                if os.environ.get('GITHUB_STEP_SUMMARY'):
                    Path(os.environ['GITHUB_STEP_SUMMARY']).write_text('Child summary')
                print('Selected translation content failed validation', file=sys.stderr)
                sys.exit(3)
            ''')
            with patch.dict(os.environ, {'GITHUB_STEP_SUMMARY': str(summary)}):
                with self.assertRaisesRegex(ExportError, 'content failed validation'):
                    _run([sys.executable, '-c', script], root)
            self.assertFalse(summary.exists())


if __name__ == '__main__':
    unittest.main()
