import json
import tempfile
import unittest
from pathlib import Path

from workspace import Problem, Store, local_analysis


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "brain.sqlite3"
        self.store = Store(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def note(self, **overrides):
        return self.store.save(dict(title="Ein Gedanke", content="Musik verbindet Ideen. Musik schafft Räume.",
                                    tags=["Musik", "Lernen"], **overrides))

    def test_persistence_search_data_and_topic_graph(self):
        note = self.note()
        other = self.store.save({"title": "Praxis", "content": "Üben", "tags": ["musik"]})
        state = Store(self.path).state()
        self.assertEqual(len(state["notes"]), 2)
        self.assertEqual(state["graph"]["topics"], [{"id": "lernen", "count": 1}, {"id": "musik", "count": 2}])
        self.assertEqual(len(state["graph"]["edges"]), 3)
        self.assertEqual(self.store.get(other["id"])["content"], "Üben")
        self.assertEqual(note["tags"], ["musik", "lernen"])

    def test_conflict_does_not_overwrite_newer_content(self):
        note = self.note()
        updated = self.store.save(dict(note, title="Neu"), note["id"])
        with self.assertRaises(Problem) as raised:
            self.store.save(dict(note, title="Alt"), note["id"])
        self.assertEqual(raised.exception.status, 409)
        self.assertEqual(self.store.get(note["id"])["title"], "Neu")
        self.assertEqual(updated["version"], 2)

    def test_archive_restore_and_export_preserve_content(self):
        note = self.note()
        archived = self.store.archive(note["id"], True, note["version"])
        self.assertEqual(self.store.state()["graph"]["notes"], [])
        self.assertEqual(self.store.export()["notes"][0]["content"], note["content"])
        self.store.archive(note["id"], False, archived["version"])
        self.assertEqual(len(self.store.state()["graph"]["notes"]), 1)

    def test_analysis_is_invalidated_by_content_edit(self):
        note = self.note()
        analyzed = self.store.save_analysis(note["id"], note["version"], local_analysis(note))
        self.assertEqual(analyzed["analysis"]["mode"], "local")
        self.assertIn("musik", analyzed["analysis"]["concepts"])
        updated = self.store.save(dict(analyzed, content="Neue Erkenntnis"), note["id"])
        self.assertIsNone(updated["analysis"])

    def test_inflight_analysis_cannot_replace_edited_note(self):
        note = self.note()
        self.store.save(dict(note, content="Inzwischen geändert"), note["id"])
        with self.assertRaises(Problem):
            self.store.save_analysis(note["id"], note["version"], local_analysis(note))
        self.assertIsNone(self.store.get(note["id"])["analysis"])

    def test_backup_roundtrip_keeps_progress_archive_and_analysis(self):
        note = self.note()
        analyzed = self.store.save_analysis(note["id"], note["version"], local_analysis(note))
        self.store.archive(note["id"], True, analyzed["version"])
        self.store.save({"title": "Ziel", "steps": [{"title": "Fertig", "done": True}]}, table="paths")
        backup = json.loads(json.dumps(self.store.export()))
        target = Store(Path(self.tmp.name) / "restored.sqlite3")
        self.assertEqual(target.import_data(backup), {"imported": 2, "skipped": 0})
        restored = target.export()
        self.assertTrue(restored["notes"][0]["archived"])
        self.assertEqual(restored["notes"][0]["analysis"], analyzed["analysis"])
        self.assertTrue(restored["paths"][0]["steps"][0]["done"])
        self.assertEqual(target.import_data(backup), {"imported": 0, "skipped": 2})

    def test_import_id_conflict_keeps_both_versions(self):
        note = self.note()
        backup = self.store.export()
        backup["notes"][0]["content"] = "Andere Version"
        self.store.import_data(backup)
        self.assertEqual(len(self.store.state()["notes"]), 2)
        self.assertEqual(self.store.get(note["id"])["content"], note["content"])

    def test_import_validation_is_atomic(self):
        self.note()
        backup = self.store.export()
        backup["notes"][0]["id"] = "new-note"
        backup["paths"] = [{"title": "Bad", "steps": [{"title": "step", "done": "false"}]}]
        with self.assertRaises(Problem):
            self.store.import_data(backup)
        self.assertEqual(len(self.store.state()["notes"]), 1)

    def test_note_and_path_validation(self):
        cases = [{"title": "", "content": "x"}, {"title": "x", "content": " "},
                 {"title": "x", "content": "y", "source": "javascript:alert(1)"},
                 {"title": "x", "content": "y", "source": "https://[invalid"},
                 {"title": "x", "content": "y", "tags": "music"}]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(Problem):
                self.store.save(case)
        with self.assertRaises(Problem):
            self.store.save({"title": "No steps", "steps": []}, table="paths")
        self.assertEqual(self.store.state()["notes"], [])


if __name__ == "__main__":
    unittest.main()
