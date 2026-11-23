"""Dependency-free ``.env`` loading for Eduvision Glass.

Design rules:
  * Only ``EDUVISION_*`` keys are imported. Generic variables such as
    ``PYTHONPATH`` are deliberately left to the shell/systemd.
  * Variables already present in the process environment win by default, so
    systemd ``EnvironmentFile`` or exported CI secrets are never replaced
    silently. Use ``override=True`` for the opposite behaviour.
  * Values are never printed. Warnings name keys/lines only, never secrets.

The loader is idempotent: once a file has been considered, later calls are
no-ops unless ``reload=True`` is passed.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Dict, Optional

_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_INLINE_COMMENT_RE = re.compile(r"\s+#.*$")
_MAX_BYTES = 64 * 1024
_DISABLE_VALUES = {"1", "true", "yes", "on"}

_ENV_LOADED = False
_LAST_PATH: Optional[Path] = None


def _warn(message: str) -> None:
    print(f"eduvision .env: {message}", file=sys.stderr)


def _reset_state() -> None:
    """Internal helper used by tests to re-run discovery in one process."""
    global _ENV_LOADED, _LAST_PATH
    _ENV_LOADED = False
    _LAST_PATH = None


def _is_disabled() -> bool:
    return os.environ.get("EDUVISION_DISABLE_DOTENV", "").strip().lower() in _DISABLE_VALUES


def default_env_path() -> Path:
    """Return the .env path to try when the caller did not give one."""
    override = os.environ.get("EDUVISION_ENV_FILE", "").strip()
    if override:
        return Path(override).expanduser()

    cwd_candidate = Path.cwd() / ".env"
    if cwd_candidate.is_file():
        return cwd_candidate

    repo_candidate = Path(__file__).resolve().parents[2] / ".env"
    if repo_candidate.is_file():
        return repo_candidate

    return cwd_candidate


def _unquote(raw: str) -> str:
    value = raw.strip()
    if value.startswith(("'", '"')):
        quote = value[0]
        index = 1
        while index < len(value):
            if value[index] == quote:
                if quote == '"' and value[index - 1] == "\\":
                    index += 1
                    continue
                body = value[1:index]
                if quote == "'":
                    return body
                return (
                    body.replace("\\n", "\n")
                    .replace("\\t", "\t")
                    .replace('\\"', '"')
                    .replace("\\\\", "\\")
                )
            index += 1
        # No closing quote: keep the literal and let the caller see it.
    return _INLINE_COMMENT_RE.sub("", value).strip()


def parse_env_text(text: str, *, allowed_prefix: str = "EDUVISION_") -> Dict[str, str]:
    """Parse a small, predictable dotenv subset. Never emits values."""
    values: Dict[str, str] = {}
    for lineno, line in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("export "):
            stripped = stripped[7:].strip()
        if "=" not in stripped:
            _warn(f"line {lineno}: ignoring malformed entry (no '=')")
            continue
        key, raw = stripped.split("=", 1)
        key = key.strip()
        if not _KEY_RE.match(key):
            _warn(f"line {lineno}: ignoring invalid key {key!r}")
            continue
        if not key.startswith(allowed_prefix):
            _warn(f"line {lineno}: ignoring {key} (only {allowed_prefix}* keys are loaded)")
            continue
        values[key] = _unquote(raw)
    return values


def load_env(
    path: Optional[os.PathLike | str] = None,
    *,
    override: bool = False,
    reload: bool = False,
) -> Optional[Path]:
    """Load a .env file into ``os.environ``; return the path actually used.

    ``override=True`` lets file values replace already-exported variables.
    ``reload=True`` bypasses the idempotence guard (used by CLI flags/tests).
    Missing, unreadable or oversized files are warnings, not fatal errors.
    """
    global _ENV_LOADED, _LAST_PATH

    if _ENV_LOADED and not reload:
        return _LAST_PATH

    if _is_disabled():
        _ENV_LOADED = True
        _LAST_PATH = None
        return None

    target = Path(path).expanduser() if path is not None else default_env_path()
    if not target.is_file():
        _ENV_LOADED = True
        _LAST_PATH = None
        return None

    try:
        if target.stat().st_size > _MAX_BYTES:
            _warn(f"{target} exceeds {_MAX_BYTES} bytes; refusing to load it")
            _ENV_LOADED = True
            _LAST_PATH = None
            return None
        text = target.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        _warn(f"could not read {target}: {exc}")
        _ENV_LOADED = True
        _LAST_PATH = None
        return None

    for key, value in parse_env_text(text).items():
        if override or key not in os.environ:
            os.environ[key] = value

    _ENV_LOADED = True
    _LAST_PATH = target
    return target
