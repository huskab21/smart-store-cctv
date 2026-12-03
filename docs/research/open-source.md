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
