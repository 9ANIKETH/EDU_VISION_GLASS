"""Enumerate installed language packs from Tesseract and optional engines."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

LANGUAGE_NAMES = {
    "en": "English", "bn": "Bangla", "hi": "Hindi", "ur": "Urdu", "ta": "Tamil",
    "te": "Telugu", "mr": "Marathi", "gu": "Gujarati", "pa": "Punjabi", "fr": "French",
    "de": "German", "es": "Spanish", "ar": "Arabic", "ru": "Russian", "zh": "Chinese",
}


@dataclass
class LanguagePack:
    code: str
    name: str
    source: str  # tesseract / lingua / argos / tts


def list_tesseract_languages(tesseract: str = "tesseract") -> List[str]:
    """Return Tesseract's installed traineddata codes (e.g. eng, ben, hin)."""
    try:
        result = subprocess.run(
            [tesseract, "--list-langs"],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except FileNotFoundError:
        return []
    if result.returncode != 0:
        return []
    langs: List[str] = []
    for line in result.stdout.splitlines()[1:]:
        code = line.strip()
        if code and not code.startswith("List of available languages"):
            langs.append(code)
    return sorted(set(langs))


def to_iso639_1(code: str) -> str:
    """Map common Tesseract codes to ISO 639-1 where a known mapping exists."""
    mapping = {"eng": "en", "ben": "bn", "hin": "hi", "urd": "ur", "tam": "ta",
               "tel": "te", "mar": "mr", "guj": "gu", "pan": "pa", "fra": "fr",
               "fre": "fr", "deu": "de", "ger": "de", "spa": "es", "ara": "ar",
               "rus": "ru", "chi": "zh", "zho": "zh"}
    lower = code.lower()
    return mapping.get(lower, lower[:2] if len(lower) == 3 else lower)


def enumerate_packs(cfg: Dict[str, Any], log: Optional[Any] = None) -> List[LanguagePack]:
    """All usable languages, deduplicated, Tesseract first."""
    packs: List[LanguagePack] = []
    tesseract = str(cfg.get("ocr", {}).get("tesseract", "tesseract"))
    for code in list_tesseract_languages(tesseract):
        iso = to_iso639_1(code)
        packs.append(LanguagePack(iso, LANGUAGE_NAMES.get(iso, code), "tesseract"))

    seen = {p.code for p in packs}
    try:
        from lingua import Language  # type: ignore

        for lang in sorted(Language.all()):
            iso = getattr(lang, "iso_code_639_1", None)
            code = getattr(iso, "name", "").lower()
            if code and code not in seen:
                packs.append(LanguagePack(code, LANGUAGE_NAMES.get(code, str(lang)), "lingua"))
                seen.add(code)
    except Exception as exc:
        if log:
            log.debug("lingua language enumeration skipped: %s", exc)

    try:
        import argostranslate.translate  # type: ignore

        for lang in argostranslate.translate.get_installed_languages():
            code = str(getattr(lang, "code", "")).lower()
            if code and code not in seen:
                packs.append(LanguagePack(code, LANGUAGE_NAMES.get(code, str(lang)), "argos"))
                seen.add(code)
    except Exception as exc:
        if log:
            log.debug("argos language enumeration skipped: %s", exc)

    return packs


def cycle_language(current: str, packs: List[LanguagePack]) -> str:
    """Move to the next available language code."""
    codes = [p.code for p in packs]
    if not codes:
        return current
    try:
        idx = codes.index(current)
    except ValueError:
        return codes[0]
    return codes[(idx + 1) % len(codes)]
