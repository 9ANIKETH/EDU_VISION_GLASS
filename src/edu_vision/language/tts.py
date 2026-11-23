"""TTS tier chain: Piper -> MMS-TTS -> eSpeak-NG.

Each tier receives the same text and target language. The first tier that
produces a playable WAV wins. Failures are logged, never fatal.

Hardening: control characters are stripped, input length is capped, temporary
audio lives in a 0700 directory that is removed even on crash paths, and
eSpeak receives ``--`` so OCR text cannot be parsed as an option.
"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any, Dict, Optional

ISO3 = {"en": "eng", "bn": "ben", "hi": "hin", "ur": "urd", "ta": "tam", "te": "tel",
        "mr": "mar", "gu": "guj", "pa": "pan", "fr": "fra", "de": "deu", "es": "spa"}
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_MODULE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]*$")
MAX_SPEECH_CHARS = 1000


def _safe_text(text: str) -> str:
    return _CONTROL_RE.sub(" ", str(text or "")).strip()[:MAX_SPEECH_CHARS]


def _clean_log(text: Any) -> str:
    return _CONTROL_RE.sub(" ", str(text or ""))[-300:]


def _piper_voice(lang: str, cfg: Dict[str, Any]) -> Optional[str]:
    pcfg = cfg["language"].get("piper", {})
    voices = pcfg.get("voices", {}) or {}
    if lang in voices:
        return str(voices[lang])
    if pcfg.get("voice"):
        return str(pcfg["voice"])
    data_dir = Path(pcfg.get("data_dir", "") or "")
    if data_dir.is_dir():
        candidates = sorted(data_dir.glob(f"{lang}_*.onnx")) or sorted(data_dir.glob(f"{ISO3.get(lang, lang)}_*.onnx"))
        if candidates:
            return str(candidates[0])
    return None


def _piper(text: str, lang: str, cfg: Dict[str, Any], audio: Any, log: Any) -> bool:
    voice = _piper_voice(lang, cfg)
    if not voice:
        log.debug("Piper tier skipped: no voice configured for %s", lang)
        return False
    pcfg = cfg["language"].get("piper", {})
    module = str(pcfg.get("module", "piper"))
    if not _MODULE_RE.fullmatch(module):
        log.warning("Piper module name rejected: %s", module[:40])
        return False
    with tempfile.TemporaryDirectory(prefix="eduvision-tts-") as tmpdir:
        wav_path = Path(tmpdir) / "speech.wav"
        try:
            cmd = [sys.executable, "-m", module, "-m", voice, "-f", str(wav_path)]
            if pcfg.get("data_dir"):
                cmd += ["--data-dir", str(pcfg["data_dir"])]
            cmd += ["--", text]
            result = subprocess.run(cmd, check=False, timeout=90, capture_output=True, text=True)
            if result.returncode != 0:
                log.debug("Piper failed: %s", _clean_log(result.stderr))
                return False
            return audio.play_wav(str(wav_path))
        except Exception as exc:
            log.debug("Piper tier error: %s", _clean_log(exc))
            return False


def _mms(text: str, lang: str, cfg: Dict[str, Any], audio: Any, log: Any) -> bool:
    mcfg = cfg["language"].get("mms", {})
    models = mcfg.get("models", {}) or {}
    model_name = str(models.get(lang) or f"facebook/mms-tts-{ISO3.get(lang, mcfg.get('language', lang))}")
    with tempfile.TemporaryDirectory(prefix="eduvision-tts-") as tmpdir:
        wav_path = Path(tmpdir) / "speech.wav"
        try:
            import numpy as np  # type: ignore
            import torch  # type: ignore
            from transformers import AutoTokenizer, VitsModel  # type: ignore

            # Offline-first: never silently download a model during a button action.
            # Pre-stage models with your setup script; set local_files_only=false
            # explicitly in config if you knowingly want a one-time download.
            local_only = bool(mcfg.get("local_files_only", True))
            if not local_only:
                log.warning("MMS-TTS downloads are enabled; verify the model source and timeout")
            model = VitsModel.from_pretrained(model_name, local_files_only=local_only)
            tokenizer = AutoTokenizer.from_pretrained(model_name, local_files_only=local_only)
            inputs = tokenizer(text, return_tensors="pt")
            with torch.no_grad():
                waveform = model(**inputs).waveform
            samples = waveform.squeeze().cpu().numpy().astype(np.float32)
            samples = np.clip(samples, -1.0, 1.0)
            pcm = (samples * 32767).astype("<i2")
            rate = int(model.config.sampling_rate)
            with wave.open(str(wav_path), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(rate)
                wav.writeframes(pcm.tobytes())
            return audio.play_wav(str(wav_path))
        except Exception as exc:
            log.debug("MMS-TTS tier error (%s): %s", model_name, _clean_log(exc))
            return False


def _espeak(text: str, lang: str, cfg: Dict[str, Any], audio: Any, log: Any) -> bool:
    ecfg = cfg["language"].get("espeak", {})
    voices = ecfg.get("voices", {}) or {}
    voice = str(voices.get(lang) or ecfg.get("voice", "en"))
    command = str(ecfg.get("command", "espeak-ng"))
    with tempfile.TemporaryDirectory(prefix="eduvision-tts-") as tmpdir:
        wav_path = Path(tmpdir) / "speech.wav"
        try:
            result = subprocess.run(
                [command, "-v", voice, "-w", str(wav_path), "--", text],
                check=False,
                timeout=60,
                capture_output=True,
                text=True,
            )
            if result.returncode != 0:
                log.debug("eSpeak failed: %s", _clean_log(result.stderr))
                return False
            return audio.play_wav(str(wav_path))
        except FileNotFoundError:
            log.debug("eSpeak tier skipped: %s not installed", command)
            return False
        except Exception as exc:
            log.debug("eSpeak tier error: %s", _clean_log(exc))
            return False


def speak(text: str, lang: str, cfg: Dict[str, Any], audio: Any, log: Any) -> bool:
    """Speak text using configured tier order. Returns True if any tier worked."""
    safe = _safe_text(text)
    if not safe:
        return False
    tiers = cfg["language"].get("tts_tiers", ["piper", "mms", "espeak"])
    for tier in tiers:
        if tier == "piper":
            ok = _piper(safe, lang, cfg, audio, log)
        elif tier == "mms":
            ok = _mms(safe, lang, cfg, audio, log)
        elif tier == "espeak":
            ok = _espeak(safe, lang, cfg, audio, log)
        else:
            log.warning("Unknown TTS tier %s", _clean_log(tier)[:40])
            continue
        if ok:
            log.debug("TTS spoke via %s (%s)", tier, lang)
            return True
    log.warning("No TTS tier could speak text in %s", lang)
    return False
