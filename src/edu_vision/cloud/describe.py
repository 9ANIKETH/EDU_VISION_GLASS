"""Online 'describe' with hard timeout and offline fallback.

The HTTP contract is intentionally minimal and documented here: POST JSON
{"image": "<base64 jpeg>", "language": "<iso639-1>"} to the configured endpoint;
expect {"description": "..."} or {"text": "..."} or {"caption": "..."}.
You must supply a compatible endpoint; no third-party API is assumed.

Security: HTTPS only by default, no redirects, bounded response, allowlisted
environment variable names for the API key, and no raw exception text in output.
"""

from __future__ import annotations

import base64
import json
import os
import re
from dataclasses import dataclass
from typing import Any, Dict, Tuple

from ..sos.http_client import request_bytes, safe_error

MAX_DESCRIPTION_CHARS = 1200
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass
class DescribeResult:
    text: str
    online: bool
    detail: str = ""


def _clean_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return _CONTROL_RE.sub(" ", value).strip()[:MAX_DESCRIPTION_CHARS]


def describe_scene(frame: Any, cfg: Dict[str, Any], lang: str, log: Any) -> DescribeResult:
    offline = _clean_text(cfg["describe"].get("offline_message", ""))
    dcfg = cfg.get("describe", {})
    endpoint = str(dcfg.get("endpoint", "") or "").strip()
    if not dcfg.get("enabled", True) or not endpoint:
        return DescribeResult(offline, False, "no endpoint configured")

    try:
        import cv2  # type: ignore

        ok, encoded = cv2.imencode(".jpg", frame)
        if not ok:
            return DescribeResult(offline, False, "jpeg encoding failed")
    except Exception as exc:
        return DescribeResult(offline, False, f"jpeg encoding error: {safe_error(exc)}")

    payload = json.dumps(
        {"image": base64.b64encode(encoded.tobytes()).decode("ascii"), "language": lang}
    ).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    key_env = str(dcfg.get("api_key_env") or "").strip()
    allowed_env = [str(name) for name in (dcfg.get("allowed_api_key_env") or ["EDUVISION_DESCRIBE_API_KEY"])]
    if key_env:
        if key_env in allowed_env:
            secret = os.environ.get(key_env, "")
            if secret:
                headers["Authorization"] = f"Bearer {secret}"
        elif log:
            log.warning("Describe API key variable %s is not allowlisted; header omitted", key_env[:60])

    raw, error = request_bytes(
        endpoint,
        method="POST",
        headers=headers,
        body=payload,
        timeout_s=float(dcfg.get("timeout_s", 8) or 8),
        allow_insecure_http=bool(dcfg.get("allow_insecure_http", False)),
        allow_private=bool(dcfg.get("allow_private_endpoints", False)),
    )
    if error:
        if log:
            log.warning("Online describe failed, using offline fallback: %s", error)
        return DescribeResult(offline, False, error)
    try:
        data = json.loads(raw.decode("utf-8", errors="replace"))
    except (UnicodeError, ValueError):
        return DescribeResult(offline, False, "invalid JSON response")
    if not isinstance(data, dict):
        return DescribeResult(offline, False, "unexpected response shape")
    text = _clean_text(data.get("description") or data.get("text") or data.get("caption") or "")
    if not text:
        return DescribeResult(offline, False, "empty description in response")
    return DescribeResult(text, True, "online")
