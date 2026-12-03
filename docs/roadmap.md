# Roadmap

## Target setup

Most small stores in Mongolia have a **DVR** and a **cashier PC**:
- The PC runs Windows with average specs and runs the POS program.
- It is on while the store is open and has internet.

We install one small background program on that PC. No new hardware.

```
Cameras ─▶ DVR ──(same router)──▶ Cashier PC (our small app) ──(internet)──▶ Telegram
                                     └─ POS keeps running as before
```

Rules for the app:
- Light: a few snapshots, never continuous video.
- Outbound only: no open ports, no VPN.
- It never touches POS data.

## Phase 1 — Empty-shelf MVP (Weeks 2–4)

- [ ] Get a snapshot from the DVR per channel (HTTP snapshot API, or one frame from RTSP).
- [ ] Owner marks shelf zones once (simple setup page).
- [ ] Every 10–15 min: compare each zone with the last snapshot (pixel diff, free).
- [ ] Only for changed zones: ask a vision AI model "is this shelf empty?".
- [ ] Telegram alert with the photo: "Shelf 3 looks empty".
- [ ] Package as a Windows installer (`.exe`), starts with the PC, runs in the background.
- [ ] Pilot in one store; count correct / wrong alerts.

## Phase 1b — Own shelf model (later, if AI cost or accuracy needs it)

- [ ] Collect shelf photos (full / half / empty) and label them.
- [ ] Train a small detector (YOLOX / RTMDet) that runs on the cashier PC.

## Phase 2 — Suspicious behaviour, rules first (1–2 months)

Needs continuous video, too heavy for the cashier PC: a separate small box (mini PC) with Frigate.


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
