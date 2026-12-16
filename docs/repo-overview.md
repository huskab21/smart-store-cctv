# Repo overview (huskab21/smart-store-cctv)

Every file in git with its size and the first line of its own description (docstring, header comment or
title). Generated from `git ls-files`; regenerate after big changes.

## (root)

| File | Size | What it is |
|---|---:|---|
| `.env.example` | 212 B |  |
| `.gitattributes` | 21 B |  |
| `.gitignore` | 1.4 KB |  |
| `CLAUDE.md` | 13.0 KB | smart-store-cctv: shared context for Claude |
| `CONTRIBUTING.md` | 635 B | Contributing |
| `LICENSE` | 1.1 KB |  |
| `README.md` | 5.6 KB | smart-store-cctv |
| `package-lock.json` | 101 B |  |

## .github

| File | Size | What it is |
|---|---:|---|
| `.github/workflows/windows-installer.yml` | 2.8 KB | WaitForExit, not Start-Process -Wait: that also waits for anything the process started. |

## docs

| File | Size | What it is |
|---|---:|---|
| `docs/interviews/guide.md` | 2.1 KB | Store-owner interview guide |
| `docs/landing-nextjs.md` | 5.3 KB | Landing page: Next.js rebuild (2026-12-08) |
| `docs/licenses.md` | 4.7 KB | Third-party code and licence rules |
| `docs/pilot/consent.md` | 7.4 KB | Дэлгүүрийн камерын ухаалаг системийн туршилт ба зөвшөөрлийн баримт бичиг |
| `docs/pilot/laptop-setup.md` | 4.2 KB | Pilot on the shop's own laptop (Windows) |
| `docs/pilot/recording-session.md` | 5.1 KB | Туршилтын бичлэгийн өдөр (найзуудтайгаа, ~1 цаг) |
| `docs/pilot/shop-pc-setup-2026-12-16.md` | 8.2 KB | Дэлгүүрийн компьютерийн тохиргоо, 2026-12-16 (Claude Code-той хийсэн ажлын тэмдэглэл) |
| `docs/research/open-source.md` | 8.1 KB | Open-source research |
| `docs/roadmap.md` | 2.2 KB | Roadmap |
| `docs/specs/suspicion-score.md` | 10.7 KB | Suspicion Score Spec (`docs/specs/suspicion-score.md`) |
| `docs/supabase-setup.md` | 2.4 KB | Supabase: shelf pictures for training |
| `docs/training-log-2026-12-09.md` | 7.2 KB | Загвар сургалтын тэмдэглэл — 2026-12-09 |

## landing

| File | Size | What it is |
|---|---:|---|
| `landing/.gitignore` | 258 B |  |
| `landing/eslint.config.mjs` | 483 B |  |
| `landing/next.config.ts` | 586 B |  |
| `landing/package-lock.json` | 215.0 KB |  |
| `landing/package.json` | 601 B |  |
| `landing/tsconfig.json` | 700 B |  |
| `landing/vercel.json` | 31 B |  |

## landing/app

| File | Size | What it is |
|---|---:|---|
| `landing/app/_components/BackgroundVideo.tsx` | 853 B | Dimmed CCTV clip playing behind every section (YouTube, muted, looped). |
| `landing/app/_components/CameraLens.tsx` | 1.1 KB | Animated camera lens: rotating rings, radar-like sweep, REC badge, detection boxes. |
| `landing/app/_components/ContactForm.tsx` | 1.6 KB |  |
| `landing/app/_components/InkCard.tsx` | 4.6 KB |  |
| `landing/app/_components/ScrollReveal.tsx` | 941 B |  |
| `landing/app/_components/Shield.tsx` | 2.9 KB |  |
| `landing/app/_components/Sidebar.tsx` | 9.6 KB |  |
| `landing/app/_components/SiteHeader.tsx` | 2.7 KB |  |
| `landing/app/_components/WheelDebug.tsx` | 1.5 KB |  |
| `landing/app/_components/cssVars.ts` | 218 B |  |
| `landing/app/favicon.ico` | 14.7 KB |  |
| `landing/app/globals.css` | 33.8 KB |  |
| `landing/app/layout.tsx` | 1.4 KB |  |
| `landing/app/page.tsx` | 20.0 KB |  |

## landing/demo

| File | Size | What it is |
|---|---:|---|
| `landing/demo/action-features.js` | 11.6 KB | Pose-sequence features, version 2, for the tree model in action-model.json. Pure: no DOM, no MediaPipe. |
| `landing/demo/action-features.test.js` | 3.5 KB | Run: node --test landing/demo/*.test.js |
| `landing/demo/action-fixture.json` | 89.7 KB |  |
| `landing/demo/action-fixture.test-helper.js` | 1.9 KB | Shared by the action-*.test.js files: reads action-fixture.json (made by services/vision/make_fixture.py), |
| `landing/demo/action-model.js` | 7.4 KB | The action model: boosted trees kept as plain JSON (action-model.json), written by services/vision/train.py. |
| `landing/demo/action-model.json` | 374.9 KB |  |
| `landing/demo/action-model.test.js` | 4.5 KB | Run: node --test landing/demo/*.test.js |
| `landing/demo/action-watch.js` | 3.8 KB | One person's poses -> the action model's verdict, frame by frame. Pure: no DOM. |
| `landing/demo/action-watch.test.js` | 2.7 KB | Run: node --test landing/demo/*.test.js |
| `landing/demo/body-signals.js` | 4.2 KB | Pure body-posture rules (shelf loitering and crouching): no DOM, no MediaPipe. |
| `landing/demo/body-signals.test.js` | 3.0 KB |  |
| `landing/demo/camera.js` | 764 B | Live phone camera as the video source. |
| `landing/demo/clip-view.js` | 10.2 KB | Event clips in the page: grabs small JPEG frames (video + overlay), and shows each suspicious moment as a |
| `landing/demo/draw.js` | 6.2 KB | Draws zones, skeleton and hand points on the overlay canvas. |
| `landing/demo/event-clips.js` | 2.4 KB | Short clips around suspicious moments: a rolling buffer of recent frames, and for each event the frames |
| `landing/demo/event-clips.test.js` | 2.3 KB | Run: node --test landing/demo/*.test.js |
| `landing/demo/head-turn.js` | 2.7 KB | Pure head-turn rule (docs/specs/suspicion-score.md): repeated left/right nose swings, measured |
| `landing/demo/head-turn.test.js` | 2.1 KB |  |
| `landing/demo/icons/icon-192.png` | 10.7 KB |  |
| `landing/demo/icons/icon-512.png` | 30.0 KB |  |
| `landing/demo/index.html` | 7.5 KB |  |
| `landing/demo/install.js` | 1.3 KB | Install as an app: Chrome and Edge (Windows, Android) offer it once a service worker and a manifest are there. |
| `landing/demo/main.js` | 11.7 KB | Phone-camera demo: pick from shelf -> hand to pocket / chest / bag => SUSPICIOUS. |
| `landing/demo/manifest.webmanifest` | 857 B |  |
| `landing/demo/messages.js` | 2.6 KB | Mongolian text for rule events, shared by the live demo log. |
| `landing/demo/messages.test.js` | 1.8 KB | Run: node --test landing/demo/*.test.js |
| `landing/demo/pipeline.js` | 3.9 KB | One video frame through the rules: shared by the browser demo and the Node replay tool. |
| `landing/demo/pipeline.test.js` | 2.8 KB | Run: node --test landing/demo/*.test.js |
| `landing/demo/recorder.js` | 5.3 KB | Continuous recorder: every frame's pose + zones + events (JSON), plus the camera video. |
| `landing/demo/rules.js` | 10.2 KB | Pure rules for the concealment demo: no DOM, no MediaPipe. |
| `landing/demo/rules.test.js` | 7.6 KB | Run: node --test landing/demo/rules.test.js |
| `landing/demo/score-meter.js` | 1.5 KB | Live suspicion score badge on the video (top right) and the Mongolian text for score alerts. |
| `landing/demo/score.js` | 3.4 KB | Per-person suspicion score (docs/specs/suspicion-score.md): signals add points inside a sliding |
| `landing/demo/score.test.js` | 2.9 KB |  |
| `landing/demo/shelf-confirm.js` | 4.7 KB | Shelf confirmation for a suspicious event: did an item really leave the shelf? |
| `landing/demo/shelf-confirm.test.js` | 4.2 KB | Run: node --test landing/demo/*.test.js |
| `landing/demo/shelf-watch.js` | 2.0 KB | Live shelf check for the demo: grabs small grayscale frames from the video and runs |
| `landing/demo/style.css` | 5.7 KB |  |
| `landing/demo/suspect-match.js` | 4.8 KB | Pure parts of suspect matching: where to crop the face and clothes, and how close two people are. |
| `landing/demo/suspect-match.test.js` | 2.2 KB |  |
| `landing/demo/suspects.js` | 7.9 KB | «Сэжигтэн нэмэх»: save the face and clothes of the person on screen, then flag them when seen again. |
| `landing/demo/suspicion.js` | 2.2 KB | One person's suspicion score per frame: body signals + head turns + hand rule events + action model -> score. |
| `landing/demo/suspicion.test.js` | 2.2 KB |  |
| `landing/demo/sw.js` | 2.3 KB | Service worker: lets the demo be installed as an app (Windows, Android) and open without internet. |
| `landing/demo/tracks.js` | 6.5 KB | Several people in one frame: each detected pose is matched to a track by its body centre, and |
| `landing/demo/tracks.test.js` | 5.0 KB | Run: node --test landing/demo/*.test.js |
| `landing/demo/ui.js` | 6.7 KB | UI helpers: drawing zones with touch/mouse, saved zones, status badge and event log. |
| `landing/demo/vision.js` | 3.3 KB | Loads MediaPipe Tasks Vision (Apache-2.0) from jsDelivr and wraps the two models we use. |

## landing/scripts

| File | Size | What it is |
|---|---:|---|
| `landing/scripts/sync-demos.mjs` | 790 B | Next.js only serves static files from public/, so copy the plain-HTML demos there before dev/build. |

## landing/shelf

| File | Size | What it is |
|---|---:|---|
| `landing/shelf/index.html` | 3.8 KB |  |
| `landing/shelf/main.js` | 7.7 KB | Empty-shelf check page: the owner draws shelf zones, takes a photo of the full shelf, then |
| `landing/shelf/shelf-diff.js` | 9.3 KB | Pure empty-shelf check (roadmap Phase 1): compares each shelf zone of a new snapshot with a |
| `landing/shelf/shelf-diff.test.js` | 7.5 KB |  |
| `landing/shelf/shelf-fixture.json` | 25.4 KB |  |
| `landing/shelf/shelf.css` | 345 B |  |
| `landing/shelf/view.js` | 4.1 KB | Canvas helpers for the shelf check page: draw the camera or photo (cropped to 4:3), grab a small |

## services/vision

| File | Size | What it is |
|---|---:|---|
| `services/vision/action_features.py` | 9.9 KB | Pose-sequence features, version 2, for the tree model in actions.json. Pure numpy, no models. |
| `services/vision/action_model.py` | 6.4 KB | The action model: boosted trees kept as plain JSON (actions.json) and read with numpy alone. |
| `services/vision/action_watch.py` | 7.1 KB | Live use of the action classifier from train.py inside detect.py. |
| `services/vision/actions.py` | 2.8 KB | Pose-sequence features for the action classifier (pocket / chest / bag / normal). Pure numpy, no models. |
| `services/vision/alerts.py` | 3.1 KB | Tell the shop about an event: Telegram when it is set up, and a red popup with a sound on a PC with a screen. |
| `services/vision/camera_monitor.py` | 9.2 KB | Хяналтын дэлгэц: what the theft watch sees on every camera, on one screen. |
| `services/vision/camera_viewer.py` | 8.8 KB | Камер үзэгч: the shop DVR's cameras full screen, with big buttons to switch camera. |
| `services/vision/clip_worker.py` | 4.6 KB | Cloud worker: runs detect.py on each event clip the ISUP gateway drops, keeps only suspicious clips. |
| `services/vision/cloud_upload.py` | 5.9 KB | Training data to Supabase Storage: each shelf check's picture plus a JSON of what the check read. |
| `services/vision/dashboard.py` | 6.9 KB | Owner's web page: suspicious clips from clip_worker.py, newest first, with a "theft / false alarm" button. |
| `services/vision/detect.py` | 19.4 KB | Smallest vision prototype: person detection + ByteTrack + a shelf PolygonZone. |
| `services/vision/detector.py` | 2.3 KB | RF-DETR Nano person detector on OpenVINO (no torch at runtime) and a cheap motion gate. |
| `services/vision/draw_zones.py` | 1.8 KB | Draws the shelf zone of each camera in cameras.txt, one window after another (pick_zone.py). |
| `services/vision/export_model.py` | 553 B | Run once on the team PC (needs torch + rfdetr): export RF-DETR Nano to OpenVINO IR. |
| `services/vision/faces.py` | 4.5 KB | Watchlist face matching with OpenCV's built-in YuNet + SFace (opencv_zoo, MIT / Apache-2.0, no torch). |
| `services/vision/fetch_public.py` | 6.2 KB | Download the public MNNIT shoplifting clips into data/public/mnnit-shoplifting/clips/. |
| `services/vision/fisheye.py` | 5.6 KB | Unwrap a ceiling 360° fisheye picture (e.g. UniFi AI 360) into two upright panorama strips. |
| `services/vision/labels.py` | 1.9 KB | Person labels for the detect.py --show window: «Хэвийн» / «Сэжигтэй» like the browser demo. |
| `services/vision/make_fixture.py` | 8.0 KB | Write landing/demo/action-fixture.json: made-up poses with the numbers the Python and the browser code must |
| `services/vision/make_update.py` | 2.6 KB | Team side (Mac, cloud or Windows): pack the shop app, and a newly trained model, into an update for updater.py. |
| `services/vision/measure.py` | 4.3 KB | Measure one clip: people found, track ids, speed per frame and usable faces. |
| `services/vision/multi_cam.py` | 4.6 KB | Theft watch on several DVR channels: one detect.py per camera, each restarted 10 s after it stops. |
| `services/vision/pick_screen.py` | 1.6 KB | Choose the part of the screen that shows the camera (for browser-only cameras, e.g. UniFi Stream Sharing). |
| `services/vision/pick_zone.py` | 4.2 KB | Draw the shelf zone on one camera frame and save it for detect.py --zone. |
| `services/vision/poses.py` | 2.5 KB | MediaPipe Pose Landmarker lite on one person's box (Apache-2.0, no torch). Same model as the browser demo. |
| `services/vision/requirements-export.txt` | 106 B | Team PC only: export the model once with export_model.py. |
| `services/vision/requirements-shelf.txt` | 242 B | The Python inside the Windows installer (Setup.exe): only what shelf.py and shelf_setup.py need. |
| `services/vision/requirements-train.txt` | 261 B | Team PC only: train the action classifier with train.py. Not needed on the cash-register PC. |
| `services/vision/requirements.txt` | 182 B | Runtime on the cash-register PC: no torch. |
| `services/vision/rules.py` | 7.9 KB | Concealment rules, ported from landing/demo/rules.js (PR #38 version): shelf -> pocket / chest / bag = suspicious. |
| `services/vision/score.py` | 3.1 KB | Per-person theft score, ported from landing/demo/score.js: signals add points inside a 30 s window and |
| `services/vision/screen.txt` | 24 B |  |
| `services/vision/screen_source.py` | 5.3 KB | Read a part of the screen as if it were a camera, for detect.py / pick_zone.py. |
| `services/vision/shelf.py` | 10.8 KB | Empty-shelf alerts on the shop PC: every few minutes one snapshot from the DVR, each named shelf zone is |
| `services/vision/shelf_check.py` | 6.6 KB | Empty-shelf check: the same maths as landing/shelf/shelf-diff.js, so the browser page and the shop PC agree. |
| `services/vision/shelf_setup.html` | 11.5 KB |  |
| `services/vision/shelf_setup.py` | 9.2 KB | Shelf setup page on this PC: shows the camera picture, the owner drags a box round each shelf and types the |
| `services/vision/test-zone.json` | 135 B |  |
| `services/vision/test_action_model.py` | 8.6 KB | The pose-sequence model path: features, resampler, tree reader and watcher against the shared fixture. |
| `services/vision/test_actions.py` | 1.8 KB |  |
| `services/vision/test_cloud.py` | 5.0 KB |  |
| `services/vision/test_cloud_upload.py` | 4.0 KB | cloud_upload.py without the internet: config parsing, the queue, and what one check sends. |
| `services/vision/test_detect.py` | 6.4 KB |  |
| `services/vision/test_faces.py` | 2.8 KB |  |
| `services/vision/test_live_capture.py` | 2.1 KB | screen_source.LiveCapture with a fake camera: a slow reader gets the newest frame, never a backlog. |
| `services/vision/test_multi_cam.py` | 1.6 KB | multi_cam.py without cameras: URLs per channel, cameras.txt, rate.txt and the detect.py command. |
| `services/vision/test_rules.py` | 4.4 KB | Same cases as landing/demo/rules.test.js, so the Python port stays in step with the demo. |
| `services/vision/test_score.py` | 2.6 KB | score.py: the same cases as landing/demo/score.test.js, so Python and the browser score alike. |
| `services/vision/test_shelf.py` | 8.6 KB |  |
| `services/vision/test_train.py` | 4.9 KB | The parts of train.py that decide scores and alerts (no video, no model needed). |
| `services/vision/test_updater.py` | 3.9 KB | updater.py applies a release safely: checks the hash, never touches the shop's own files, backs up what it replaces. |
| `services/vision/train.py` | 28.5 KB | Train the action classifier from labelled clips. |
| `services/vision/updater.py` | 7.6 KB | Keeps the shop PC up to date: new code and a newly trained model come from the project's latest GitHub release. |
| `services/vision/web_clip.py` | 1.9 KB | Re-encode clips so a browser can play them with the demo's «Видео файл» button. |

## services/vision/windows

| File | Size | What it is |
|---|---:|---|
| `services/vision/windows/build-installer.ps1` | 2.3 KB | Builds dist\Smart-Store-Vision-Setup.exe on Windows: the embeddable Python with the shelf packages goes in |
| `services/vision/windows/check.bat` | 833 B | One-click check on the shop PC: how fast it analyses the camera, and whether Telegram works. |
| `services/vision/windows/install.bat` | 1.7 KB | One-time setup on the shop laptop. Double-click it, or run windows\install.bat. Safe to run again. |
| `services/vision/windows/monitor.bat` | 180 B | ????????? ???????: every watched camera with the theft watch's boxes, labels and theft list. |
| `services/vision/windows/run-all.bat` | 367 B | Theft watch on every camera in cameras.txt (multi_cam.py). Starts at login from the Startup folder. |
| `services/vision/windows/run.bat` | 764 B | Keeps detect.py running: when it stops (stream dropped, DVR rebooted, crash) it starts again after 10 s. |
| `services/vision/windows/setup.iss` | 4.5 KB | CI (.github/workflows/windows-installer.yml) puts the embeddable Python with its packages in ..\build\python first. |
| `services/vision/windows/shelf-run.bat` | 908 B | Keeps shelf.py (empty-shelf alerts) running: when it stops (DVR off, crash, shelves re-saved) it starts again in 10 s. |
| `services/vision/windows/shelf-setup.bat` | 411 B | «Тавиур тохируулах» on the desktop: opens the shelf setup page (http://127.0.0.1:8765) in the browser. |
| `services/vision/windows/show.bat` | 1.2 KB | Opens a window with the camera picture, the shelf zone and a label on every person: normal or suspicious |
| `services/vision/windows/telegram-env.bat` | 230 B | Reads telegram.txt (line 1 bot token, line 2 chat id) into the variables alerts.py reads. Missing file = Telegram off. |
| `services/vision/windows/uninstall.bat` | 219 B | Stops starting at login. Close the minimised run.bat window to stop it now. |
| `services/vision/windows/zone-draw.bat` | 236 B | Draw the theft-watch shelf zone on camera 1. Saved to zone-new.json; Claude swaps it in. |
| `services/vision/windows/zones-all.bat` | 183 B | Draw the shelf zone of each camera with none yet (draw_zones.py). Add --all to redraw every camera. |

## tools

| File | Size | What it is |
|---|---:|---|
| `tools/replay.mjs` | 11.4 KB |  |
| `tools/replay.test.mjs` | 2.8 KB | Run: node --test tools/*.test.mjs |
| `tools/score.mjs` | 1.6 KB | Scores replayed alerts against human marks (taps on «Тэмдэглэх» while recording staged events). |
| `tools/score.test.mjs` | 1.1 KB |  |
