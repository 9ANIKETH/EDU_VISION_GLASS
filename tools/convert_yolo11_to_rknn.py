#!/usr/bin/env python3
"""Convert YOLO11n PT -> ONNX -> RKNN INT8 on an x86 PC with rknn-toolkit2.

The RKNN calls mirror the official rknn_model_zoo yolo11 convert.py (repo main,
checked 2026-11): RKNN(verbose=False), rknn.config(mean_values, std_values,
target_platform), rknn.load_onnx, rknn.build(do_quantization, dataset),
rknn.export_rknn, rknn.release.

IMPORTANT: this tool cannot verify your installed toolkit version. Read
docs/RKNN_CONVERSION.md first and adjust if your installed API differs.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def export_onnx(weights: Path, imgsz: int, out_path: Path) -> Path:
    """Export with Ultralytics' documented YOLO.export(format='onnx') API."""
    from ultralytics import YOLO  # type: ignore

    model = YOLO(str(weights))
    model.export(format="onnx", imgsz=imgsz)
    produced = weights.with_suffix(".onnx")
    if not produced.exists():
        # Some Ultralytics versions place the file beside the weights with a
        # different casing/suffix. Search narrowly before giving up.
        candidates = sorted(weights.parent.glob(f"{weights.stem}*.onnx"))
        if not candidates:
            raise FileNotFoundError(f"ONNX export did not produce {produced}")
        produced = candidates[-1]
    if out_path.resolve() != produced.resolve():
        out_path.write_bytes(produced.read_bytes())
    return out_path


def convert_to_rknn(onnx: Path, platform: str, dtype: str, dataset: Path | None, output: Path) -> None:
    from rknn.api import RKNN  # type: ignore

    do_quant = dtype in {"i8", "u8"}
    if do_quant and (dataset is None or not dataset.is_file()):
        raise FileNotFoundError(f"Quantisation needs a dataset list file: {dataset}")

    rknn = RKNN(verbose=False)
    print("--> Config model")
    ret = rknn.config(mean_values=[[0, 0, 0]], std_values=[[255, 255, 255]], target_platform=platform)
    if ret != 0:
        raise RuntimeError(f"rknn.config failed: {ret}")

    print("--> Loading ONNX")
    ret = rknn.load_onnx(model=str(onnx))
    if ret != 0:
        raise RuntimeError(f"rknn.load_onnx failed: {ret}")

    print("--> Building RKNN")
    ret = rknn.build(do_quantization=do_quant, dataset=str(dataset) if do_quant else None)
    if ret != 0:
        raise RuntimeError(f"rknn.build failed: {ret}")

    print("--> Exporting RKNN")
    ret = rknn.export_rknn(str(output))
    if ret != 0:
        raise RuntimeError(f"rknn.export_rknn failed: {ret}")
    rknn.release()
    print(f"Saved {output}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", default="yolo11n.pt")
    parser.add_argument("--onnx", default="models/yolo11n.onnx")
    parser.add_argument("--output", default="models/yolo11n.rknn")
    parser.add_argument("--dataset", default="models/calibration/calibration.txt")
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--platform", default="rk3566")
    parser.add_argument("--dtype", choices=["i8", "u8", "fp"], default="i8")
    parser.add_argument("--skip-export", action="store_true", help="Use an existing ONNX (e.g. Rockchip-optimised export)")
    parser.add_argument("--fallback-yolov8", action="store_true", help="If YOLO11 export fails, retry with yolov8n.pt")
    args = parser.parse_args()

    onnx = Path(args.onnx)
    output = Path(args.output)
    dataset = Path(args.dataset) if args.dtype in {"i8", "u8"} else None

    if not args.skip_export:
        weights = Path(args.weights)
        print(f"--> Exporting {weights} to ONNX")
        try:
            onnx = export_onnx(weights, args.imgsz, onnx)
        except Exception as exc:
            print(f"YOLO11 export failed: {exc}", file=sys.stderr)
            if not args.fallback_yolov8:
                print("Re-run with --fallback-yolov8 to try yolov8n.pt. See docs/RKNN_CONVERSION.md.", file=sys.stderr)
                return 1
            print("Falling back to yolov8n.pt (documented fallback).", file=sys.stderr)
            onnx = export_onnx(Path("yolov8n.pt"), args.imgsz, onnx)
    elif not onnx.is_file():
        print(f"ERROR: --skip-export set but {onnx} does not exist")
        return 2

    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        convert_to_rknn(onnx, args.platform, args.dtype, dataset, output)
    except ImportError as exc:
        print(f"ERROR: rknn-toolkit2 not importable on this PC: {exc}", file=sys.stderr)
        print("Install it inside the PC-side Python environment recommended by Rockchip docs.", file=sys.stderr)
        return 3
    except Exception as exc:
        print(f"ERROR: RKNN conversion failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
