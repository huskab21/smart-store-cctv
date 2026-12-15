# Open-source research

Owner: Research role. Goal for Week 1: pick the stack and write why.
Rule: check the licence first (see [licenses.md](../licenses.md)).

## What we already know (starting point, 2026-12-03)

| Need | Candidate | Licence | Notes |
|---|---|---|---|
| NVR, recording, zones, alerts | [Frigate](https://github.com/blakeblackshear/frigate) | MIT | Most active; built-in face recognition (off by default) |
| NVR alternative | [Viseron](https://github.com/roflcoopter/viseron) | MIT | Active, smaller |
| Notifications | [frigate-notify](https://github.com/0x2142/frigate-notify) | MIT | Telegram and others |
| Tracking | [ByteTrack](https://github.com/ifzhang/ByteTrack) | MIT | |
| Pose | [MMPose / RTMPose](https://github.com/open-mmlab/mmpose) | Apache-2.0 | |
| Action from pose sequences | [PYSKL](https://github.com/kennymckormick/pyskl) | Apache-2.0 | For phase 3 |
| Object detector | YOLOX, RTMDet (MMDetection) | Apache-2.0 | Avoid Ultralytics YOLO (AGPL-3.0) |
| Labelling | [Label Studio](https://github.com/HumanSignal/label-studio) | Apache-2.0 | |

Checked and **not usable as-is**:

| Repo | Why |
|---|---|
| vahapogut/Theft-Detection | Pilot only: simple pixel rules, many false alarms |
| 1amitos1/Shoplifting-Detection | No licence, 2023, ~68–75% on staged data |
| freedomwebtech/shoplifting-yolo-pose | No licence, single-frame pose demo |
| K-saif/Empty-Shelf-Alert-System | No licence file |
| SKU-110K dataset | Non-commercial only |

## Questions to answer this week

- [ ] Frigate vs Viseron: which runs better on our PC (CPU only?) and with our cameras?
- [ ] Which detector runs fast enough on CPU for the shelf model?
- [ ] Are there newer (2025–2026) open-source retail / shoplifting projects with a usable licence?
- [ ] What do paid products in Mongolia offer and cost (competitors)?
- [ ] Legal: what does Mongolia's personal data law require for CCTV and face data? (Ask a lawyer before any face feature.)

## Recommendation

_To be written by the end of Week 1._

## Checked 2026-12-09: detection, action, labelling and local-VLM repos

Target: an old Windows laptop or mini PC next to the DVR (most shops have no PC), CPU only, no torch at runtime.
Licences come from a first-pass check of each LICENSE / model card: reopen the file before shipping anything. CPU speeds are estimates, not measured.

| Repo | Licence (code / weights) | Verdict | When |
|---|---|---|---|
| [llama.cpp](https://github.com/ggml-org/llama.cpp) + a small VLM | MIT / see right | Local second check of an alert snapshot ("is the item going into a pocket or bag?"), so footage never leaves the shop. Weights: SmolVLM2 (Apache-2.0), Qwen3-VL-2B/4B (Apache-2.0), Moondream2 (Apache-2.0). **Not** Qwen2.5-VL-3B (Qwen Research = non-commercial), Gemma 3 (own terms). ~5-15 s per image on a weak CPU: fine for a few alerts a day. | After the Python service raises theft alerts (today only the browser demo does) |
| [ollama](https://github.com/ollama/ollama) | MIT | Same as llama.cpp, easier install; each model keeps its own licence | Same |
| [norfair](https://github.com/tryolabs/norfair) | BSD-3 | Tracker with appearance re-id: may cut the id switches ByteTrack has (37 ids for ~15-20 people). Pure NumPy. | Try with `measure.py` on the DVR clip |
| [D-FINE](https://github.com/Peterande/D-FINE) | Apache-2.0 / COCO weights Apache-2.0 | RF-DETR alternative, ONNX/OpenVINO export. Only the COCO weights: `*_obj365` / `*_obj2coco` are Objects365 (non-commercial). | Benchmark only if RF-DETR is too slow on the shop CPU |
| [DEIM](https://github.com/Intellindust-AI-Lab/DEIM) | Apache-2.0 (DEIMv2: ask the authors for commercial) | Faster training for D-FINE. Training only. | If we fine-tune a detector |
| [RT-DETR](https://github.com/lyuwenyu/RT-DETR) | Apache-2.0 | Original repo, heavier than RF-DETR Nano on CPU. Avoid `*_objects365` weights. | Not needed |
| [mmaction2](https://github.com/open-mmlab/mmaction2) | Apache-2.0 / **NTU-trained ST-GCN, PoseC3D weights non-commercial** | Use the code only, train on our own pose clips. Last release 2023 (maintenance mode). Export via MMDeploy to ONNX. | Phase 3, after 50-100 clips per action |
| [pytorchvideo](https://github.com/facebookresearch/pytorchvideo) | Apache-2.0 | Dormant since 2023, ONNX export fragile, too heavy for CPU. | Skip |
| [anomalib](https://github.com/open-edge-platform/anomalib) | Apache-2.0 | Mostly image anomaly; the video model (AiVad) chains several models, too heavy. Not a theft classifier. | Skip |
| [GroundingDINO](https://github.com/IDEA-Research/GroundingDINO) | Apache-2.0 / **weights trained on Objects365** | Auto-labelling ("bag", "bottle") on the team Mac only, never shipped. Commercial use of its output is unclear. | Prefer Florence-2 |
| [Florence-2](https://huggingface.co/microsoft/Florence-2-large) | MIT / MIT | Auto-labelling boxes and captions on the team Mac (`base` 0.23B is much faster). Runs locally, so clips stay with us. | When we label shelf / bag boxes |
| [open_clip](https://github.com/mlfoundations/open_clip) | MIT / per checkpoint | Product matching for the shelf page. Only SigLIP / SigLIP2 (Apache-2.0) or LAION / DataComp (MIT); not OpenAI, MetaCLIP, Apple DFN. | Shelf phase |
| [scenic](https://github.com/google-research/scenic) | Apache-2.0 | JAX research code, hard to export. | Skip |
| [Label Studio](https://github.com/HumanSignal/label-studio) | Apache-2.0 (Community) | Run locally to mark clip events instead of typing `data/labels.csv`. Never the cloud version: footage stays local. | When staged recordings start |
| [datumaro](https://github.com/open-edge-platform/datumaro) | MIT | Dataset format conversion. | Only if we fine-tune a detector |
| [PyAV](https://github.com/PyAV-Org/PyAV) | BSD-3 (pip wheels bundle FFmpeg; check its build flags before shipping) | Not needed now: OpenCV already reads RTSP and can write alert clips. | If clip cutting without re-encoding is needed |

## Checked 2026-12-14: YOLO11 pose + XGBoost «suspicious» tutorial

A public tutorial project (11 files, no licence): YOLO11s-pose gives 17 body points per person, XGBoost labels the
34 numbers of **one frame** Normal or Suspicious. We ran it locally (kept out of git: `research/yolo11-suspicious/`).

Result on its own test clip, split by time: 98% on a random split, but that number is empty (neighbouring frames of
the same people sit in both halves). On the part it never saw, a man who only shops is red because every person in
the "suspicious" part of the video was labelled suspicious, and the woman who hides items is green while she does
it. Cause: one label per video instead of per person and moment, and body points as absolute image positions, so it
learns who stands where, not what they do.

| Part of the tutorial | Verdict | In our system |
|---|---|---|
| A learned classifier on pose numbers, XGBoost | **Taken** (idea; XGBoost is Apache-2.0) | `services/vision/train.py`, `action_model.py`, `landing/demo/action-model.js` |
| Dataset -> features -> train -> run pipeline | **Taken** (idea, rewritten) | `fetch_public.py` -> `train.py` -> `actions.json` -> `detect.py` and the demo |
| «Normal» / «Suspicious» label on each person | **Taken**, in Mongolian: «Хэвийн» / «Сэжигтэй» | demo person tags, `detect.py --show` (`labels.py`) |
| YOLO11 / `ultralytics` | Dropped: AGPL-3.0 | MediaPipe pose (Apache-2.0), RF-DETR for people |
| One frame, absolute positions | Dropped | 1.5 s windows, measured from the hips in torso lengths, mirrored so both hands look alike |
| One label per video, random train/test split | Dropped | Start and end of each theft in `labels.csv`; score on clips the model never saw |
| `cvzone`, the blur scripts, hard-coded paths | Dropped | Not needed |
| The code itself | Dropped: no licence, so nothing was copied | - |

The model is one more signal for the suspicion score, next to the zone rules; it does not replace them
(`docs/specs/suspicion-score.md`). Numbers: CLAUDE.md, "Action model".

Open question: CLAUDE.md plans RF-DETR fine-tuning on Colab. With real shop footage that is an outside service, which
our rule forbids: staged clips only, or train on a machine we control.
