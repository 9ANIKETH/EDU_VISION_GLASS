"""Rotating log setup; safe when /var/log is not writable (dev mode)."""

from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Dict

LOGGER_NAME = "eduvision"


def setup_logging(cfg: Dict[str, Any], *, force_stdout: bool = False) -> logging.Logger:
    level_name = str(cfg.get("logging", {}).get("level", "INFO")).upper()
    level = getattr(logging, level_name, logging.INFO)
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level)
    logger.handlers.clear()
    logger.propagate = False

    fmt = logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    stream = logging.StreamHandler(sys.stdout)
    stream.setFormatter(fmt)
    logger.addHandler(stream)

    if not force_stdout:
        try:
            log_name = str(cfg.get("logging", {}).get("file", "eduvision.log"))
            if not log_name or Path(log_name).name != log_name or log_name in (".", ".."):
                raise ValueError("logging.file must be a plain filename")
            log_dir = Path(cfg.get("logging", {}).get("dir", "/var/log/eduvision")).resolve()
            log_file = log_dir / log_name
            if log_file.is_symlink() or log_file.resolve().parent != log_dir:
                raise ValueError("logging.file must stay inside logging.dir")
            # Logs can contain OCR text and SOS metadata: keep them private.
            log_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            try:
                os.chmod(log_dir, 0o700)
            except OSError:
                pass
            handler = RotatingFileHandler(
                log_file,
                maxBytes=int(cfg.get("logging", {}).get("max_bytes", 1_048_576)),
                backupCount=int(cfg.get("logging", {}).get("backup_count", 5)),
                encoding="utf-8",
            )
            try:
                os.chmod(log_file, 0o600)
            except OSError:
                pass
            handler.setFormatter(fmt)
            logger.addHandler(handler)
        except (OSError, ValueError) as exc:  # read-only path or unsafe config
            logger.debug("File logging unavailable: %s", exc)

    return logger


def get_logger() -> logging.Logger:
    return logging.getLogger(LOGGER_NAME)
