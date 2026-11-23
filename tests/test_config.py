import unittest

from edu_vision.config import deep_merge, get_path, load_config, set_path, validate_config


class ConfigTests(unittest.TestCase):
    def test_defaults_load(self):
        cfg = load_config(use_env=False)
        self.assertEqual(cfg["board"]["backend"], "auto")
        self.assertEqual(get_path(cfg, "gpio.button_pin"), 17)

    def test_deep_merge(self):
        merged = deep_merge({"a": {"b": 1, "c": 2}}, {"a": {"b": 9}})
        self.assertEqual(merged, {"a": {"b": 9, "c": 2}})

    def test_set_path(self):
        cfg = {}
        set_path(cfg, "a.b.c", 5)
        self.assertEqual(cfg, {"a": {"b": {"c": 5}}})

    def test_validation_detects_bad_backend(self):
        cfg = load_config(use_env=False)
        cfg["board"]["backend"] = "banana"
        self.assertTrue(any("banana" in p for p in validate_config(cfg)))


if __name__ == "__main__":
    unittest.main()
