import unittest

from edu_vision.config import load_config
from edu_vision.language import LanguagePack, cycle_language, detect_language, heuristic_language, phrase
from edu_vision.language.packs import to_iso639_1


class LanguageTests(unittest.TestCase):
    def test_heuristic_scripts(self):
        self.assertEqual(heuristic_language("এটি একটি বই।"), "bn")
        self.assertEqual(heuristic_language("यह एक पुस्तक है।"), "hi")
        self.assertEqual(heuristic_language("This is a book."), "en")

    def test_detect_falls_back_without_lingua(self):
        cfg = load_config(use_env=False)
        cfg["language"]["detector"] = "script-heuristic"
        code, method = detect_language("বই", ["en", "bn"], cfg)
        self.assertEqual(code, "bn")
        self.assertEqual(method, "script-heuristic")

    def test_cycle(self):
        packs = [LanguagePack("en", "English", "tesseract"), LanguagePack("bn", "Bangla", "tesseract")]
        self.assertEqual(cycle_language("en", packs), "bn")
        self.assertEqual(cycle_language("bn", packs), "en")

    def test_iso_mapping(self):
        self.assertEqual(to_iso639_1("ben"), "bn")
        self.assertEqual(to_iso639_1("hin"), "hi")

    def test_phrase_fallback(self):
        self.assertIn("Object", phrase("object", "xx"))
        self.assertIn("বস্তু", phrase("object", "bn"))


if __name__ == "__main__":
    unittest.main()
