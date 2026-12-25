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
  On top of the rules sits the learned action model: `action-model.json` (from `train.py --publish`) read by
  `action-features.js` / `action-model.js` / `action-watch.js`. It tags each person «Хэвийн» or «Сэжигтэй · AI NN%»
  and adds points to the suspicion score (`docs/specs/suspicion-score.md`); the place (халаас / өвөр / уут) still
  comes from the body zones. Suspicious moments are kept as short clips (`event-clips.js`). The page installs as
  an app (PWA: `manifest.webmanifest`, `sw.js` served at `/sw.js` by a rewrite in `landing/next.config.ts`).
- `landing/app/my-shop/`: the signed-in owner's page. With Clerk private metadata `storageShop` set, it lists that
  shop's theft / suspicious clips and newest shelf picture from Supabase (`docs/supabase-setup.md` section 4).
- `services/vision/`: Python service for an old laptop or mini PC next to the shop's DVR (most shops have no PC), reading RTSP from the DVR. RF-DETR Nano on OpenVINO (no torch at runtime),
  ByteTrack, the painted shelf zone, optional face watchlist (`faces.py`, `--watchlist`).
  Shelf zone (2026-12-19): `pick_zone.py` is a brush, the owner paints over the shelves (a box took the aisle in too);
  the file holds one outline per painted part and the zone is not drawn on the monitor picture. `shelf_change.py`:
  a painted part with 80%+ of its pixels changed (read twice, nobody in front) is logged as `shelf_changed` and alerts.
  `multi_cam.py` reads `threshold.txt` (points that count as theft, default 10; the shop is trying 13, where a reach
  plus a hiding sign is no longer enough without the action model). The browser demo stays at 10.
  Cloud option (no box in the shop): the DVR registers to our server over ISUP 5.0 (gateway not written yet, needs
  Hikvision's TPP SDK) and drops event clips in `inbox/`; `clip_worker.py` runs `detect.py --clip-start` on each,
  deletes clips with nothing suspicious, keeps the rest `--keep-days` 30; `dashboard.py` is the owner's page.
  `alerts.py` sends Telegram when `TELEGRAM_BOT_TOKEN`/`TELEGRAM_CHAT_ID` are set, popup only on a PC with a screen.
  Action model: `train.py` (labelled clips → model), `action_features.py` / `action_model.py` / `action_watch.py`
  (the same maths as the browser's `action-*.js`; `make_fixture.py` writes the test fixture both sides check),
  `fetch_public.py` (public dataset → `data/public/`), `web_clip.py` (clip → WebM a browser can play),
  `labels.py` (the «Хэвийн» / «Сэжигтэй» tags of `detect.py --show`). Windows: `windows/install.bat`, `run.bat`,
  `show.bat` (picture with the tags); a camera address of `0` is the PC's own webcam.
- Empty-shelf alerts (2026-12-15: the one feature the class project finishes first): `shelf.py` takes one snapshot
  from the DVR every 10 min (Hikvision `rtsp://USER:PASS@IP:554/Streaming/Channels/101`, or `0` = webcam), compares
  each named zone of `shelves.json` with `reference.png` (full shelf) and sends Telegram text + photo:
  «2. 2-р тавиур · Кока-Кола: дуусч байна (~20% үлдсэн)». Low must read twice (30 s apart), one message per shelf
  until it is restocked, dark frames skipped. `shelf_check.py` is the same maths as `landing/shelf/shelf-diff.js`;
  both check `landing/shelf/shelf-fixture.json` (rewrite: `SHELF_FIXTURE_WRITE=1 node --test landing/shelf/shelf-diff.test.js`).
  Setup: `shelf_setup.py <camera>` serves `shelf_setup.html` on 127.0.0.1:8765: live view (the DVR stream stays open while the page is watched, ~4 pictures/s), draw round each shelf by hand
  (`outline` points + its box `rect`; only pixels inside count, both sides), name it, pick how often to check (10 min .. 6 h, `every_min`), «Хадгалах» writes `shelves.json` + `reference.png`
  (the picture shown), «Одоо шалгах» runs the check once.
  Saved shelves stay hidden; a low one is painted red, on the page and in the Telegram photo.
  Setup.exe (`windows/setup.iss`, built by CI or `windows/build-installer.ps1`): embeddable Python 3.12 with
  `requirements-shelf.txt` wheels inside (no install, no pip), asks camera + Telegram, starts `windows/shelf-run.bat`
  at login, desktop «Тавиур тохируулах» = `windows/shelf-setup.bat`. shelf.py restarts itself when shelves are re-saved.
- Missed thefts (2026-12-21): `recorder.py <rtsp>` keeps the last 30 min of a camera in `buffer/` (10 s files named by start time; a file is readable only once closed);
  the bar under `camera_monitor.py`'s picture pauses and rewinds that buffer and saves a marked span with a label button;
  `mark.py <file> <start_s> <end_s> <label>` cuts the theft into `labeled/` + `labels.csv`, a dataset for `train.py --data`;
  `mark.py 13:28:41 13:28:44 <label>` takes the clock shown in the picture instead (`clock_ahead.txt`: seconds that clock runs ahead of the PC's).
  `detect.py --conceal-dwell-ms` tunes the hide time per site (default 400; the school's side-view camera runs 900).
  Per-site rule switches of `detect.py`, all off by default so `rules.py` stays in step with `rules.js`:
  `--own-body-first` (an empty hand on the own pocket or chest is not at the painted zone behind it),
  `--verify-shelf` (`shelf_proof.py`: a theft is reported only if the picture round the hand changed since before the person came, else `theft_dropped`),
  `--repick` (a hand still at the shelf after a `put_back` can pick the next item), `--hide-grace` (one picture read as
  "shelf" does not restart the hide time). `--boxes <dir>` logs the person boxes (`box_log.py`) so the monitor draws them on rewound pictures.
  School pilot camera (2026-12-21, side view, desk at hip height): runs `--repick --hide-grace --verify-shelf --conceal-dwell-ms 900`
  and not `--own-body-first`, which read a hand on the desk as "own pocket" so nothing was ever "picked" (8 staged thefts
  missed with it, 5 of those 8 caught without it on replay; one normal clip then alerts). Its 16 marked clips (14 thefts,
  2 normal) are on the Drive in `pilot-nest-2026-12-21/labeled/`, the model taught with them is `models/actions-2026-12-21d.json`
  (unseen clips, `detect.py` reader: 6 of those 14 thefts at bar 0.68; all 219 clips: 64 of 124 thefts, 4 of 95 normal clips alert).
- Suspect pictures (2026-12-24): with each theft `detect.py --suspects` (`suspect_face.py`, always on under `multi_cam.py`) saves the
  person's 1-3 clearest faces to `suspects/`, or the whole person («Тод царай олдсонгүй»). `camera_monitor.py` shows them under the
  theft; its button «Сэжигтний царай» enlarges the newest. They stay on the shop PC (not Telegram, owner's choice), 30 days. Only
  pixels the camera saw: no AI face restoration (GFPGAN, CodeFormer...), it can draw somebody else's face. A face that also lies
  in another person's box is skipped. For bigger faces put the camera in `main.txt`.
- Alert answers (2026-12-25): under each theft in `camera_monitor.py` the owner presses «✔ Зөв» / «✘ Буруу дохио»; `verdicts.py` appends to
  `verdicts.csv` on the shop PC (last answer counts), the list's top shows the share that was right. That is the pilot's real precision.
  A camera with no new picture for 60 s is listed as stopped, and `detect.py` stops the live picture when its analysis hangs.
- Footfall (2026-12-23, `docs/footfall.md`): `footfall_run.py` counts people crossing a painted line on one camera
  (RF-DETR + ByteTrack + supervision `LineZone`, feet anchor, 2 frames on the new side), separate from `detect.py`.
  ByteTrack starts a track at `--conf` (`footfall.make_tracker`): its 0.7 default left half the people untracked.
  Four numbers never added together: visible now with gender (`now-<cam>.json`), people passed (one row per track
  once unseen 3 s, any camera, `--line` optional), line crossings (every camera, e.g. `--role floor`
  for the 3rd floor) and shop entries ("in" on `--role entrance` cameras only). Perceived gender (male / female /
  unknown) from OMZ `age-gender-recognition-retail-0013` only when its files sit in `models/` (copied by hand);
  rows keep counts only, no picture, face or track id. `footfall_report.py` and the dashboard's `/footfall` page
  show any span by hour / day / month.
- `tools/`: `replay.mjs` (replay a demo recording), `score.mjs` (alerts vs marks).

## Checks (run before saying a task is done)

```bash
node --test landing/demo/*.test.js landing/shelf/*.test.js landing/app/my-shop/*.test.mjs tools/*.test.mjs
(cd landing && npm run lint && npm run build)
cd services/vision && .venv/bin/python -m unittest test_faces test_detect test_rules test_actions test_cloud test_action_model test_train test_updater test_shelf test_clips test_live_capture test_mark test_box_log test_shelf_proof test_footfall test_suspect_face test_multi_cam
```

On Windows the Python is `.venv/Scripts/python` (Git Bash) and `data/` is a plain folder unless you link it.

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

- `data/samples/`: clips. `data/out/`: outputs of scripts (`data/out/poses/`: the trainer's pose cache).
- `data/public/<name>/`: datasets with an open licence (`clips/` + `labels.csv`), fetched by `fetch_public.py`.
  `data/models/actions.json`: the action model from `train.py`.
- `data/labels.csv`: one row per labelled event, seconds from clip start:
  `file,start_s,end_s,label,note`. Labels: `pocket`, `chest`, `bag`, `normal`, `walkout`; `unsure` = not used.
  Only labelled rows are scored; mark the theft tightly (the seconds the item goes away), not the whole visit.
- Never send footage, face crops or watchlist photos to outside services (Gemini, web tools). The one exception is
  the team's own private Supabase project: shelf pictures (`cloud_upload.py`) and theft-watch clips (`clips.py`:
  8 s before to 8 s after an event, 10 pictures a second, a daily limit per camera). On only where the shop PC has
  `supabase.txt`, and only after the owner's written consent. Faces are not blurred.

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

## Action model (2026-12-14)

Idea taken from a public YOLO11-pose + XGBoost tutorial (`docs/research/open-source.md`), nothing copied: a learned
classifier on pose numbers, next to the zone rules. Boosted trees (XGBoost, train time only) on 137 numbers of a
1.5 s pose window (10 poses a second, measured from the hips in torso lengths, so place and size in the frame do
not matter), two classes `normal` / `suspicious`, saved as plain JSON and read with numpy (`action_model.py`) and
plain JS (`action-model.js`). Alert = 3 windows in a row above the bar, then 5 s rest. Both sides give the same
numbers on `landing/demo/action-fixture.json` (rewrite it with `make_fixture.py` after changing features, model or
watcher code).

```bash
cd services/vision
.venv/bin/python fetch_public.py            # once: the public clips -> data/public/mnnit-shoplifting/
.venv/bin/python train.py --publish         # data/models/actions.json (every dataset) + landing/demo/action-model.json
```

- Data: MNNIT Shoplifting 2022 (CC BY 4.0, credit in `docs/licenses.md`), 90 normal + 92 theft clips staged in a
  lab, plus the team's 21 internet shop clips in `data/samples/` (18 with a theft; no licence, so they stay in
  `data/models/actions.json`). `--publish` trains the demo's model, the one model file in git, on `data/public/`
  only. On the Drive, `samples (1)/drive_N.mp4` are the same files as MNNIT `theft-NNN.mp4`.
- Labels of the lab set: time spans marked by Narankhuu, hiding place from the team's labels (61 bag, 31 pocket).
  Tight spans matter: the team's spans are longer (median 8.8 s against 5.4 s, often from the clip's first
  second) and taught a model that caught 33-42 of 92 at the false-alert level where the tight spans caught 58-61.
- Train where you serve. The browser reads poses with MediaPipe video mode on the whole frame (`frame`),
  `detect.py` reads them inside the RF-DETR box one image at a time (`boxes`), and a model taught on one kind is
  weak on the other. Unseen clips, 3 splits, at most 4 of 90 normal clips alerting: taught on frame -> 54 of 92 on
  frame, 39 on boxes; taught on both -> 53 and 50. So `train.py` reads every clip both ways (`--poses`, cached in
  `data/out/poses/`, boxes take about 20 min for 200 clips) and saves one bar per reader (`alert.minProbFor`).
  The whole service on all 182 clips with models that never saw them (RF-DETR, ByteTrack, `--rate 5`): 30 of 92
  before, 46 of 92 after (bar 0.83; 3 and 6 of 90 normal clips alert).
- Shipped demo model, unseen clips: browser 59 of 92 thefts at bar 0.66, `detect.py` 46 of 92 at bar 0.83, 4 of 90
  normal clips alert (about 19 false alerts per hour of that footage). The same recipe scores 40-64 of 92
  depending on how the clips are split, so a difference under about 8 clips means nothing. Browser and Python
  agree: same model on 12 unseen clips, 5 of 8 thefts each, no normal clip alerting.
- It does not carry over to shop footage yet. Internet clips: at most 1 of 18 caught, whether taught on the lab
  set, on the 21 clips alone or on everything (adding them did not hurt the lab score: 52 against 54 of 92 over 6
  splits).
  The zone rules stay the main detector in a shop; the model needs our own recordings (training plan above).
- Tried and dropped: a model that names the place (52 against 59 of 92, and taught on the lab set it called 102
  of 121 pocket windows and 45 of 56 chest windows of the internet clips "bag"), so an alert's place comes from
  the body zones; smoothing the box poses (no gain); slowed copies of the clips (no gain).
- Demo score (threshold 10 = theft, 2026-12-16): the model alone gives 10 points when no shelf is drawn, 7 with a shelf (it then needs a reach or
  another signal). Public clips are MPEG-4 Part 2, which browsers refuse: `web_clip.py` makes WebM copies.

## Fixed: hiding in a hoodie pocket showed as normal (theft-1)

`data/samples/theft-1.mp4`, 3-6 s, side view: the hand held the snacks 0.2-0.6 torso *in front* of the body line
(hoodie pocket), outside the chest box, and jumped between pocket/chest/none so the dwell kept restarting. Also
zones mixed image-share x and y (portrait video: 56% too narrow; 16:9 CCTV: 1.78x too wide). Fix: zones sized in
pixels (`aspect`), side-view chest box reaches `sideReach` 0.3 torso toward the nose, pocket <-> chest is one dwell.
Replay (poses from Python MediaPipe lite with visibility): theft-1 alert at 5.2 s (main: none in 3-6 s). 0.5 fired at
3.7 s while the hand was still at the shelf, so 0.3. theft-2 (far overhead CCTV) is still missed by the rules.
Limit: from 2D pose, holding an item in front of the belly looks like hiding it; the pose-sequence model is the
long-term answer. Old recordings have no `cfg.aspect` and replay as square.
