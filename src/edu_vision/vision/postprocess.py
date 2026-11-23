"""NumPy preprocessing/postprocessing for RKNN-optimised YOLO11 ONNX graphs.

The graph shape expected here is the Rockchip-optimised YOLO11 export described
in rknn_model_zoo/examples/yolo11/README.md: three detection branches, each
with a box-distribution tensor [1,64,H,W] and a class tensor [1,80,H,W].
Some exports add a score-sum branch [1,1,H,W]; it is ignored here.

If you export with upstream Ultralytics instead, use the ``onnxruntime``
backend (which runs Ultralytics' own postprocess) rather than rknn/ncnn.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List, Sequence, Tuple

import numpy as np


@dataclass
class Detection:
    label: str
    confidence: float
    x1: int
    y1: int
    x2: int
    y2: int

    def as_dict(self) -> dict:
        return {
            "label": self.label,
            "confidence": round(self.confidence, 3),
            "bbox": [self.x1, self.y1, self.x2, self.y2],
        }


def letterbox(image: Any, size: int, pad_color: int = 0) -> Tuple[np.ndarray, float, int, int]:
    """Resize with aspect ratio preserved and pad to (size, size)."""
    try:
        import cv2  # type: ignore
    except ImportError as exc:  # pragma: no cover - depends on target image
        raise RuntimeError("opencv-python is required for image preprocessing") from exc
    img = np.asarray(image)
    h, w = img.shape[:2]
    scale = min(size / h, size / w)
    new_w, new_h = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    resized = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
    padded = np.full((size, size, 3), pad_color, dtype=np.uint8)
    pad_x, pad_y = (size - new_w) // 2, (size - new_h) // 2
    padded[pad_y:pad_y + new_h, pad_x:pad_x + new_w] = resized
    return padded, scale, pad_x, pad_y


def restore_box(box: Sequence[float], scale: float, pad_x: int, pad_y: int) -> Tuple[int, int, int, int]:
    x1, y1, x2, y2 = box
    return (
        int(round((x1 - pad_x) / scale)),
        int(round((y1 - pad_y) / scale)),
        int(round((x2 - pad_x) / scale)),
        int(round((y2 - pad_y) / scale)),
    )


def _softmax(x: np.ndarray, axis: int) -> np.ndarray:
    shifted = x - np.max(x, axis=axis, keepdims=True)
    exp = np.exp(shifted)
    return exp / np.sum(exp, axis=axis, keepdims=True)


def _dfl(position: np.ndarray, reg_max: int = 16) -> np.ndarray:
    """Decode Distribution Focal Loss output: [N,64,H,W] -> [N,4,H,W]."""
    n, c, h, w = position.shape
    if c % 4 != 0:
        raise ValueError(f"box tensor channel count {c} is not divisible by 4")
    mc = c // 4
    y = position.reshape(n, 4, mc, h, w)
    y = _softmax(y, axis=2)
    weights = np.arange(mc, dtype=np.float32).reshape(1, 1, mc, 1, 1)
    return (y * weights).sum(axis=2)


def _box_process(position: np.ndarray, img_size: int) -> np.ndarray:
    grid_h, grid_w = position.shape[2:4]
    col, row = np.meshgrid(np.arange(grid_w), np.arange(grid_h))
    col = col.reshape(1, 1, grid_h, grid_w)
    row = row.reshape(1, 1, grid_h, grid_w)
    grid = np.concatenate((col, row), axis=1)
    stride = np.array([img_size // grid_h, img_size // grid_w], dtype=np.float32).reshape(1, 2, 1, 1)
    pos = _dfl(position)
    xy = grid + 0.5 - pos[:, 0:2, :, :]
    xy2 = grid + 0.5 + pos[:, 2:4, :, :]
    return np.concatenate((xy * stride, xy2 * stride), axis=1)


def _nms(boxes: np.ndarray, scores: np.ndarray, iou_thresh: float) -> np.ndarray:
    x1, y1, x2, y2 = boxes[:, 0], boxes[:, 1], boxes[:, 2], boxes[:, 3]
    areas = np.maximum(0.0, x2 - x1) * np.maximum(0.0, y2 - y1)
    order = scores.argsort()[::-1]
    keep: List[int] = []
    while order.size > 0:
        i = int(order[0])
        keep.append(i)
        if order.size == 1:
            break
        rest = order[1:]
        xx1 = np.maximum(x1[i], x1[rest])
        yy1 = np.maximum(y1[i], y1[rest])
        xx2 = np.minimum(x2[i], x2[rest])
        yy2 = np.minimum(y2[i], y2[rest])
        inter = np.maximum(0.0, xx2 - xx1 + 1e-5) * np.maximum(0.0, yy2 - yy1 + 1e-5)
        ovr = inter / (areas[i] + areas[rest] - inter + 1e-9)
        order = rest[ovr <= iou_thresh]
    return np.asarray(keep, dtype=np.int64)


def decode_raw_outputs(
    outputs: Sequence[np.ndarray],
    *,
    img_size: int = 640,
    conf_thresh: float = 0.35,
    iou_thresh: float = 0.5,
    max_det: int = 20,
    classes: Sequence[str],
) -> List[Tuple[np.ndarray, int, float]]:
    """Return (xyxy_box, class_index, score) triples from raw YOLO outputs."""
    boxes_pairs: List[Tuple[np.ndarray, np.ndarray]] = []
    for idx in range(0, len(outputs) - 1, 2):
        box_out, cls_out = outputs[idx], outputs[idx + 1]
        if box_out.ndim != 4 or cls_out.ndim != 4:
            continue
        if box_out.shape[1] % 4 != 0 or cls_out.shape[1] < 1:
            continue
        boxes_pairs.append((box_out, cls_out))

    if not boxes_pairs:
        raise ValueError("No box/class output pairs found. Use the Rockchip-optimised ONNX export.")

    all_boxes, all_classes, all_scores = [], [], []
    for box_out, cls_out in boxes_pairs:
        boxes = _box_process(box_out, img_size).transpose(0, 2, 3, 1).reshape(-1, 4)
        cls = cls_out.transpose(0, 2, 3, 1).reshape(-1, cls_out.shape[1])
        class_scores = _softmax(cls, axis=1)
        top_id = class_scores.argmax(axis=1)
        top_score = class_scores[np.arange(len(top_id)), top_id]
        mask = top_score >= conf_thresh
        all_boxes.append(boxes[mask])
        all_classes.append(top_id[mask])
        all_scores.append(top_score[mask])

    boxes = np.concatenate(all_boxes)
    classes_idx = np.concatenate(all_classes)
    scores = np.concatenate(all_scores)
    if len(classes_idx) == 0:
        return []

    kept: List[Tuple[np.ndarray, int, float]] = []
    for cls in np.unique(classes_idx):
        sel = np.where(classes_idx == cls)[0]
        keep = _nms(boxes[sel], scores[sel], iou_thresh)
        for k in keep:
            kept.append((boxes[sel[k]], int(cls), float(scores[sel[k]])))
    kept.sort(key=lambda item: item[2], reverse=True)
    return kept[:max_det]


def detections_from_frame(
    raw_outputs: Sequence[np.ndarray],
    *,
    scale: float,
    pad_x: int,
    pad_y: int,
    classes: Sequence[str],
    conf_thresh: float,
    iou_thresh: float,
    max_det: int,
    img_size: int,
) -> List[Detection]:
    triples = decode_raw_outputs(
        raw_outputs,
        img_size=img_size,
        conf_thresh=conf_thresh,
        iou_thresh=iou_thresh,
        max_det=max_det,
        classes=classes,
    )
    out: List[Detection] = []
    for box, cls, score in triples:
        x1, y1, x2, y2 = restore_box(box, scale, pad_x, pad_y)
        label = classes[cls] if cls < len(classes) else str(cls)
        out.append(Detection(label=label, confidence=score, x1=x1, y1=y1, x2=x2, y2=y2))
    return out
