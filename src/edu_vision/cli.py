"""Command line entry point."""

from __future__ import annotations

import argparse
import importlib.util
import os
import re
import shutil
import sys
from typing import Any, Dict, Optional

from . import __version__
from .config import load_config, validate_config
from .env import load_env
from .hal import create_backend, detect_backend_name
from .logging_setup import setup_logging


def _check_module(name: str) -> str:
    return "OK" if importlib.util.find_spec(name) else "MISSING"


def _check_command(name: str) -> str:
    return "OK" if shutil.which(name) else "MISSING"


def command_doctor(cfg: Dict[str, Any], args: argparse.Namespace) -> int:
    log = setup_logging(cfg, force_stdout=True)
    print(f"Eduvision Glass {__version__}")
    print(f"Detected backend: {detect_backend_name(cfg)}")
    problems = validate_config(cfg)
    print(f"Config problems: {len(problems)}")
    for problem in problems:
        print(f"  - {problem}")

    backend = create_backend(cfg, log)
    info = backend.board_info()
    print(f"Board: {info.name} [{info.backend}] {info.detail}")
    print(f"Camera HAL: {backend.camera().name}")
    print(f"GPIO HAL:   {backend.gpio().name}")
    print(f"Audio HAL:  {backend.audio().name}")
    print(f"NPU HAL:    {backend.npu().name} — {backend.npu().info()}")

    print("\nOptional dependencies (MISSING is not fatal until that feature is used):")
    for module in ("cv2", "numpy", "picamera2", "gpiozero", "rknnlite", "onnxruntime", "ncnn", "argostranslate", "lingua", "transformers", "torch", "yaml"):
        print(f"  python {module:<18} {_check_module(module)}")
    for command_name in ("tesseract", "aplay", "espeak-ng", "gpioget", "gpioset", "piper"):
        print(f"  cmd    {command_name:<18} {_check_command(command_name)}")

    if args.camera_test:
        print("\nOpening camera for one frame...")
        backend.camera().open()
        frame = backend.camera().read()
        if frame is None:
            print("  No frame returned. Check camera cable, /dev/video0, and libcamera.")
        else:
            shape = getattr(frame, "shape", "unknown")
            print(f"  Frame OK: shape={shape}, dtype={getattr(frame, 'dtype', 'unknown')}")
        backend.camera().close()

    backend.close()
    return 0 if not problems else 1


def _app(cfg: Dict[str, Any]):
    from .app import EduVisionApp

    return EduVisionApp(cfg, None)


def command_object(cfg: Dict[str, Any], args: argparse.Namespace) -> int:
    import json

    app = _app(cfg)
    try:
        print(json.dumps(app.run_object(), indent=2, ensure_ascii=False))
    finally:
        app.close()
    return 0


def command_text(cfg: Dict[str, Any], args: argparse.Namespace) -> int:
    import json

    app = _app(cfg)
    try:
        print(json.dumps(app.run_text(), indent=2, ensure_ascii=False))
    finally:
        app.close()
    return 0


def command_describe(cfg: Dict[str, Any], args: argparse.Namespace) -> int:
    import json

    app = _app(cfg)
    try:
        print(json.dumps(app.run_describe(), indent=2, ensure_ascii=False))
    finally:
        app.close()
    return 0


def command_language(cfg: Dict[str, Any], args: argparse.Namespace) -> int:
    import json

    from .language import enumerate_packs

    log = setup_logging(cfg, force_stdout=True)
    packs = enumerate_packs(cfg, log)
    if args.list:
        print(json.dumps([{"code": p.code, "name": p.name, "source": p.source} for p in packs], indent=2, ensure_ascii=False))
        return 0
    app = _app(cfg)
    try:
        if args.set:
            app.language = args.set
            cfg["language"]["output_language"] = args.set
            result = app.report_language()
        else:
            result = app.cycle_language()
        print(json.dumps(result, indent=2, ensure_ascii=False))
    finally:
        app.close()
    return 0


def command_serve(cfg: Dict[str, Any], args: argparse.Namespace) -> int:
    # The service needs the rotating file handler; other CLI commands use stdout.
    setup_logging(cfg)
    app = _app(cfg)
    app.serve()
    return 0


def _redact_sos_result(data: Dict[str, Any]) -> Dict[str, Any]:
    """Hide phone numbers and coordinates unless the operator asked for PII."""
    from .sos.transport import mask_phone

    data = dict(data)
    for recipient in data.get("recipients") or []:
        if isinstance(recipient, dict) and "phone" in recipient:
            recipient["phone"] = mask_phone(str(recipient["phone"]))
    for attempt in data.get("attempts") or []:
        contact = attempt.get("contact") if isinstance(attempt, dict) else None
        if isinstance(contact, dict) and "phone" in contact:
            contact["phone"] = mask_phone(str(contact["phone"]))
    if isinstance(data.get("message"), str):
        data["message"] = re.sub(r"-?\d{1,3}\.\d{3,}", "<location redacted>", data["message"])
    if isinstance(data.get("location"), dict):
        data["location"] = {
            "available": data["location"].get("available"),
            "source": data["location"].get("source"),
            "detail": "redacted",
        }
    return data


def command_sos(cfg: Dict[str, Any], args: argparse.Namespace) -> int:
    import json

    from .language import phrase
    from .sos import SOSController

    log = setup_logging(cfg, force_stdout=True)
    lang = str(cfg.get("language", {}).get("output_language", "en"))

    def say(key: str, **kwargs: Any) -> bool:
        # CLI is a test surface: print the exact phrase a blind user would hear.
        print(f"VOICE: {phrase(key, lang, **kwargs)}")
        return True

    controller = SOSController(cfg, log, say=say)
    if args.dry_run:
        result = controller.dry_run()
    elif args.cancel:
        result = controller.cancel() or controller.result
    else:
        result = controller.trigger(skip_confirm=args.confirm)
        if controller.confirming:
            print(f"Waiting {controller.confirm_s:.0f}s. Press Ctrl+C to cancel.")
            try:
                while controller.confirming:
                    controller.sleep(0.2)
                    result = controller.tick() or result
            except KeyboardInterrupt:
                result = controller.cancel() or result
        if getattr(args, "with_call", False) and controller.has_pending_call:
            print("Confirming the pending voice call (second deliberate action).")
            result = controller.confirm_call()

    data = result.as_dict()
    if not getattr(args, "show_pii", False):
        data = _redact_sos_result(data)
    print(json.dumps(data, indent=2, ensure_ascii=False))
    return 0 if result.state in {
        "idle", "cancelled", "sent", "awaiting_call", "disabled", "not_configured"
    } else 1


def _voice_printer(cfg: Dict[str, Any]) -> Any:
    """CLI feedback: print the exact phrase a blind user would hear."""
    from .language import phrase

    lang = str(cfg.get("language", {}).get("output_language", "en"))

    def say(key: str, **kwargs: Any) -> bool:
        print(f"VOICE: {phrase(key, lang, **kwargs)}")
        return True

    return say


def command_nav(cfg: Dict[str, Any], args: argparse.Namespace) -> int:
    import json

    from .navigation import NavigationGuide

    if (args.go or args.update) and not cfg.get("navigation", {}).get("enabled", False):
        print(
            "navigation.enabled is false. Set it to true only after verifying your "
            "location source; saving/listing waypoints is still allowed.",
            file=sys.stderr,
        )
        return 2
    log = setup_logging(cfg, force_stdout=True)
    guide = NavigationGuide(cfg, log, say=_voice_printer(cfg))

    if args.list:
        print(json.dumps(guide.list_waypoints(), indent=2, ensure_ascii=False))
        return 0
    if args.save and (args.lat is None or args.lon is None):
        print("--save needs both --lat and --lon", file=sys.stderr)
        return 2
    if args.save:
        result = guide.save(args.save, args.lat, args.lon, args.note or "")
    elif args.save_current:
        result = guide.save_current(args.save_current)
    elif args.remove:
        result = guide.remove(args.remove)
    elif args.go:
        result = guide.go(args.go)
    elif args.where:
        result = guide.where()
    elif args.update:
        result = guide.update() or guide.where()
    else:
        result = None
    if result is None:
        print(json.dumps({"state": "idle", "detail": "nothing to do"}, indent=2))
        return 0
    print(json.dumps(result.as_dict(), indent=2, ensure_ascii=False))
    return 0


def command_memory(cfg: Dict[str, Any], args: argparse.Namespace) -> int:
    import json

    from .language import phrase
    from .memory import MemoryRAG, MemoryStore

    log = setup_logging(cfg, force_stdout=True)
    store = MemoryStore(cfg, log)
    lang = str(cfg.get("language", {}).get("output_language", "en"))

    if args.stats:
        print(json.dumps(store.stats(), indent=2, ensure_ascii=False))
    elif args.recent is not None:
        print(json.dumps([h.as_dict() for h in store.recent(args.recent)], indent=2, ensure_ascii=False))
    elif args.search is not None:
        print(json.dumps([h.as_dict() for h in store.search(args.search)], indent=2, ensure_ascii=False))
    elif args.add_note is not None:
        saved = store.add("note", args.add_note, lang=lang)
        print(f"VOICE: {phrase('memory_saved' if saved else 'memory_disabled', lang)}")
        print(json.dumps({"saved": saved}, indent=2))
    elif args.answer is not None:
        rag = MemoryRAG(store, cfg, log)
        result = rag.answer(args.answer, lang=lang, phrase_fn=phrase)
        print(f"VOICE: {result.answer}")
        print(json.dumps(result.as_dict(), indent=2, ensure_ascii=False))
    elif args.export:
        print(json.dumps({"exported": store.export_json(args.export), "path": args.export}, indent=2))
    elif args.clear:
        if not args.yes:
            print("Refusing to clear memory without --yes", file=sys.stderr)
            return 2
        cleared = store.clear(confirm=True)
        print(f"VOICE: {phrase('memory_cleared' if cleared else 'memory_disabled', lang)}")
        print(json.dumps({"cleared": cleared}, indent=2))
    else:
        print(json.dumps(store.stats(), indent=2, ensure_ascii=False))
    store.close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="edu_vision", description="Eduvision Glass wearable assistant")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("-c", "--config", help="Path to a JSON config override file")
    parser.add_argument("--no-env", action="store_true", help="Ignore EDUVISION_* config overrides from the environment")
    parser.add_argument("--env-file", metavar="PATH", help="Load this .env file instead of the default .env")
    parser.add_argument("--dotenv-override", action="store_true", help="Let .env values replace already-exported EDUVISION_* variables")
    parser.add_argument("--no-dotenv", action="store_true", help="Do not read any .env file (exported variables still apply)")
    sub = parser.add_subparsers(dest="command", required=True)

    doctor = sub.add_parser("doctor", help="Inspect hardware detection and dependencies")
    doctor.add_argument("--camera-test", action="store_true", help="Try to capture one frame")
    doctor.set_defaults(func=command_doctor)

    sub.add_parser("object", help="Capture a frame and name detected objects").set_defaults(func=command_object)
    sub.add_parser("text", help="Capture a frame and read/translate text").set_defaults(func=command_text)
    sub.add_parser("describe", help="Online scene description with offline fallback").set_defaults(func=command_describe)

    language = sub.add_parser("language", help="Cycle or inspect output languages")
    language.add_argument("--list", action="store_true", help="List detected language packs")
    language.add_argument("--set", metavar="CODE", help="Set output language code")
    language.set_defaults(func=command_language)

    sub.add_parser("serve", help="Run the button-driven service loop").set_defaults(func=command_serve)

    sos = sub.add_parser("sos", help="Emergency SOS (disabled until configured)")
    sos.add_argument("--dry-run", action="store_true", help="Show the plan; no network access, no call")
    sos.add_argument("--confirm", action="store_true", help="Skip the cancel countdown (CLI use only)")
    sos.add_argument("--with-call", action="store_true", help="Also confirm the pending call in this run (supervised test only)")
    sos.add_argument("--cancel", action="store_true", help="Cancel a pending countdown in this process")
    sos.add_argument("--show-pii", action="store_true", help="Show full numbers/locations (operator review only)")
    sos.set_defaults(func=command_sos)

    nav = sub.add_parser("nav", help="Waypoint guidance (bearing + distance, no street routing)")
    nav_group = nav.add_mutually_exclusive_group()
    nav_group.add_argument("--list", action="store_true", help="List saved waypoints")
    nav_group.add_argument("--save", metavar="NAME", help="Save a waypoint (needs --lat and --lon)")
    nav_group.add_argument("--save-current", metavar="NAME", help="Save current location as a waypoint")
    nav_group.add_argument("--remove", metavar="NAME", help="Delete a waypoint")
    nav_group.add_argument("--go", metavar="NAME", help="Start guidance to a saved waypoint")
    nav_group.add_argument("--where", action="store_true", help="Speak the current approximate location")
    nav_group.add_argument("--update", action="store_true", help="Speak the next guidance instruction")
    nav.add_argument("--lat", type=float)
    nav.add_argument("--lon", type=float)
    nav.add_argument("--note", default="")
    nav.set_defaults(func=command_nav)

    memory_cmd = sub.add_parser("memory", help="Opt-in local memory and grounded retrieval")
    memory_group = memory_cmd.add_mutually_exclusive_group()
    memory_group.add_argument("--stats", action="store_true")
    memory_group.add_argument("--recent", type=int, metavar="N")
    memory_group.add_argument("--search", metavar="TEXT")
    memory_group.add_argument("--add-note", metavar="TEXT")
    memory_group.add_argument("--answer", metavar="QUERY", help="Retrieve memories and answer from them")
    memory_group.add_argument("--export", metavar="PATH")
    memory_group.add_argument("--clear", action="store_true")
    memory_cmd.add_argument("--yes", action="store_true", help="Required with --clear")
    memory_cmd.set_defaults(func=command_memory)

    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    # Bootstrap .env before config/secret consumers read os.environ.
    if args.no_dotenv:
        os.environ["EDUVISION_DISABLE_DOTENV"] = "1"
    if args.env_file:
        load_env(args.env_file, override=args.dotenv_override, reload=True)
    elif not args.no_dotenv:
        load_env(override=args.dotenv_override)

    cfg = load_config(args.config, use_env=not args.no_env)
    problems = validate_config(cfg)
    if problems and args.func is not command_doctor:
        print("Configuration problems:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 2
    return int(args.func(cfg, args))


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
