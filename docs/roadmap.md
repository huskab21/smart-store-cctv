# Roadmap

## Phase 1 — Base system (2–3 weeks)

- [ ] List the store's cameras: brand / model, RTSP support, which ones face shelves.
- [ ] Choose the PC (CPU with AVX2; GPU or NPU optional).
- [ ] Run Frigate on one camera, record, draw zones (shelves, checkout, exit).
- [ ] Telegram notifications for events.
- [ ] Collect shelf photos (full / half / empty) and label them.
- [ ] Train the first empty-shelf model and alert when a shelf is empty.

## Phase 2 — Suspicious behaviour, rules first (1–2 months)

- [ ] Track each person with an ID across the store.
- [ ] Pose keypoints over time (sequences, not single frames).
- [ ] Rule: took an item at a shelf → did not pass checkout → went to exit ⇒ "check this" alert.
- [ ] Staff mark every alert as true / false; save the clip and the label.
- [ ] Measure false alarms per day.

## Phase 3 — Our own model

- [ ] Train a small sequence model (e.g. PYSKL / ST-GCN) on the labelled clips.
- [ ] Compare it with the rules on real numbers before switching.

## Later / optional

- Face watchlist (Frigate face recognition). Only after a legal check: biometric data is sensitive under Mongolia's personal data law.
