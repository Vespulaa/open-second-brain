import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from store import connect, ingest, review, export


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'test.sqlite3'
        self.db = connect(self.path)
        self.addCleanup(self.db.close)
        self.a = {'id':'a','source':'synthetic','claim':'example','tags':['x'],'related':['b'],'skill':'reading'}
        self.b = {'id':'b','source':'synthetic','claim':'counterpoint'}

    def test_persistence_and_provenance(self):
        self.assertEqual(ingest(self.db, [self.a,self.b]), 2)
        with closing(connect(self.path)) as db:
            data = export(db)
        self.assertEqual(len(data['sources']), 1)
        self.assertEqual(data['notes'][0]['status'], 'unverified')
        self.assertEqual(len(data['notes'][0]['content_hash']), 64)
        self.assertEqual(data['notes'][0]['skill'], 'reading')
        self.assertEqual(data['links'][0]['target'], 'b')

    def test_review_history(self):
        ingest(self.db, [self.a,self.b])
        review(self.db, 'a', 'supported', 'synthetic evidence reference')
        review(self.db, 'a', 'disputed', 'synthetic counterevidence reference')
        data = export(self.db)
        self.assertEqual(data['notes'][0]['status'], 'disputed')
        self.assertEqual([r['status'] for r in data['reviews']], ['supported','disputed'])

    def test_evidence_required(self):
        ingest(self.db, [self.a,self.b])
        with self.assertRaises(ValueError):
            review(self.db, 'a', 'supported', ' ')
        self.assertEqual(export(self.db)['notes'][0]['status'], 'unverified')

    def test_unknown_note(self):
        with self.assertRaises(ValueError):
            review(self.db, 'missing', 'supported', 'example')
        self.assertEqual(export(self.db)['reviews'], [])

    def test_atomic_import(self):
        ingest(self.db, [self.a,self.b])
        c = {'id':'c','source':'new source','claim':'new claim'}
        with self.assertRaises(sqlite3.IntegrityError):
            ingest(self.db, [c,self.b])
        self.assertEqual(len(export(self.db)['notes']), 2)
        self.assertEqual(len(export(self.db)['sources']), 1)

    def test_invalid_batch(self):
        with self.assertRaises(ValueError):
            ingest(self.db, [self.a])
        self.assertEqual(export(self.db)['notes'], [])
