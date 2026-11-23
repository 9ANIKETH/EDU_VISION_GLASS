"""Tesseract OCR via its stable CLI (no pytesseract version dependency)."""

from __future__ import annotations

import csv
import io
import itertools
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..language.detect import detect_language
from ..language.packs import list_tesseract_languages


@dataclass
class OCRResult:
    text: str
    mean_confidence: float
    detected_language: str
    detector_method: str
    languages_used: List[str]


def _languages_for_ocr(cfg: Dict[str, Any]) -> List[str]:
    ocr_cfg = cfg["ocr"]
    if ocr_cfg.get("auto_languages", True):
        langs = list_tesseract_languages(str(ocr_cfg.get("tesseract", "tesseract")))
        cap = int(ocr_cfg.get("max_auto_languages", 5))
        return langs[:cap] or ["eng"]
    return list(ocr_cfg.get("languages", ["eng"]))


def read_text(frame: Any, cfg: Dict[str, Any], log: Any) -> OCRResult:
    """Run Tesseract TSV on a frame and return cleaned text plus confidence."""
    tesseract = str(cfg["ocr"].get("tesseract", "tesseract"))
    langs = _languages_for_ocr(cfg)
    lang_arg = "+".join(langs)
    psm = int(cfg["ocr"].get("psm", 11))
    min_conf = float(cfg["ocr"].get("min_confidence", 40))
    max_chars = int(cfg["ocr"].get("max_text_chars", 1200))

    with tempfile.TemporaryDirectory() as tmpdir:
        image_path = Path(tmpdir) / "frame.png"
        try:
            import cv2  # type: ignore

            if not cv2.imwrite(str(image_path), frame):
                raise RuntimeError("cv2.imwrite failed")
        except ImportError as exc:
            raise RuntimeError("opencv-python is required for OCR image preparation") from exc

        cmd = [tesseract, str(image_path), "stdout", "-l", lang_arg, "--psm", str(psm), "tsv"]
        try:
            result = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=60)
        except FileNotFoundError as exc:
            raise RuntimeError("tesseract not found; install tesseract-ocr and traineddata packs") from exc
        if result.returncode != 0:
            stderr = re.sub(r"[\r\n\t]+", " ", result.stderr)[:300]
            raise RuntimeError(f"tesseract failed: {stderr}")

    words: List[tuple[int, int, str, float]] = []
    reader = csv.DictReader(io.StringIO(result.stdout), delimiter="\t")
    # A hostile/failed OCR run should not be able to build an unbounded list.
    for row in itertools.islice(reader, 5000):
        text = (row.get("text") or "").strip()
        if not text:
            continue
        try:
            conf = float(row.get("conf", "0"))
        except ValueError:
            conf = 0.0
        if conf < min_conf:
            continue
        try:
            block, line = int(row.get("block_num", 0)), int(row.get("line_num", 0))
        except ValueError:
            block, line = 0, 0
        words.append((block, line, text, conf))

    parts: List[str] = []
    last_key: Optional[tuple[int, int]] = None
    confidences: List[float] = []
    for block, line, text, conf in words:
        key = (block, line)
        if last_key is not None and key != last_key:
            parts.append("\n")
        elif parts and not parts[-1].endswith("\n"):
            parts.append(" ")
        parts.append(text)
        confidences.append(conf)
        last_key = key

    text_out = "".join(parts).strip()[:max_chars]
    detected, method = detect_language(text_out, ["en", "bn", "hi"], cfg)
    mean_conf = sum(confidences) / len(confidences) if confidences else 0.0
    return OCRResult(
        text=text_out,
        mean_confidence=round(mean_conf, 1),
        detected_language=detected,
        detector_method=method,
        languages_used=langs,
    )
