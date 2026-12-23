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
| ONNX Runtime (DirectML build) | `services/vision/detector.py`, optional: runs the person detector on a graphics card (`--device DML`) | MIT | https://github.com/microsoft/onnxruntime |
| XGBoost | `services/vision/train.py` only: trains the action model. Not installed at runtime: the trees are written as plain JSON and read with numpy (`action_model.py`) and plain JavaScript (`action-model.js`) | Apache-2.0 | https://github.com/dmlc/xgboost |
| Shoplifting Dataset (2022), CV Laboratory MNNIT Allahabad | Training clips for the action model: 90 Normal + 92 Shoplifting, staged in a lab. Kept in `data/public/mnnit-shoplifting/` (not in git) | CC BY 4.0 | https://doi.org/10.17632/r3yjf35hzr.2 |
| `landing/demo/action-model.json` | The action model the demo and `detect.py` load: boosted trees on pose numbers, trained by us on the MNNIT clips | Ours (MIT); made from CC BY 4.0 data, credit below | `services/vision/train.py --publish` |

### Credit required by CC BY 4.0

Ansari, Mohd. Aquib (2024), "Shoplifting Dataset (2022) - CV Laboratory MNNIT Allahabad", Mendeley Data, V2,
doi: 10.17632/r3yjf35hzr.2 (creator, year and licence as in the DOI record, read 2026-12-14).
Licence: https://creativecommons.org/licenses/by/4.0/.
Changes: we renamed the files (`normal-NNN.mp4`, `theft-NNN.mp4`), marked when the theft starts and ends in each
Shoplifting clip and where the item goes (bag or pocket, `labels.csv`), and trained a model on body-point
positions read from the clips. The clips themselves are not redistributed by us.

How we get it: Mendeley's download sits behind a browser check, so `services/vision/fetch_public.py` reads a public
Hugging Face copy (`menezes-luis/tcc-shoplifting`) at one pinned commit and checks every file's sha256. The 92
Shoplifting files there are byte-identical to the copies the team already had.

### The one model file in git

`CONTRIBUTING.md` keeps model weights out of git. `landing/demo/action-model.json` is the exception, on purpose:
the browser has to fetch it, it is small (under 400 KB of tree thresholds), it is plain JSON (loading it runs no
code, unlike `.pt` / pickle files), and it comes only from the public CC BY clips above. A model trained on shop
footage or on our own recordings of people must **not** be published this way without the people's consent: keep
it in `data/models/` (shared Drive) and copy it to the shop PC by hand. `train.py --publish` follows this rule by
itself: the demo's model learns only from the datasets under `data/public/`.

### Clips with no licence: inside the team only

The 21 clips in `data/samples/` (shop CCTV and phone videos from YouTube and news sites, real people, no licence)
are labelled in `data/labels.csv` and go into `data/models/actions.json` only. That model, the clips and their
labels stay out of git and off the public site. Open question for the team: ask the uploaders, or replace them
with our own staged recordings before anything trained on them leaves the team.
| supervision `LineZone`, `PolygonZone` (already installed) | `footfall.py`: line crossings | MIT | https://github.com/roboflow/supervision |
| Roboflow trackers `ByteTrackTracker` (already installed) | `footfall_run.py`: one id per person | Apache-2.0 | https://github.com/roboflow/trackers |
| OMZ `age-gender-recognition-retail-0013` (optional, **not in the repo, not downloaded by code**) | `gender.py`: perceived gender for footfall counts | Apache-2.0 per the open_model_zoo repo (reopen its LICENSE before shipping; repo in maintenance mode) | https://github.com/openvinotoolkit/open_model_zoo/tree/master/models/intel/age-gender-recognition-retail-0013 |

## Checked and not used

Footfall research 2026-12-23 (not used): Ultralytics `ObjectCounter` and BoxMOT (AGPL-3.0); InsightFace genderage
and MiVOLO weights (non-commercial); PA-100K body attributes (sources disagree: CC BY 4.0 vs research only);
CrowdHuman / SCUT-HEAD head models (non-commercial data); `dima806/fairface_gender_image_detection` (Apache-2.0,
but a ViT-Base, too slow for the shop CPU: fallback only).

| Name | Why not |
|---|---|
| "Shoplifting Dataset 2.0", DCSASS and the i3d weights in the same Hugging Face copy | No licence we could verify for commercial use; model weights from an unknown source are never loaded |
| PoseLift (shoplifting pose dataset) | Needs the authors' permission first |
| YOLO11-pose + XGBoost tutorial (`yolo11_suspicious_activity`) | Code has no licence and needs `ultralytics` (AGPL-3.0). Idea only: see [research/open-source.md](research/open-source.md) |
| The tutorial's test clip (`susp1.mp4`) | Real shop footage with faces, no licence: not used for training |
