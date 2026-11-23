import unittest

import numpy as np

from edu_vision.vision.coco import COCO_CLASSES
from edu_vision.vision.detector import create_detector
from edu_vision.vision.postprocess import decode_raw_outputs, detections_from_frame, letterbox
from edu_vision.config import load_config
from edu_vision.logging_setup import setup_logging


class PostprocessTests(unittest.TestCase):
    def test_letterbox_shape_and_scale(self):
        image = np.zeros((360, 640, 3), dtype=np.uint8)
        padded, scale, pad_x, pad_y = letterbox(image, 640)
        self.assertEqual(padded.shape, (640, 640, 3))
        self.assertAlmostEqual(scale, 1.0)
        self.assertEqual(pad_y, 140)

    def test_decode_raw_outputs_finds_high_score_box(self):
        h = w = 80
        box = np.zeros((1, 64, h, w), dtype=np.float32)
        cls = np.full((1, len(COCO_CLASSES), h, w), -10.0, dtype=np.float32)
        cls[0, 0, 40, 40] = 10.0  # person at one grid cell
        triples = decode_raw_outputs([box, cls], img_size=640, conf_thresh=0.2, classes=COCO_CLASSES)
        self.assertEqual(len(triples), 1)
        self.assertEqual(triples[0][1], 0)
        self.assertGreater(triples[0][2], 0.9)

    def test_detections_from_frame_maps_coordinates(self):
        h = w = 80
        box = np.zeros((1, 64, h, w), dtype=np.float32)
        cls = np.full((1, len(COCO_CLASSES), h, w), -10.0, dtype=np.float32)
        cls[0, 2, 40, 40] = 10.0  # car
        dets = detections_from_frame(
            [box, cls],
            scale=1.0,
            pad_x=0,
            pad_y=140,
            classes=COCO_CLASSES,
            conf_thresh=0.2,
            iou_thresh=0.5,
            max_det=5,
            img_size=640,
        )
        self.assertEqual(len(dets), 1)
        self.assertEqual(dets[0].label, "car")
        # Synthetic uniform DFL gives top=264px before un-padding; pad_y=140.
        self.assertEqual(dets[0].y1, 124)

    def test_auto_detector_falls_back_when_no_models(self):
        cfg = load_config(use_env=False)
        cfg["inference"]["rknn_model"] = "/definitely/missing.rknn"
        cfg["inference"]["ncnn_param"] = "/definitely/missing.param"
        cfg["inference"]["onnx_model"] = "/definitely/missing.onnx"
        log = setup_logging(cfg, force_stdout=True)
        detector = create_detector(cfg, board=None, log=log)
        self.assertEqual(detector.name, "none")
        self.assertEqual(detector.detect(np.zeros((10, 10, 3), dtype=np.uint8)), [])


if __name__ == "__main__":
    unittest.main()
