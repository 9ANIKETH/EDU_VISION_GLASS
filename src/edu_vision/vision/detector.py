"""YOLO11n inference backends: RKNN INT8, NCNN CPU, ONNX Runtime CPU fallback."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from .coco import COCO_CLASSES
from .postprocess import Detection, detections_from_frame, letterbox


def _classes(cfg: Dict[str, Any]) -> tuple:
    """Use configured class names when your export uses a custom label order."""
    names = (cfg.get("inference", {}) or {}).get("class_names")
    if isinstance(names, list) and names:
        return tuple(str(name) for name in names)
    return COCO_CLASSES


class Detector(ABC):
    @abstractmethod
    def load(self) -> None: ...

    @abstractmethod
    def detect(self, frame: Any) -> List[Detection]: ...

    @abstractmethod
    def close(self) -> None: ...

    @property
    @abstractmethod
    def name(self) -> str: ...


class RKNNDetector(Detector):
    """RKNN INT8 via RKNN Runtime Lite2.

    Expected model: Rockchip-optimised YOLO11 ONNX converted with rknn-toolkit2
    (see docs/RKNN_CONVERSION.md). Raw outputs are decoded by our NumPy postprocess.

    API calls follow RKNN Model Zoo / Toolkit Lite2 examples; verify against the
    toolkit version you install before relying on this in production.
    """

    name = "rknn-int8"

    def __init__(self, cfg: Dict[str, Any], log: Any) -> None:
        self.cfg = cfg
        self.log = log
        self.model_path = Path(cfg["inference"]["rknn_model"])
        self.imgsz = int(cfg["inference"]["imgsz"])
        self._rknn: Any = None

    def load(self) -> None:
        if not self.model_path.is_file():
            raise FileNotFoundError(f"RKNN model missing: {self.model_path}")
        from rknnlite.api import RKNNLite  # type: ignore

        self._rknn = RKNNLite()
        ret = self._rknn.load_rknn(str(self.model_path))
        if ret != 0:
            raise RuntimeError(f"load_rknn failed with code {ret}")
        ret = self._rknn.init_runtime()
        if ret != 0:
            raise RuntimeError(f"init_runtime failed with code {ret}")
        self.log.info("RKNN model loaded: %s", self.model_path)

    def detect(self, frame: Any) -> List[Detection]:
        if self._rknn is None:
            raise RuntimeError("RKNNDetector used before load()")
        padded, scale, pad_x, pad_y = letterbox(frame, self.imgsz)
        rgb = cv2_bgr_to_rgb(padded)
        outputs = self._rknn.inference(inputs=[rgb[np.newaxis, ...]])
        return detections_from_frame(
            outputs,
            scale=scale,
            pad_x=pad_x,
            pad_y=pad_y,
            classes=_classes(self.cfg),
            conf_thresh=float(self.cfg["inference"]["conf"]),
            iou_thresh=float(self.cfg["inference"]["iou"]),
            max_det=int(self.cfg["inference"]["max_det"]),
            img_size=self.imgsz,
        )

    def close(self) -> None:
        if self._rknn is not None:
            self._rknn.release()
            self._rknn = None


class NCNNDetector(Detector):
    """NCNN CPU backend (best-effort adapter).

    The Python binding API differs across ncnn releases; this adapter uses the
    common `ncnn.Net() / load_param / load_model / create_extractor / input /
    extract` pattern. If your installed binding differs, adjust this adapter and
    record the verified version in docs/DEPENDENCIES.md. Do not guess in the field.

    Configure inference.ncnn_input and inference.ncnn_outputs after inspecting
    the .param file produced by onnx2ncnn.
    """

    name = "ncnn-cpu"

    def __init__(self, cfg: Dict[str, Any], log: Any) -> None:
        self.cfg = cfg
        self.log = log
        self.param = Path(cfg["inference"]["ncnn_param"])
        self.bin = Path(cfg["inference"]["ncnn_bin"])
        self.input_name = cfg["inference"].get("ncnn_input") or "input"
        self.output_names = cfg["inference"].get("ncnn_outputs") or []
        self.imgsz = int(cfg["inference"]["imgsz"])
        self._net: Any = None

    def load(self) -> None:
        if not self.param.is_file() or not self.bin.is_file():
            raise FileNotFoundError(f"NCNN model files missing: {self.param}, {self.bin}")
        if not self.output_names:
            raise ValueError(
                "Set inference.ncnn_outputs to the output blob names from the .param file. "
                "Do not guess them; inspect the converted model first."
            )
        import ncnn  # type: ignore

        self._net = ncnn.Net()
        if self._net.load_param(str(self.param)) != 0:
            raise RuntimeError("ncnn load_param failed")
        if self._net.load_model(str(self.bin)) != 0:
            raise RuntimeError("ncnn load_model failed")
        self.log.info("NCNN model loaded: %s", self.param)

    def detect(self, frame: Any) -> List[Detection]:
        if self._net is None:
            raise RuntimeError("NCNNDetector used before load()")
        import ncnn  # type: ignore

        padded, scale, pad_x, pad_y = letterbox(frame, self.imgsz)
        rgb = cv2_bgr_to_rgb(padded)
        mat = ncnn.Mat(rgb)
        extractor = self._net.create_extractor()
        extractor.input(self.input_name, mat)
        outputs: List[np.ndarray] = []
        for name in self.output_names:
            status, out_mat = extractor.extract(name)
            if status != 0:
                raise RuntimeError(f"ncnn extract({name!r}) failed with code {status}")
            outputs.append(np.array(out_mat))
        return detections_from_frame(
            outputs,
            scale=scale,
            pad_x=pad_x,
            pad_y=pad_y,
            classes=_classes(self.cfg),
            conf_thresh=float(self.cfg["inference"]["conf"]),
            iou_thresh=float(self.cfg["inference"]["iou"]),
            max_det=int(self.cfg["inference"]["max_det"]),
            img_size=self.imgsz,
        )

    def close(self) -> None:
        self._net = None


class OnnxRuntimeDetector(Detector):
    """CPU fallback using Ultralytics' own ONNX inference/postprocess.

    This is the practical Pi 5 path when no NPU/NCNN model is available. It is
    intentionally separate from the RKNN/NCNN raw-output path.
    """

    name = "onnxruntime-cpu"

    def __init__(self, cfg: Dict[str, Any], log: Any) -> None:
        self.cfg = cfg
        self.log = log
        self.model_path = Path(cfg["inference"]["onnx_model"])
        self._model: Any = None

    def load(self) -> None:
        if not self.model_path.is_file():
            raise FileNotFoundError(f"ONNX model missing: {self.model_path}")
        from ultralytics import YOLO  # type: ignore

        self._model = YOLO(str(self.model_path))
        self.log.info("ONNX model loaded: %s", self.model_path)

    def detect(self, frame: Any) -> List[Detection]:
        if self._model is None:
            raise RuntimeError("OnnxRuntimeDetector used before load()")
        results = self._model(
            frame,
            conf=float(self.cfg["inference"]["conf"]),
            iou=float(self.cfg["inference"]["iou"]),
            max_det=int(self.cfg["inference"]["max_det"]),
            verbose=False,
        )
        out: List[Detection] = []
        class_names = _classes(self.cfg)
        for result in results:
            boxes = getattr(result, "boxes", None)
            if boxes is None:
                continue
            for box in boxes:
                coords = box.xyxy[0].detach().cpu().numpy()
                out.append(
                    Detection(
                        label=class_names[int(box.cls[0])] if int(box.cls[0]) < len(class_names) else str(int(box.cls[0])),
                        confidence=float(box.conf[0]),
                        x1=int(coords[0]),
                        y1=int(coords[1]),
                        x2=int(coords[2]),
                        y2=int(coords[3]),
                    )
                )
        return out

    def close(self) -> None:
        self._model = None


class NoDetector(Detector):
    name = "none"

    def __init__(self, log: Any, reason: str = "") -> None:
        self.log = log
        self.reason = reason

    def load(self) -> None:
        if self.reason:
            self.log.warning("Object detection disabled: %s", self.reason)

    def detect(self, frame: Any) -> List[Detection]:
        return []

    def close(self) -> None:
        return None


@dataclass
class LazyDetector:
    """Defers model loading until first use (required for idle power saving)."""

    inner: Detector
    log: Any
    _loaded: bool = False
    _failed: bool = False
    _failure_reason: str = ""

    @property
    def name(self) -> str:
        return self.inner.name

    @property
    def loaded(self) -> bool:
        return self._loaded

    @property
    def unavailable_reason(self) -> str:
        return self._failure_reason if self._failed else ""

    def load(self) -> None:
        if self._loaded or self._failed:
            return
        self.inner.load()
        self._loaded = True

    def detect(self, frame: Any) -> List[Detection]:
        if self._failed:
            return []
        try:
            self.load()
            return self.inner.detect(frame)
        except Exception as exc:
            self._failed = True
            self._failure_reason = f"{type(exc).__name__}: {exc}"
            if self.log:
                self.log.warning("Detector unavailable; object mode disabled: %s", self._failure_reason)
            return []

    def close(self) -> None:
        self.inner.close()
        self._loaded = False
        self._failed = False
        self._failure_reason = ""


def cv2_bgr_to_rgb(image: np.ndarray) -> np.ndarray:
    try:
        import cv2  # type: ignore

        return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("opencv-python is required for colour conversion") from exc


def create_detector(cfg: Dict[str, Any], board: Any, log: Any) -> LazyDetector:
    """Select detector backend from config; 'auto' prefers NPU, then NCNN, then ONNX."""
    requested = str(cfg["inference"].get("backend", "auto"))
    if requested == "none":
        detector: Detector = NoDetector(log, "disabled in config")
    elif requested == "rknn":
        detector = RKNNDetector(cfg, log)
    elif requested == "ncnn":
        detector = NCNNDetector(cfg, log)
    elif requested == "onnxruntime":
        detector = OnnxRuntimeDetector(cfg, log)
    elif requested == "auto":
        if board is not None and board.npu().available() and Path(cfg["inference"]["rknn_model"]).is_file():
            detector = RKNNDetector(cfg, log)
        elif Path(cfg["inference"]["ncnn_param"]).is_file() and cfg["inference"].get("ncnn_outputs"):
            detector = NCNNDetector(cfg, log)
        elif Path(cfg["inference"]["onnx_model"]).is_file():
            detector = OnnxRuntimeDetector(cfg, log)
        else:
            detector = NoDetector(log, "no model files found; see docs/RKNN_CONVERSION.md")
    else:
        raise ValueError(f"Unknown inference backend: {requested!r}")
    return LazyDetector(detector, log)
