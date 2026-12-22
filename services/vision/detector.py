"""RF-DETR Nano person detector on OpenVINO (no torch at runtime) or a DirectX 12 GPU, and a cheap motion gate."""

from pathlib import Path

import cv2
import numpy as np
import openvino as ov
import supervision as sv

PERSON_COLUMN = 1  # RF-DETR logits use COCO ids: column 1 is "person"
INPUT_SIZE = 384  # RF-DETR Nano input, see models/*.rfdetr.json
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def load_detector(model_path: Path, device: str, threads: int):
    if device.upper().startswith("DML"):
        # "DML" or "DML:1": a DirectX 12 graphics card (number = which one) through ONNX Runtime, for a PC that has
        # one: an RTX 4070 took 31 ms a frame where one CPU thread took 312. Reads the .onnx next to the .xml
        # (export_model.py); pip install onnxruntime-directml. Same people as OpenVINO on 9 of 9 shop frames.
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.enable_mem_pattern = False  # DirectML needs both of these
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        card = int(device.partition(":")[2] or 0)
        session = ort.InferenceSession(str(model_path.with_suffix(".onnx")), options,
                                       providers=[("DmlExecutionProvider", {"device_id": card})])
        if session.get_providers()[0] != "DmlExecutionProvider":
            raise RuntimeError(f"no DirectX 12 graphics card {card} for --device {device}")
        name = session.get_inputs()[0].name
        return lambda image: session.run(None, {name: np.ascontiguousarray(image)})  # boxes, logits like OpenVINO
    # f32 on purpose: the f16 default (Apple CPU, Intel iGPU) found 6 of 18 people in our test frame.
    config = {"INFERENCE_PRECISION_HINT": "f32"}
    if device == "CPU":
        config["INFERENCE_NUM_THREADS"] = threads  # leave the other cores to the cash-register software
    return ov.Core().compile_model(str(model_path), device, config)


def detect_people(model, frame: np.ndarray, conf: float) -> sv.Detections:
    height, width = frame.shape[:2]
    image = cv2.resize(frame, (INPUT_SIZE, INPUT_SIZE), interpolation=cv2.INTER_LINEAR)
    image = (image[:, :, ::-1].astype(np.float32) / 255 - MEAN) / STD  # BGR -> normalised RGB
    result = model(image.transpose(2, 0, 1)[None])
    boxes, logits = result[0][0], result[1][0]  # boxes: cx, cy, w, h in 0..1
    scores = 1 / (1 + np.exp(-logits[:, PERSON_COLUMN]))
    keep = scores >= conf
    cx, cy, w, h = boxes[keep].T
    xyxy = np.stack([(cx - w / 2) * width, (cy - h / 2) * height, (cx + w / 2) * width, (cy + h / 2) * height], 1)
    return sv.Detections(
        xyxy=xyxy.reshape(-1, 4).astype(np.float32),
        confidence=scores[keep].astype(np.float32),
        class_id=np.zeros(int(keep.sum()), dtype=int),
    )


class MotionGate:
    """Background subtraction on a small grey frame: says whether anything moved."""

    def __init__(self, min_share: float = 0.002):
        self.subtractor = cv2.createBackgroundSubtractorMOG2(history=200, detectShadows=False)
        self.min_share = min_share  # share of pixels that must change to count as motion

    def moved(self, frame: np.ndarray) -> bool:
        small = cv2.cvtColor(cv2.resize(frame, (160, 90)), cv2.COLOR_BGR2GRAY)
        mask = self.subtractor.apply(small)
        return np.count_nonzero(mask) / mask.size >= self.min_share
