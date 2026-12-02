"""An incomplete upstream download must not replace the matching metadata set."""
import io
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from scripts.prepare_metadata import extract


class MetadataExtractionTests(unittest.TestCase):
    def test_incomplete_download_preserves_previous_records_and_mapping(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            reviews = root / 'reviews.jsonl'
            reviews.write_text('{"parent_asin":"A"}\n{"parent_asin":"B"}\n')
            output = root / 'metadata.jsonl'
            sidecar = output.with_suffix('.jsonl.mapping.json')
            output.write_text('previous metadata')
            sidecar.write_text('previous mapping')
            with patch('scripts.prepare_metadata.urllib.request.urlopen',
                       return_value=io.BytesIO(b'{"parent_asin":"A"}\n')):
                with self.assertRaisesRegex(ValueError, '1 reviewed parents missing'):
                    extract(reviews, output)
            self.assertEqual(output.read_text(), 'previous metadata')
            self.assertEqual(sidecar.read_text(), 'previous mapping')

    def test_complete_download_records_capture_date_without_filling_empty_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            reviews = root / 'reviews.jsonl'
            reviews.write_text('{"parent_asin":"A"}\n')
            output = root / 'nested' / 'output' / 'metadata.jsonl'
            source = dict(parent_asin='A', title='Source title', main_category=None,
                          features=[], description=[], details={})
            with patch('scripts.prepare_metadata.urllib.request.urlopen',
                       return_value=io.BytesIO((json.dumps(source) + '\n').encode())):
                _, count, missing = extract(reviews, output)
            self.assertEqual((count, missing), (1, set()))
            self.assertEqual(json.loads(output.read_text()), source)
            captured = json.loads(output.with_suffix('.jsonl.mapping.json').read_text())['extraction_date']
            self.assertEqual(date.fromisoformat(captured).isoformat(), captured)


if __name__ == '__main__':
    unittest.main()
