# smart-store-cctv: shared context for Claude

Two team members run Claude Code on their own Macs. Each Claude's memory stays on its own machine, so shared
decisions live here and in PRs. Update this file in the PR that changes a decision.

- Reply in Mongolian; code, comments, commits and PRs in English. Follow `CONTRIBUTING.md` (branches, commits, never-commit list).
- Work on your own branch, `git pull` first, open a PR and ask the other person to review. Never push to someone else's branch.

## Layout

- `landing/`: the marketing page, a Next.js (TSX) app in `landing/app/` (`cd landing && npm install && npm run dev`).
  `landing/demo/` and `landing/shelf/` stay plain HTML; `scripts/sync-demos.mjs` copies them into `landing/public/`
  on `npm run dev` / `npm run build` so they are still served at `/demo/` and `/shelf/`. Vercel: Root Directory
  `landing`, framework Next.js (`landing/vercel.json`).
- `landing/demo/`: browser demo, MediaPipe pose + rules (shelf → pocket / chest / bag = suspicious).
  The «Видео файл» button runs a saved clip through the same rules; «Бичих» saves pose JSON for `tools/replay.mjs`.
- `services/vision/`: Python service for an old laptop or mini PC next to the shop's DVR (most shops have no PC), reading RTSP from the DVR. RF-DETR Nano on OpenVINO (no torch at runtime),
  ByteTrack, shelf `PolygonZone`, optional face watchlist (`faces.py`, `--watchlist`).
  Cloud option (no box in the shop): the DVR registers to our server over ISUP 5.0 (gateway not written yet, needs
  Hikvision's TPP SDK) and drops event clips in `inbox/`; `clip_worker.py` runs `detect.py --clip-start` on each,
  deletes clips with nothing suspicious, keeps the rest `--keep-days` 30; `dashboard.py` is the owner's page.
  `alerts.py` sends Telegram when `TELEGRAM_BOT_TOKEN`/`TELEGRAM_CHAT_ID` are set, popup only on a PC with a screen.
- `tools/`: `replay.mjs` (replay a demo recording), `score.mjs` (alerts vs marks).

## Checks (run before saying a task is done)

```bash
node --test landing/demo/*.test.js landing/shelf/*.test.js tools/*.test.mjs
(cd landing && npm run lint && npm run build)
cd services/vision && .venv/bin/python -m unittest test_faces test_detect
```

## Shared data: `data/` is the Google Drive folder `smart-store-data`

Footage, labels and trained models never go to git (customer faces, size). `data/` is a symlink to the shared
Drive folder, so both Macs see the same files. One-time link (Google Drive for desktop installed and signed in;
if the folder was shared with you, first "Add shortcut to My Drive"):

```bash
cd ~/smart-store-cctv
DRIVE="$(ls -d ~/Library/CloudStorage/GoogleDrive-*/My\ Drive/smart-store-data | head -1)"
[ -d data ] && [ ! -L data ] && rsync -a data/ "$DRIVE"/ && mv data data.local-backup
ln -s "$DRIVE" data
```

- `data/samples/`: clips. `data/out/`: outputs of scripts.
- `data/labels.csv`: one row per labelled event, seconds from clip start:
  `file,start_s,end_s,label,note`. Labels: `pocket`, `chest`, `bag`, `normal`, `walkout`.
- Never send footage, face crops or watchlist photos to outside services (Gemini, web tools).

## Measure a clip

```bash
cd services/vision
.venv/bin/python measure.py ../../data/samples/<clip>.mp4 --save ../../data/out/<clip>
```

Prints people per frame, track ids, ms per frame and tracks with a usable face. Same settings as `detect.py`.

## Decisions and results so far

- Deployment (2026-12-09): pilot on a mini PC (or the shop's POS PC) next to the DVR, running `services/vision`
  on RTSP over the shop LAN; footage stays in the shop, alerts go to Telegram. One box covers 1-2 cameras
  (`detect.py` reads one stream, RF-DETR ~190 ms/frame). Considered and set aside: cloud via ISUP 5.0 (needs an
  ISUP-capable DVR, footage leaves the shop; worker/dashboard in PR #42 kept for later) and a spare Android phone
  (full Kotlin app, Media3 RTSP is H.264 only, OEMs kill background apps, battery risk on 24/7 charge).
- Runtime has no torch and only Apache/MIT/BSD libraries (`ultralytics` is AGPL, removed). RF-DETR runs at f32:
  f16 found 6 of 18 people. INT8 found 0 people on an Apple CPU.
- Face watchlist: OpenCV's built-in YuNet (detect, MIT) + SFace (recognise, Apache-2.0) from opencv_zoo, replacing OMZ
  retail-0004/0095. Skip insightface (non-commercial weights). Face score 0.8: YuNet scores angled faces lower; on
  the sample clips every face >= 0.8 was real (same 5/1/1 face tracks as the old 0.9 OMZ). `--face-match 0.363`
  is the SFace authors' value, still untuned on shop footage. Quality gate: sharpness >= 40 and
  frontal >= 0.1 (drops motion blur and side profiles; face tracks on the sample clips 5/1/1 -> 3/0/1).
- Results on 2 internet store clips (Mac M2, 2 threads): RF-DETR ~190 ms/frame, so 5 frames/s barely fits; a
  weaker register PC needs `--rate 2-3`. ByteTrack switched ids often (37 ids for ~15-20 people). Overhead cameras
  give usable faces only near the camera; recognition needs an entrance camera at face height.
- Training plan: actions (pocket, chest, bag) are learnt from pose sequences, not from RF-DETR boxes. Staged
  recordings are fine: 50-100 per action, 5+ people, plus many `normal` clips. RF-DETR fine-tuning, if ever
  needed, runs on Colab (8 GB Macs are too small).

## Fixed: hiding in a hoodie pocket showed as normal (theft-1)

`data/samples/theft-1.mp4`, 3-6 s, side view: the hand held the snacks 0.2-0.6 torso *in front* of the body line
(hoodie pocket), outside the chest box, and jumped between pocket/chest/none so the dwell kept restarting. Also
zones mixed image-share x and y (portrait video: 56% too narrow; 16:9 CCTV: 1.78x too wide). Fix: zones sized in
pixels (`aspect`), side-view chest box reaches `sideReach` 0.3 torso toward the nose, pocket <-> chest is one dwell.
Replay (poses from Python MediaPipe lite with visibility): theft-1 alert at 5.2 s (main: none in 3-6 s). 0.5 fired at
3.7 s while the hand was still at the shelf, so 0.3. theft-2 (far overhead CCTV) is still missed by the rules.
Limit: from 2D pose, holding an item in front of the belly looks like hiding it; the pose-sequence model is the
long-term answer. Old recordings have no `cfg.aspect` and replay as square.
