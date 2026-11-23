"""Configuration loading with environment overrides.

No package versions or hardware APIs are assumed here. JSON is used so the
config is parseable with the Python standard library on a fresh Debian image.
"""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

from .env import load_env
from .sos.http_client import validate_endpoint

def _default_config_path() -> Path:
    """Repo path for editable installs; packaged copy for wheel installs."""
    repo_path = Path(__file__).resolve().parents[2] / "config" / "default.json"
    if repo_path.is_file():
        return repo_path
    return Path(__file__).with_name("default.json")


DEFAULT_CONFIG_PATH = _default_config_path()

# Environment variable -> dotted config path. Values are coerced using the
# type of the default value where possible.
ENV_OVERRIDES = {
    "EDUVISION_BOARD_BACKEND": "board.backend",
    "EDUVISION_CAMERA_DEVICE": "camera.device",
    "EDUVISION_INFERENCE_BACKEND": "inference.backend",
    "EDUVISION_LOG_LEVEL": "logging.level",
    "EDUVISION_LOG_DIR": "logging.dir",
    "EDUVISION_DATA_DIR": "paths.data_dir",
    "EDUVISION_BUTTON_PIN": "gpio.button_pin",
    "EDUVISION_VIBRATION_PIN": "gpio.vibration_pin",
    "EDUVISION_DESCRIBE_ENDPOINT": "describe.endpoint",
    "EDUVISION_OUTPUT_LANGUAGE": "language.output_language",
}


def deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively merge ``override`` into a copy of ``base``."""
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def get_path(cfg: Dict[str, Any], dotted: str, default: Any = None) -> Any:
    node: Any = cfg
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return node


def set_path(cfg: Dict[str, Any], dotted: str, value: Any) -> None:
    parts = dotted.split(".")
    node = cfg
    for part in parts[:-1]:
        nxt = node.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            node[part] = nxt
        node = nxt
    node[parts[-1]] = value


def _coerce(raw: str, example: Any) -> Any:
    if isinstance(example, bool):
        return raw.strip().lower() in {"1", "true", "yes", "on"}
    if isinstance(example, int):
        return int(raw)
    if isinstance(example, float):
        return float(raw)
    if isinstance(example, list):
        return [part.strip() for part in raw.split(",") if part.strip()]
    return raw


def load_config(
    path: Optional[os.PathLike | str] = None,
    overrides: Optional[Dict[str, Any]] = None,
    use_env: bool = True,
) -> Dict[str, Any]:
    """Load default JSON, optional user JSON, then environment overrides.

    A local ``.env`` is folded into the process environment first (idempotent),
    so programmatic callers get the same values as the CLI. Existing exported
    variables still win unless the CLI was given ``--dotenv-override``.
    """
    if use_env:
        load_env()
    cfg = json.loads(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))
    cfg.pop("_comment", None)

    candidate = Path(path) if path else None
    if candidate is None:
        env_path = os.environ.get("EDUVISION_CONFIG", "").strip()
        candidate = Path(env_path) if env_path else None
    if candidate and candidate.is_file():
        user_cfg = json.loads(candidate.read_text(encoding="utf-8"))
        cfg = deep_merge(cfg, user_cfg)

    if overrides:
        cfg = deep_merge(cfg, overrides)

    if use_env:
        for env_name, dotted in ENV_OVERRIDES.items():
            if env_name in os.environ:
                example = get_path(cfg, dotted)
                set_path(cfg, dotted, _coerce(os.environ[env_name], example))

    return cfg


def validate_config(cfg: Dict[str, Any]) -> list[str]:
    """Return human-readable configuration problems (empty = OK)."""
    problems: list[str] = []

    def number(dotted: str, default: Any = None) -> Any:
        value = get_path(cfg, dotted, default)
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    backend = get_path(cfg, "board.backend")
    if backend not in {"auto", "pi5", "pizero", "radxa", "sim"}:
        problems.append(f"board.backend={backend!r} is not one of auto/pi5/pizero/radxa/sim")
    inference = get_path(cfg, "inference.backend")
    if inference not in {"auto", "rknn", "ncnn", "onnxruntime", "none"}:
        problems.append(f"inference.backend={inference!r} is not one of auto/rknn/ncnn/onnxruntime/none")
    if not isinstance(get_path(cfg, "inference.imgsz"), int) or get_path(cfg, "inference.imgsz", 0) < 64:
        problems.append("inference.imgsz must be an integer >= 64")
    conf = number("inference.conf")
    if conf is None or not 0 < conf <= 1:
        problems.append("inference.conf must be in (0, 1]")
    if not get_path(cfg, "gpio.button_pin") and not get_path(cfg, "gpio.radxa_button_line"):
        problems.append("no button pin configured (set gpio.button_pin or gpio.radxa_button_line)")
    if get_path(cfg, "gpio.vibration_enabled") and not get_path(cfg, "gpio.vibration_pin"):
        problems.append("vibration enabled but no vibration pin configured")

    warning_cm = number("safety.tof.warning_distance_cm")
    critical_cm = number("safety.tof.critical_distance_cm")
    if warning_cm is None or critical_cm is None or warning_cm <= 0 or critical_cm <= 0:
        problems.append("ToF warning_distance_cm and critical_distance_cm must be positive numbers")
    elif warning_cm <= critical_cm:
        problems.append("ToF warning_distance_cm must be greater than critical_distance_cm")
    watchdog = number("safety.tof.watchdog_timeout_s")
    if watchdog is None or watchdog <= 0:
        problems.append("safety.tof.watchdog_timeout_s must be > 0")
    warning_c = number("safety.thermal.warning_c")
    throttle_c = number("safety.thermal.throttle_c")
    if warning_c is None or throttle_c is None or throttle_c < warning_c:
        problems.append("safety.thermal.throttle_c must be >= warning_c")

    log_name = str(get_path(cfg, "logging.file", "eduvision.log"))
    if not log_name or Path(log_name).name != log_name or log_name in (".", ".."):
        problems.append("logging.file must be a plain filename (no path separators)")

    for dotted in (
        "describe.endpoint",
        "sos.hospitals.endpoint",
        "sos.location.endpoint",
        "sos.transport.endpoint",
        "memory.llm.endpoint",
    ):
        endpoint = str(get_path(cfg, dotted, "") or "")
        if not endpoint:
            continue
        section = cfg
        for part in dotted.split(".")[:-1]:
            section = section.get(part, {}) if isinstance(section, dict) else {}
        if not isinstance(section, dict):
            section = {}
        ok, error = validate_endpoint(
            endpoint,
            allow_insecure_http=bool(section.get("allow_insecure_http", False)),
            allow_private=bool(section.get("allow_private_endpoints", False)),
        )
        if not ok:
            problems.append(f"{dotted}: {error}")

    sos = cfg.get("sos", {}) or {}
    if not isinstance(sos, dict):
        problems.append("sos section must be an object")
    else:
        confirm_s = number("sos.confirm_s")
        if confirm_s is None or confirm_s <= 0:
            problems.append("sos.confirm_s must be > 0 (CLI --confirm is for supervised tests only)")
        retries = number("sos.max_retries")
        if retries is None or not 1 <= retries <= 5:
            problems.append("sos.max_retries must be between 1 and 5")
        sms_mode = str(sos.get("sms_mode", "auto")).strip().lower()
        call_mode = str(sos.get("call_mode", "manual")).strip().lower()
        if sms_mode not in {"auto", "off"}:
            problems.append("sos.sms_mode must be 'auto' or 'off'")
        if call_mode not in {"manual", "auto", "off"}:
            problems.append("sos.call_mode must be 'manual', 'auto' or 'off'")
        for key in ("sms_kinds", "call_kinds"):
            value = sos.get(key)
            if value is not None and (not isinstance(value, list) or not all(
                isinstance(item, str) for item in value
            )):
                problems.append(f"sos.{key} must be a list of strings")
        for channel in ("sms", "call"):
            section = sos.get(channel, {}) or {}
            if not isinstance(section, dict):
                problems.append(f"sos.{channel} section must be an object")
                continue
            provider = str(section.get("provider") or "").strip().lower()
            if provider not in ("", "log-only", "twilio", "http-gateway"):
                problems.append(f"sos.{channel}.provider is not a known provider")
            if provider == "http-gateway" and channel == "sms":
                problems.append("sos.sms.provider 'http-gateway' is not supported; use 'twilio'")
            if provider == "twilio":
                sid_env = str(section.get("account_sid_env") or "").strip()
                token_env = str(section.get("auth_token_env") or "").strip()
                allowed = [str(name) for name in (section.get("allowed_credential_env") or [])]
                if not sid_env or not token_env:
                    problems.append(f"sos.{channel}: Twilio requires account_sid_env and auth_token_env")
                elif sid_env not in allowed or token_env not in allowed:
                    problems.append(f"sos.{channel}: Twilio credential variables must be allowlisted")
                if not str(section.get("from_number") or "").strip():
                    problems.append(f"sos.{channel}: Twilio requires from_number (your own Twilio number)")
        if sos.get("enabled"):
            has_contacts = bool(sos.get("contacts")) or bool(sos.get("emergency_number"))
            if not has_contacts:
                problems.append("sos.enabled but no contacts or emergency_number configured")
            needs_sms = sms_mode != "off" and bool(
                {str(c).lower() for c in (sos.get("sms_kinds") or ["hospital"])}
                & {str((x or {}).get("kind") or "family").lower() for x in (sos.get("contacts") or []) if isinstance(x, dict)}
            )
            needs_call = call_mode != "off" and bool(
                {str(c).lower() for c in (sos.get("call_kinds") or ["family", "emergency"])}
                & ({str((x or {}).get("kind") or "family").lower() for x in (sos.get("contacts") or []) if isinstance(x, dict)} | ({"emergency"} if sos.get("emergency_number") else set()))
            )
            if needs_sms and str(get_path(cfg, "sos.sms.provider", "log-only")) != "twilio":
                problems.append("sos.enabled with SMS recipients but sos.sms.provider is not 'twilio'")
            call_provider = str(get_path(cfg, "sos.call.provider", "") or "").strip().lower()
            legacy = str(get_path(cfg, "sos.transport.endpoint", "") or "").strip()
            if call_provider not in ("twilio", "http-gateway") and not legacy:
                problems.append("sos.enabled but no transport endpoint is configured (set sos.call.provider or sos.transport.endpoint)")
    return problems
