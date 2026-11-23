import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path

from edu_vision import env as envmod
from edu_vision.config import load_config


class EnvLoaderTests(unittest.TestCase):
    def setUp(self):
        self._saved = {k: v for k, v in os.environ.items() if k.startswith("EDUVISION_")}
        for key in list(os.environ):
            if key.startswith("EDUVISION_"):
                del os.environ[key]
        envmod._reset_state()

    def tearDown(self):
        for key in list(os.environ):
            if key.startswith("EDUVISION_"):
                del os.environ[key]
        os.environ.update(self._saved)
        envmod._reset_state()

    def _write_env(self, text: str) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / ".env"
        path.write_text(text, encoding="utf-8")
        return path

    def test_parse_quotes_comments_and_prefix_filter(self):
        path = self._write_env(
            "\n".join(
                [
                    "# full line comment",
                    "EDUVISION_LOG_LEVEL=DEBUG",
                    'EDUVISION_BOARD_BACKEND="sim" # inline comment',
                    "export EDUVISION_OUTPUT_LANGUAGE='bn'",
                    "NOT_EDUVISION=ignored",
                    "MALFORMED LINE",
                ]
            )
        )
        with contextlib.redirect_stderr(io.StringIO()):
            used = envmod.load_env(path)

        self.assertEqual(used, path)
        self.assertEqual(os.environ["EDUVISION_LOG_LEVEL"], "DEBUG")
        self.assertEqual(os.environ["EDUVISION_BOARD_BACKEND"], "sim")
        self.assertEqual(os.environ["EDUVISION_OUTPUT_LANGUAGE"], "bn")
        self.assertNotIn("NOT_EDUVISION", os.environ)
        self.assertNotIn("MALFORMED", os.environ)

    def test_process_environment_wins_until_override(self):
        path = self._write_env("EDUVISION_LOG_LEVEL=DEBUG\nEDUVISION_LOG_DIR=/tmp/ev\n")
        os.environ["EDUVISION_LOG_LEVEL"] = "WARNING"

        envmod.load_env(path)
        self.assertEqual(os.environ["EDUVISION_LOG_LEVEL"], "WARNING")
        self.assertEqual(os.environ["EDUVISION_LOG_DIR"], "/tmp/ev")

        envmod.load_env(path, override=True, reload=True)
        self.assertEqual(os.environ["EDUVISION_LOG_LEVEL"], "DEBUG")

    def test_disable_flag_skips_file(self):
        path = self._write_env("EDUVISION_LOG_LEVEL=DEBUG\n")
        os.environ["EDUVISION_DISABLE_DOTENV"] = "1"

        used = envmod.load_env(path, reload=True)

        self.assertIsNone(used)
        self.assertNotIn("EDUVISION_LOG_LEVEL", os.environ)

    def test_missing_file_is_not_fatal(self):
        missing = Path(tempfile.gettempdir()) / "eduvision-does-not-exist.env"
        self.assertFalse(missing.exists())
        self.assertIsNone(envmod.load_env(missing, reload=True))

    def test_config_load_uses_env_file_from_process_environment(self):
        path = self._write_env("EDUVISION_BOARD_BACKEND=sim\nEDUVISION_OUTPUT_LANGUAGE=hi\n")
        os.environ["EDUVISION_ENV_FILE"] = str(path)

        cfg = load_config(use_env=True)

        self.assertEqual(cfg["board"]["backend"], "sim")
        self.assertEqual(cfg["language"]["output_language"], "hi")

    def test_use_env_false_skips_dotenv(self):
        path = self._write_env("EDUVISION_BOARD_BACKEND=sim\n")
        os.environ["EDUVISION_ENV_FILE"] = str(path)

        cfg = load_config(use_env=False)

        self.assertNotEqual(cfg["board"]["backend"], "sim")
        self.assertNotIn("EDUVISION_BOARD_BACKEND", os.environ)


if __name__ == "__main__":
    unittest.main()
