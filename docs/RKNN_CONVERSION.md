# YOLO11n → ONNX → RKNN conversion guide (PC)

**Status/uncertainty.** The commands below are based on the official upstream
documentation read on 2026-11-22:

- `https://github.com/airockchip/rknn-toolkit2` (README; RKNN-Toolkit2 latest version listed as 2.5.0, supported Python 3.6–3.12)
- `https://github.com/airockchip/rknn_model_zoo` (README and `examples/yolo11/README.md`, `examples/yolo11/python/convert.py`)
- `https://github.com/airockchip/ultralytics_yolo11/blob/main/RKOPT_README.md`

I have **not** run these tools here. Package versions and APIs change; verify
against the docs shipped with the toolkit you install. Do not guess model
output names or tensor layouts in the field.

## Two ONNX flavours — pick the right one

1. **Rockchip-optimised ONNX (recommended for RKNN/NCNN raw-output backend).**
   The RKNN Model Zoo notes that its `yolo11n.onnx` is *not* the stock
   Ultralytics export: post-processing and DFL are removed and a score-sum
   branch is added. Our `rknn` and `ncnn` backends expect this topology.
   Export it using the `airockchip/ultralytics_yolo11` fork as described in its
   `RKOPT_README.md`, then skip the PT→ONNX step below.

2. **Stock Ultralytics ONNX.** Use `inference.backend = "onnxruntime"` on the
   Pi 5. Ultralytics runs its own postprocess; do **not** feed this into the
   RKNN/NCNN raw-output decoder.

## 1. Prepare calibration images

RKNN INT8 quantisation needs representative images (people, indoor/outdoor
scenes, signs, text at various distances). Create:

```
models/calibration/images/*.jpg      # ~100–300 images, copy into the folder
```

Then generate the dataset list (one absolute path per line, matching the
official RKNN example format):

```bash
python3 tools/prepare_calibration.py \
  --images-dir models/calibration/images \
  --out models/calibration/calibration.txt
```

Expected output:
`Wrote 147 calibration paths to models/calibration/calibration.txt`

## 2. PT → ONNX (PC, stock Ultralytics path)

```bash
python3 -m pip install ultralytics
python3 tools/convert_yolo11_to_rknn.py \
  --weights yolo11n.pt \
  --onnx models/yolo11n.onnx \
  --imgsz 640
```

If YOLO11 export fails, re-run with `--fallback-yolov8`:

```bash
python3 tools/convert_yolo11_to_rknn.py \
  --weights yolo11n.pt --fallback-yolov8 \
  --onnx models/yolov8n.onnx --output models/yolov8n.rknn
```

**YOLOv8n fallback is documented and supported by RKNN Model Zoo**
(`examples/yolov8`, `yolov8n.onnx`, RK3566 INT8 benchmark listed in its README).
If you use YOLOv8n, keep the same 80-class COCO label order and note the model
filename in your config. Accuracy/behaviour must be re-tested.

## 3. ONNX → RKNN INT8 (PC with rknn-toolkit2)

Install rknn-toolkit2 in the PC Python environment following Rockchip's docs
(a wheel set is published per Python version; verify Python compatibility first).

```bash
python3 tools/convert_yolo11_to_rknn.py \
  --skip-export \
  --onnx models/yolo11n.onnx \
  --dataset models/calibration/calibration.txt \
  --platform rk3566 \
  --dtype i8 \
  --output models/yolo11n.rknn
```

Expected console lines:
`--> Config model`, `--> Loading ONNX`, `--> Building RKNN`, `--> Exporting RKNN`, `Saved models/yolo11n.rknn`.

The RKNN calls used are the same sequence as the official example:
`rknn.config(mean_values=[[0,0,0]], std_values=[[255,255,255]], target_platform=platform)`,
`rknn.load_onnx(model=...)`, `rknn.build(do_quantization=True, dataset=...)`,
`rknn.export_rknn(...)`. For `rk3566`, the official example lists `i8` or `fp`
as valid dtypes. `u8` is listed for older platforms such as RV1109/RV1126.

## 4. Copy to the board

```bash
scp models/yolo11n.rknn <user>@<radxa-ip>:/opt/eduvision/models/
```

Set `inference.backend = "rknn"` and `inference.rknn_model` in your config.

## 5. Optional NCNN conversion

The `ncnn` Python binding is not installed by default. Convert the **same**
Rockchip-optimised ONNX with ncnn's `onnx2ncnn` tool (part of ncnn; verify the
exact binary name in your install):

```bash
onnx2ncnn models/yolo11n.onnx models/yolo11n.ncnn.param models/yolo11n.ncnn.bin
```

Inspect the generated `.param` to identify the input blob and the output blob
names; then set:

```json
"inference": {
  "backend": "ncnn",
  "ncnn_param": "...",
  "ncnn_bin": "...",
  "ncnn_input": "<input blob from .param>",
  "ncnn_outputs": ["<box0>", "<cls0>", "<box1>", "<cls1>", "<box2>", "<cls2>"]
}
```

Do not guess blob names. An explicit `backend: "ncnn"` raises on first object-mode
use when they are missing; with `backend: "auto"`, NCNN is skipped and object
mode falls back to `none`.
