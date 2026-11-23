import unittest

from edu_vision.config import load_config
from edu_vision.hal import create_backend, detect_backend_name
from edu_vision.logging_setup import setup_logging


class HALTests(unittest.TestCase):
    def test_detection_and_creation(self):
        cfg = load_config(use_env=False)
        cfg["board"]["force"] = "sim"
        self.assertEqual(detect_backend_name(cfg), "sim")
        log = setup_logging(cfg, force_stdout=True)
        backend = create_backend(cfg, log)
        backend.camera().open()
        backend.camera().read()
        info = backend.board_info()
        self.assertEqual(info.backend, "sim")
        backend.close()


if __name__ == "__main__":
    unittest.main()
