#!/usr/bin/env python3
"""Build the one-path-per-line dataset file expected by RKNN quantisation.

Usage:
    python3 tools/prepare_calibration.py \
        --images-dir models/calibration/images \
        --out models/calibration/calibration.txt
"""

from __future__ import annotations

import argparse
from pathlib import Path

EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images-dir", default="models/calibration/images")
    parser.add_argument("--out", default="models/calibration/calibration.txt")
    parser.add_argument("--max", type=int, default=0, help="0 = use all images")
    args = parser.parse_args()

    image_dir = Path(args.images_dir)
    if not image_dir.is_dir():
        print(f"ERROR: calibration image folder not found: {image_dir}")
        print("Create it and copy ~100-300 representative photos of people/objects/text.")
        return 2

    images = sorted(p for p in image_dir.rglob("*") if p.suffix.lower() in EXTENSIONS)
    if not images:
        print(f"ERROR: no images found under {image_dir}")
        return 2
    if args.max > 0:
        images = images[: args.max]

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(str(p.resolve()) for p in images) + "\n", encoding="utf-8")
    print(f"Wrote {len(images)} calibration paths to {out_path}")
    print("First 3 paths:")
    for path in images[:3]:
        print(f"  {path.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
