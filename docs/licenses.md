# Third-party code and licence rules

This repo is MIT. Before adding any code, model or dataset, check its licence.

| OK to use | Not OK without permission / paid licence |
|---|---|
| MIT, Apache-2.0, BSD | **No licence** (all rights reserved) — take ideas only, never copy code |
| | **AGPL-3.0** (e.g. Ultralytics YOLO) — avoid; use YOLOX / RTMDet instead |
| | **Non-commercial** datasets (e.g. SKU-110K) |

Rules:

- Write the source and licence of every model or dataset in this file.
- Model weights (`.pt`, `.pth`, `.onnx`) can run code when loaded: only use files from trusted sources.

## Used so far

| Name | Use | Licence | Link |
|---|---|---|---|
| Frigate | NVR, detection, zones | MIT | https://github.com/blakeblackshear/frigate |
| MediaPipe Tasks Vision 0.10.14 | Phone demo (`landing/demo/`, served at /demo): pose + object detection in the browser | Apache-2.0 | https://github.com/google-ai-edge/mediapipe |
| MediaPipe (Python) | `services/vision`: pose on each person at the shelf for the theft rules | Apache-2.0 | https://github.com/google-ai-edge/mediapipe |
| Pose Landmarker lite, EfficientDet-Lite0 models | Phone demo and `services/vision/poses.py`: body points, bag boxes | Apache-2.0 | https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker |
