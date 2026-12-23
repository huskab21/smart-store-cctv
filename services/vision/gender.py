"""Perceived gender from a face crop with OpenVINO's age-gender-recognition-retail-0013 (Open Model Zoo, Apache-2.0).

Not downloaded by this code: copy age-gender-recognition-retail-0013.xml/.bin into models/ by hand (see
docs/footfall.md). Without the files footfall_run.py writes "unknown" for everyone.
Input and outputs as the OMZ model card describes them (62x62 BGR, 0..255; "prob" = [female, male]); checked on
the real 2023.0 FP32 files (2026-12-23): 3 of 3 public test portraits right with BGR, RGB input gets one wrong.
"""

from pathlib import Path

import cv2
import numpy as np

MODEL_NAME = "age-gender-recognition-retail-0013.xml"
SIZE = 62


def load_gender(path: Path, device: str = "CPU", threads: int = 1):
    """A callable face (BGR crop) -> probability of male, or None when the model files are missing."""
    if not path.exists() or not path.with_suffix(".bin").exists():
        return None
    import openvino as ov

    model = ov.Core().compile_model(str(path), device, {"INFERENCE_NUM_THREADS": threads} if device == "CPU" else {})
    prob = model.output("prob")

    def p_male(face: np.ndarray) -> float:
        return float(model(prepare(face))[prob].reshape(-1)[1])

    return p_male


def prepare(face: np.ndarray) -> np.ndarray:
    """BGR crop -> 1x3x62x62 float32, BGR order and 0..255 as the model expects."""
    image = cv2.resize(face, (SIZE, SIZE), interpolation=cv2.INTER_LINEAR).astype(np.float32)
    return image.transpose(2, 0, 1)[None]
