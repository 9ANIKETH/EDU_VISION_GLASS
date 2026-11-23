import tempfile
import unittest
from pathlib import Path

from edu_vision.config import load_config
from edu_vision.language import phrase
from edu_vision.logging_setup import setup_logging
from edu_vision.memory import MemoryRAG, MemoryStore


def enabled_cfg(tmp: str):
    cfg = load_config(use_env=False)
    cfg["memory"]["enabled"] = True
    cfg["memory"]["db_path"] = str(Path(tmp) / "memory.sqlite")
    return cfg


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = enabled_cfg(self.tmp.name)
        self.log = setup_logging(self.cfg, force_stdout=True)
        # Register temp cleanup first so store.close() runs before it (LIFO).
        self.addCleanup(self.tmp.cleanup)

    def make_store(self):
        store = MemoryStore(self.cfg, self.log)
        self.addCleanup(store.close)
        return store

    def test_disabled_store_records_nothing(self):
        cfg = load_config(use_env=False)
        cfg["paths"]["data_dir"] = self.tmp.name
        store = MemoryStore(cfg, self.log)
        self.addCleanup(store.close)
        self.assertFalse(store.add("text", "hello"))
        self.assertEqual(store.search("hello"), [])
        self.assertEqual(store.stats()["count"], 0)

    def test_add_search_recent_and_stats(self):
        store = self.make_store()
        self.assertTrue(store.add("text", "The keys are on the kitchen table", lang="en"))
        self.assertTrue(store.add("object", "chair", lang="en"))
        self.assertEqual(store.stats()["count"], 2)
        self.assertEqual(len(store.recent(10)), 2)
        hits = store.search("kitchen")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].kind, "text")

    def test_substring_query_with_punctuation_does_not_crash(self):
        store = self.make_store()
        store.add("text", "Bangla sign: স্বাগতম")
        self.assertIsInstance(store.search('"sign:'), list)

    def test_clear_requires_confirmation(self):
        store = self.make_store()
        store.add("note", "remember me")
        self.assertFalse(store.clear())
        self.assertEqual(store.stats()["count"], 1)
        self.assertTrue(store.clear(confirm=True))
        self.assertEqual(store.stats()["count"], 0)

    def test_export_json(self):
        store = self.make_store()
        store.add("note", "export test")
        target = str(Path(self.tmp.name) / "export.json")
        self.assertTrue(store.export_json(target))
        self.assertIn("export test", Path(target).read_text(encoding="utf-8"))

    def test_rag_grounded_without_llm(self):
        store = self.make_store()
        store.add("text", "The medicines are in the blue box", lang="en")
        store.add("object", "chair", lang="en")
        result = MemoryRAG(store, self.cfg, self.log).answer(
            "Where are the medicines?", lang="en", phrase_fn=phrase
        )
        self.assertEqual(result.mode, "template")
        self.assertIn("blue box", result.answer)
        self.assertEqual(len(result.hits), 1)

    def test_rag_no_hit_says_so(self):
        store = self.make_store()
        result = MemoryRAG(store, self.cfg, self.log).answer("keys", lang="en", phrase_fn=phrase)
        self.assertEqual(result.mode, "none")
        self.assertEqual(result.answer, phrase("memory_no_hit", "en"))


if __name__ == "__main__":
    unittest.main()
