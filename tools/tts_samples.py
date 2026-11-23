#!/usr/bin/env python3
"""Generate WAV samples from every configured TTS tier, per language.

This does not play audio: it intercepts the generated WAV and saves it.
Use it to verify voice quality before a blind-user trial.

Usage:
    python3 tools/tts_samples.py --lang en --lang bn --out-dir data/tts_samples
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from edu_vision.config import load_config  # noqa: E402
from edu_vision.language import phrase, speak  # noqa: E402
from edu_vision.logging_setup import setup_logging  # noqa: E402

SAMPLE_KEYS = ("starting", "object", "no_objects", "obstacle", "low_battery", "tof_silent")


class SavingAudio:
    """Minimal Audio stand-in that copies generated WAVs to a destination."""

    name = "saving-audio"

    def __init__(self, out_dir: Path, label: str) -> None:
        self.out_dir = out_dir
        self.label = label
        self.saved = 0

    def play_wav(self, path: str) -> bool:
        self.out_dir.mkdir(parents=True, exist_ok=True)
        target = self.out_dir / f"{self.label}_{self.saved + 1}.wav"
        shutil.copyfile(path, target)
        self.saved += 1
        return True

    def beep(self, frequency_hz: int, duration_ms: int) -> bool:
        return False

    def close(self) -> None:
        pass


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", help="JSON config override")
    parser.add_argument("--lang", action="append", default=[], help="ISO 639-1 code (repeatable)")
    parser.add_argument("--text", help="Custom sentence instead of built-in phrases")
    parser.add_argument("--out-dir", default="data/tts_samples")
    args = parser.parse_args()

    cfg = load_config(args.config)
    log = setup_logging(cfg, force_stdout=True)
    languages = args.lang or ["en", "bn", "hi"]
    out_dir = Path(args.out_dir)

    for lang in languages:
        texts = [(f"custom_{i}", args.text) for i in range(1)] if args.text else [
            (key, phrase(key, lang)) for key in SAMPLE_KEYS
        ]
        for label, text in texts:
            audio = SavingAudio(out_dir, f"{lang}_{label}")
            ok = speak(text, lang, cfg, audio, log)
            status = f"saved {audio.saved} file(s)" if ok else "no TTS tier produced audio"
            print(f"[{lang}] {label}: {status}")

    print(f"Samples directory: {out_dir.resolve()}")
    print("If no files were saved, install a Piper voice, MMS model, or espeak-ng (see docs).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
