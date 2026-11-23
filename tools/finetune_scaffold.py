#!/usr/bin/env python3
"""Create/verify dataset folders for optional fine-tuning. Does NOT train.

Usage:
    python3 tools/finetune_scaffold.py --name currency
    python3 tools/finetune_scaffold.py --name currency --check
"""

from __future__ import annotations

import argparse
from pathlib import Path

SPLITS = ("train", "val", "test")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True, help="Dataset name, e.g. currency or custom_classes")
    parser.add_argument("--root", default="datasets")
    parser.add_argument("--check", action="store_true", help="Only verify; do not create folders")
    args = parser.parse_args()

    root = Path(args.root) / args.name
    paths = [root / kind / split for kind in ("images", "labels") for split in SPLITS]

    if args.check:
        missing = [str(p) for p in paths if not p.is_dir()]
        empty = [str(p) for p in paths if p.is_dir() and not any(p.iterdir())]
        print(f"Dataset: {root}")
        print(f"Missing folders: {len(missing)}")
        for path in missing:
            print(f"  MISSING {path}")
        print(f"Empty folders: {len(empty)}")
        for path in empty:
            print(f"  EMPTY   {path}")
        return 1 if missing or empty else 0

    for path in paths:
        path.mkdir(parents=True, exist_ok=True)
        (path / ".gitkeep").touch()

    data_yaml = root / "data.yaml"
    if not data_yaml.exists():
        data_yaml.write_text(
            "# Update names to match your training class order.\n"
            "path: .\n"
            "train: images/train\n"
            "val: images/val\n"
            "test: images/test\n"
            "nc: 1\n"
            "names: [currency_note]\n",
            encoding="utf-8",
        )
        print(f"Wrote template {data_yaml} (edit before training)")
    print(f"Prepared {len(paths)} folders under {root}")
    print("This tool does NOT train a model. See docs/FINETUNING.md.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
