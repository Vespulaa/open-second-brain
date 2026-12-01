import tempfile
import unittest
from pathlib import Path
from store import connect
from inbox import capture, listing, read_text, remove


class InboxTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = connect(self.root / 'test.sqlite3')
        self.addCleanup(self.db.close)

    def test_requires_authorization(self):
        with self.assertRaises(ValueError):
            capture(self.db, url='https://example.org/item')
        self.assertEqual(listing(self.db), [])

    def test_text_and_deduplication(self):
        p = self.root / 'synthetic.txt'
        p.write_text('Synthetic sample', encoding='utf-8')
        ident = capture(self.db, path=p, authorized=True)
        self.assertEqual(capture(self.db, path=p, authorized=True), ident)
        self.assertEqual(len(listing(self.db)), 1)
        self.assertEqual(read_text(self.db, ident), 'Synthetic sample')
        self.assertNotIn('payload', listing(self.db)[0])

    def test_media_is_pending(self):
        p = self.root / 'fixture.png'
        p.write_bytes(b'synthetic placeholder, not a real image')
        ident = capture(self.db, path=p, authorized=True)
        self.assertEqual(listing(self.db)[0]['state'], 'pending_extraction')
        with self.assertRaises(ValueError):
            read_text(self.db, ident)

    def test_url_is_reference_only(self):
        ident = capture(self.db, url='https://example.org/item', authorized=True)
        self.assertEqual(listing(self.db)[0]['state'], 'reference_only')
        self.assertEqual(listing(self.db)[0]['label'], 'example.org')
        self.assertTrue(remove(self.db, ident))
        self.assertEqual(listing(self.db), [])

    def test_rejects_bad_urls(self):
        for url in ('file:///etc/passwd', 'https://name:secret@example.org', 'https://'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                capture(self.db, url=url, authorized=True)

    def test_unsupported_and_empty_files(self):
        for name in ('sample.exe', 'empty.txt'):
            p = self.root / name
            p.write_bytes(b'')
            with self.assertRaises(ValueError):
                capture(self.db, path=p, authorized=True)
        self.assertEqual(listing(self.db), [])
