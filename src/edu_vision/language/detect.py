"""Language detection: Lingua when available, Unicode-script heuristic otherwise."""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple


def heuristic_language(text: str) -> str:
    """Very small offline fallback; returns ISO 639-1 or 'und'."""
    if not text.strip():
        return "und"
    ranges = {
        "bn": (0x0980, 0x09FF),
        "hi": (0x0900, 0x097F),
        "ur": (0x0600, 0x06FF),
        "ar": (0x0600, 0x06FF),
        "ru": (0x0400, 0x04FF),
        "el": (0x0370, 0x03FF),
        "zh": (0x4E00, 0x9FFF),
    }
    scores: Dict[str, int] = {}
    for char in text:
        codepoint = ord(char)
        for code, (start, end) in ranges.items():
            if start <= codepoint <= end:
                scores[code] = scores.get(code, 0) + 1
    if scores:
        return max(scores.items(), key=lambda item: item[1])[0]
    latin = sum(1 for c in text if ("a" <= c.lower() <= "z"))
    return "en" if latin >= 2 else "und"


def lingua_language(text: str, allowed: list[str]) -> Optional[str]:
    """Try Lingua v2 API; return None when unavailable or unsupported."""
    try:
        from lingua import IsoCode639_1, LanguageDetectorBuilder  # type: ignore

        iso_codes = []
        for code in allowed:
            member = getattr(IsoCode639_1, code.upper(), None)
            if member is not None:
                iso_codes.append(member)
        if not iso_codes:
            return None
        detector = LanguageDetectorBuilder.from_iso_codes_639_1(*iso_codes).build()
        detected = detector.detect_language_of(text)
        if detected is None:
            return None
        return str(detected.iso_code_639_1.name).lower()
    except Exception:
        return None


def detect_language(text: str, allowed: list[str], cfg: Dict[str, Any]) -> Tuple[str, str]:
    """Return (iso_code, method_used)."""
    mode = str(cfg.get("language", {}).get("detector", "auto"))
    if mode in ("auto", "lingua"):
        result = lingua_language(text, allowed)
        if result:
            return result, "lingua"
    return heuristic_language(text), "script-heuristic"
