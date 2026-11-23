# Optional later work: custom classes and currency notes

This is a **scaffold**, not a working training pipeline. No training framework
version is pinned here; use the environment recommended by whatever trainer you choose.

## Targets

- Indian rupee / Bangladeshi taka note recognition.
- Custom classes: `rickshaw`, `auto`, `bus` (on top of the 80 COCO classes).
- Fine-tune from YOLO11n weights, then re-run the RKNN conversion.

## Dataset layout (YOLO format)

```
datasets/
  currency/
    images/train/*.jpg   images/val/*.jpg   images/test/*.jpg
    labels/train/*.txt   labels/val/*.txt   labels/test/*.txt
    data.yaml
  custom_classes/
    images/...  labels/...  data.yaml
```

Each label line: `class_id x_center y_center width height` (normalised 0-1).

`CUSTOM_CLASSES` in `src/edu_vision/vision/coco.py` lists the planned class names.
**Do not change the first 80 COCO indices** — RKNN/NCNN decoding and spoken
labels depend on that order. Append new classes at index 80+.

## Steps (to be completed when this phase is funded)

1. Collect and annotate images using your chosen annotation tool.
2. Run `python3 tools/finetune_scaffold.py --name currency --check` to verify the
   split and label folders exist and are non-empty.
3. Train with your chosen framework following ITS documentation; export to ONNX.
4. Re-run `tools/convert_yolo11_to_rknn.py` (or the Rockchip-optimised export) and
   copy the resulting `.rknn` to the board.
5. Update `inference.*` paths and re-run the full blind-user checklist.

## Honest limitations

- Currency recognition colour/shape cues vary by note series and lighting; train
  with representative images or accuracy will be poor.
- Adding classes changes the output tensor width. The current raw-output decoder
  reads `cls_out.shape[1]` dynamically, so it will handle more classes, but the
  labels in `coco.py` must be extended in the exact same order as training.
- Fine-tuned models must be re-benchmarked for latency and thermal behaviour.
