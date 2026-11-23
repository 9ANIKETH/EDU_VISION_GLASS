"""Optional offline translation via Argos Translate."""

from __future__ import annotations

from typing import Any, Dict, Optional


def translate_text(text: str, source: str, target: str, cfg: Dict[str, Any], log: Optional[Any] = None) -> str:
    """Translate when source != target and a package is installed; else return text."""
    if not text or source == target or source == "und":
        return text
    if not cfg.get("language", {}).get("argos", {}).get("enabled", True):
        return text
    try:
        import argostranslate.translate  # type: ignore

        return str(argostranslate.translate.translate(text, source, target))
    except Exception as exc:
        if log:
            log.warning("Translation %s->%s unavailable: %s", source, target, exc)
        return text
