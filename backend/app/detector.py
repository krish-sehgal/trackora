"""CPU ONNX inference. Model failures never fall back to a heuristic."""
from __future__ import annotations
import ast
import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
import cv2
import numpy as np
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

@dataclass(frozen=True)
class FrameDetection:
    timestamp_seconds: float
    confidence: float
    bbox: tuple[int, int, int, int]

class DetectorError(RuntimeError):
    pass

class OnnxDetector:
    def __init__(self):
        try:
            import onnxruntime as ort
            path = Path(os.getenv("POTHOLE_MODEL_PATH", "models/pothole.onnx"))
            if not path.is_absolute():
                path = ROOT / path
            self.confidence = float(os.getenv("POTHOLE_CONFIDENCE", "0.35"))
            self.iou = float(os.getenv("POTHOLE_NMS_IOU", "0.45"))
            self.size = int(os.getenv("POTHOLE_INPUT_SIZE", "640"))
            if not 0 < self.confidence <= 1 or not 0 < self.iou <= 1 or self.size < 32 or self.size % 32:
                raise ValueError("Invalid confidence, NMS IoU, or input size")
            options = ort.SessionOptions()
            options.intra_op_num_threads = int(os.getenv("POTHOLE_THREADS", "1"))
            options.inter_op_num_threads = 1
            if options.intra_op_num_threads < 1:
                raise ValueError("POTHOLE_THREADS must be positive")
            self.session = ort.InferenceSession(str(path), sess_options=options, providers=["CPUExecutionProvider"])
            inp = self.session.get_inputs()[0]
            if len(inp.shape) != 4 or any(isinstance(v, int) and v != expected for v, expected in zip(inp.shape, [1, 3, self.size, self.size])):
                raise ValueError(f"Model input {inp.shape} does not support size {self.size}; re-export for another size")
            self.input_name = inp.name
            self.dtype = {"tensor(float)": np.float32, "tensor(float16)": np.float16}[inp.type]
            names = ast.literal_eval(self.session.get_modelmeta().custom_metadata_map.get("names", "{0: 'pothole'}"))
            if names not in ({0: "pothole"}, ["pothole"]):
                raise ValueError("Expected a single pothole class (class 0)")
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            self.identity = f"onnx:{path.name}:sha256:{digest}"
            self.lock = Lock()
        except Exception as exc:
            raise DetectorError(f"Pothole model could not be loaded: {exc}") from exc

    def detect(self, frame, timestamp_seconds, confidence=None):
        threshold = self.confidence if confidence is None else confidence
        height, width = frame.shape[:2]
        scale = min(self.size / width, self.size / height)
        nw, nh = max(1, round(width * scale)), max(1, round(height * scale))
        left, top = (self.size - nw) // 2, (self.size - nh) // 2
        canvas = np.full((self.size, self.size, 3), 114, dtype=np.uint8)
        canvas[top:top + nh, left:left + nw] = cv2.resize(frame, (nw, nh))
        tensor = np.ascontiguousarray(canvas[:, :, ::-1].transpose(2, 0, 1)[None], dtype=self.dtype) / self.dtype(255)
        try:
            with self.lock:
                output = self.session.run(None, {self.input_name: tensor})[0]
            return decode(output, threshold, self.iou, (width, height), (nw / width, nh / height), (left, top), timestamp_seconds)
        except Exception as exc:
            raise DetectorError(f"Pothole inference failed: {exc}") from exc

def decode(output, threshold, iou, dimensions, scale, padding, timestamp):
    """End-to-end [1,N,6] xyxy or one-class raw [1,5,N] xywh."""
    rows = np.asarray(output, dtype=np.float32)
    if rows.ndim != 3 or rows.shape[0] != 1:
        raise ValueError(f"Unsupported model output: {rows.shape}")
    rows = rows[0]
    if rows.shape[-1] == 6:
        rows = rows[(rows[:, 4] >= threshold) & (rows[:, 5] == 0)]
        corners, scores = rows[:, :4].copy(), rows[:, 4]
    elif rows.shape[0] == 5:
        rows = rows.T
        rows = rows[rows[:, 4] >= threshold]
        corners, scores = rows[:, :4].copy(), rows[:, 4]
        corners[:, :2] -= rows[:, 2:4] / 2
        corners[:, 2:4] = corners[:, :2] + rows[:, 2:4]
    else:
        raise ValueError(f"Unsupported model output: {rows.shape}")
    width, height = dimensions
    corners[:, [0, 2]] = np.clip((corners[:, [0, 2]] - padding[0]) / scale[0], 0, width)
    corners[:, [1, 3]] = np.clip((corners[:, [1, 3]] - padding[1]) / scale[1], 0, height)
    boxes, confidences = [], []
    for corner, score in zip(corners, scores):
        if not np.isfinite(corner).all() or not np.isfinite(score) or score > 1:
            continue
        x1, y1 = np.floor(corner[:2]).astype(int)
        x2, y2 = np.ceil(corner[2:]).astype(int)
        if x2 > x1 and y2 > y1:
            boxes.append([int(x1), int(y1), int(x2 - x1), int(y2 - y1)])
            confidences.append(float(score))
    indices = cv2.dnn.NMSBoxes(boxes, confidences, max(0.0, threshold - 1e-7), iou)
    return [FrameDetection(timestamp, confidences[int(i)], tuple(boxes[int(i)])) for i in np.asarray(indices).flatten()]

_detector = None
_load_lock = Lock()

def get_detector() -> OnnxDetector:
    global _detector
    with _load_lock:
        if _detector is None:
            _detector = OnnxDetector()
    return _detector

def detect_potholes(frame: np.ndarray, timestamp_seconds: float) -> list[FrameDetection]:
    return get_detector().detect(frame, timestamp_seconds)
