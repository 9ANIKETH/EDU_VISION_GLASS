#!/usr/bin/env python3
"""Measure OCR CER/WER over a folder of labelled images (Bangla/Hindi/English).

Two ways to supply ground truth:
  1. A manifest TSV with columns: image_path <TAB> lang <TAB> expected_text
  2. Per-image .txt file with the same stem (language inferred from folder name)

Usage:
    python3 tools/ocr_accuracy.py --images-dir data/ocr_tests --out ocr_report.csv
"""

from __future__ import annotations

import argparse
import csv
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from edu_vision.config import load_config  # noqa: E402
from edu_vision.logging_setup import setup_logging  # noqa: E402
from edu_vision.ocr import read_text  # noqa: E402

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp"}


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(current[j - 1] + 1, previous[j] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def cer(reference: str, hypothesis: str) -> float:
    reference, hypothesis = normalize(reference), normalize(hypothesis)
    if not reference:
        return 0.0 if not hypothesis else 1.0
    return levenshtein(reference, hypothesis) / len(reference)


def wer(reference: str, hypothesis: str) -> float:
    ref_words, hyp_words = normalize(reference).split(), normalize(hypothesis).split()
    if not ref_words:
        return 0.0 if not hyp_words else 1.0
    return levenshtein(ref_words, hyp_words) / len(ref_words)


@dataclass
class Sample:
    image: Path
    lang: str
    expected: str


def load_samples(images_dir: Path, manifest: Optional[Path]) -> List[Sample]:
    samples: List[Sample] = []
    if manifest:
        with manifest.open(encoding="utf-8") as handle:
            for row in csv.reader(handle, delimiter="\t"):
                if not row or row[0].strip().startswith("#") or len(row) < 3:
                    continue
                samples.append(Sample(Path(row[0].strip()), row[1].strip(), row[2]))
        return samples

    if not images_dir.is_dir():
        return []
    for image in sorted(images_dir.rglob("*")):
        if image.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        truth = image.with_suffix(".txt")
        if not truth.is_file():
            continue
        samples.append(Sample(image, image.parent.name, truth.read_text(encoding="utf-8")))
    return samples


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", help="JSON config override")
    parser.add_argument("--images-dir", default="data/ocr_tests")
    parser.add_argument("--manifest", help="Optional TSV manifest (image, lang, expected)")
    parser.add_argument("--out", default="ocr_report.csv")
    args = parser.parse_args()

    cfg = load_config(args.config)
    log = setup_logging(cfg, force_stdout=True)
    samples = load_samples(Path(args.images_dir), Path(args.manifest) if args.manifest else None)
    if not samples:
        print(f"ERROR: no labelled images found. Check {args.images_dir} or --manifest.")
        return 2

    # Tesseract codes for the languages under test, if installed.
    from edu_vision.language.packs import list_tesseract_languages

    installed = list_tesseract_languages(str(cfg["ocr"].get("tesseract", "tesseract")))
    lang_map = {"en": "eng", "bn": "ben", "hi": "hin"}
    if installed:
        cfg["ocr"]["auto_languages"] = False
        cfg["ocr"]["languages"] = [lang_map.get(s.lang, s.lang) for s in samples if lang_map.get(s.lang, s.lang) in installed] or ["eng"]

    try:
        import cv2  # type: ignore
    except ImportError:
        print("ERROR: opencv-python is required to load test images")
        return 3

    rows: List[Dict[str, object]] = []
    by_lang: Dict[str, List[float]] = {}
    for sample in samples:
        image = cv2.imread(str(sample.image))
        if image is None:
            print(f"WARN: cannot read {sample.image}")
            continue
        try:
            result = read_text(image, cfg, log)
        except Exception as exc:
            print(f"WARN: OCR failed for {sample.image}: {exc}")
            continue
        char_err = cer(sample.expected, result.text)
        word_err = wer(sample.expected, result.text)
        rows.append(
            {
                "image": str(sample.image),
                "lang": sample.lang,
                "cer": round(char_err, 4),
                "wer": round(word_err, 4),
                "confidence": result.mean_confidence,
                "expected": sample.expected[:200],
                "recognized": result.text[:200],
            }
        )
        by_lang.setdefault(sample.lang, []).append(char_err)

    if not rows:
        print("ERROR: no samples were processed successfully")
        return 4

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote {len(rows)} rows to {out_path}")
    for lang, errors in sorted(by_lang.items()):
        print(f"  {lang}: mean CER {sum(errors) / len(errors):.3f} over {len(errors)} images")
    all_errors = [r["cer"] for r in rows]
    print(f"Overall mean CER: {sum(all_errors) / len(all_errors):.3f}")
    print("Note: lower CER/WER is better. Test images must be representative of real use.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
