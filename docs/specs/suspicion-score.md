# Suspicion Score Spec (`docs/specs/suspicion-score.md`)

Per-person suspicion scoring for staff-reviewed alerts, sitting on top of the per-hand rules in `landing/demo/rules.js` and `landing/demo/pipeline.js`. Alerts mean "staff should check this clip", not proof of theft.

## 1. Inputs

- **Pose landmarks** (normalised `0..1` MediaPipe image coordinates, `{x, y, visibility}`):
  - Already in `LM` (`landing/demo/rules.js`): `L_SHOULDER` (`11`), `R_SHOULDER` (`12`), `L_WRIST` (`15`), `R_WRIST` (`16`), `L_INDEX` (`19`), `R_INDEX` (`20`), `L_HIP` (`23`), `R_HIP` (`24`).
  - Needed additions to `LM`: `NOSE` (`0`) for head turning; `L_KNEE` (`25`), `R_KNEE` (`26`) for crouch.
  - Note: `packLandmarks` and `unpackLandmarks` in `landing/demo/pipeline.js` currently keep indices `FIRST_KEPT = 11` through `LAST_KEPT = 26`, which already includes knees (`25..26`) but drops `NOSE` (`0`). Recordings must extend packed landmarks (or add a separate field) to include index `0`.
- **Body zones** (from `bodyZones` in `landing/demo/rules.js`): `pockets` (circles below hips) and `chest` (shrunk torso box). Waist is covered by the upper `pockets` / lower `chest` overlap unless a dedicated waist band is added later.
- **Scene zones** (`Rect | null`, `{x1, y1, x2, y2}`):
  - Existing in `ZoneRow` (`landing/demo/recorder.js`) and `stepFrame`: `shelf`, `bag` (plus per-frame auto-detected `FrameRow.b`).
  - New in `ZoneRow` and `stepFrame`: `checkout` (`Rect | null`), `exit` (`Rect | null`).
- **Person anchor**: `hipCentre` (already computed in `landing/demo/pipeline.js`) for `shelf` loitering, `checkout`, and `exit` occupancy, plus `handPoint` for shelf reach.

## 2. Signals and Points

| Signal key | Condition | Points | Notes |
| --- | --- | --- | --- |
| `shelf_reach` | Hand (`handPoint`) dwells in `shelf` (`stepHand` emits `picked`) | `+3` | Uses `DEFAULTS.shelfDwellMs` (`300` ms) |
| `shelf_to_conceal` | `stepHand` emits `suspicious` (`shelf` -> `pocket`/`chest`/`bag`) and the conceal happens within `concealWindowMs` (`3000` ms) of the pick | `+7` | Replaces direct alert on today's `suspicious` event |
| `shelf_loiter` | `hipCentre` stays inside `shelf` (or expanded shelf margin) continuously `> loiterMs` (`20_000` ms) | `+3` | Resets when `hipCentre` leaves shelf area |
| `head_turn` | Repeated `NOSE.x` swings: `>= headTurnMinSwings` direction reversals of amplitude `>= headTurnAmpRatio * shoulderWidth` inside `headTurnWindowMs` | `+3` | Needs `NOSE` (`0`) with `visibility >= minVisibility` |
| `crouch` | `avgHipY` drops near `avgKneeY` (`(avgKneeY - avgHipY) <= crouchHipKneeRatio * torsoHeight`) for `>= crouchDwellMs` | `+3` | Torso height from `bodyZones` (`ls/rs` to `lh/rh`) |
| `exit_no_checkout` | `hipCentre` enters `exit` for `>= exitDwellMs` while `visitedCheckout === false` (and `sawShelfInteraction === true`) | `+7` | `visitedCheckout` latches `true` once `hipCentre` dwells in `checkout` for `>= checkoutDwellMs` |
| `model_conceal` | The action model fires (`stepAction` in `landing/demo/action-watch.js`) while a shelf is drawn | `+7` | Not enough alone: needs `shelf_reach` or another signal, because the model cannot see the item or the shelf |
| `model_alone` | The action model fires and no shelf is drawn | `+10` | The model is the only detector then, so it alerts on its own |

The action model (added 2026-12-14) is boosted trees on 1.5 s windows of one person's pose
(`landing/demo/action-features.js`, trained by `services/vision/train.py`, shipped as `landing/demo/action-model.json`).
It fires after `alert.hits` windows in a row reach `alert.minProb`, then rests `alert.cooldownS`; the three values are
stored in the model file, chosen by the trainer on clips the model never saw. A two-class model only says
"hiding movement": the place in the log line (халаас / өвөр / уут) is the body zone a hand was in during the last 2 s.

## 3. Window, Decay, and Cooldown Rules

- **Sliding window (`scoreWindowMs = 30_000` ms)**: `Tracker` keeps a list of active signal entries `{ signal, points, t }`. Before scoring each frame at `now`, prune entries with `now - entry.t > scoreWindowMs` (step expiry at 30 s; no continuous linear decay).
- **Per-signal deduplication (`signalCooldownMs = 10_000` ms)**: Each `signal` key can add points at most once per `signalCooldownMs` (and continuous states like `crouch` or `shelf_loiter` must exit or wait out `signalCooldownMs` before re-scoring), so one sustained crouch cannot stack to `>= 10`.
- **Alert trigger (`alertThreshold = 10`)**: 10 points or more is counted as theft and alerts; under 10 nothing is reported as theft (owner's rule, 2026-12-16). The points were the 1 / 3 / 4 scale with threshold 4, moved to 3 / 7 / 10 so every alert decision stays the same. When `sum(activeEntries.points) >= alertThreshold` and `now >= tracker.alertCooldownUntil`, emit a person-level `alert` event and set `tracker.alertCooldownUntil = now + alertCooldownMs`.
- **Alert cooldown (`alertCooldownMs = 20_000` ms)**: Suppresses duplicate alerts for the same incident while staff review the clip; signals continue pruning normally.
- **Person reset**: On `PERSON_JUMP` (`> 0.25` hip centre jump in `landing/demo/pipeline.js`), reset `hands`, score entries, `visitedCheckout`, `sawShelfInteraction`, and signal timers via `createTracker(now)`.
- **Staff feedback loop**: Each alert sends a `10 s` clip (`clipDurationMs = 10_000`). Staff mark each clip `correct` or `false` (`docs/roadmap.md`, Phase 2); `alertThreshold` and weights are tuned from labelled clips using `tools/replay.mjs`.

## 4. Config Keys and Defaults

Extends `DEFAULTS` in `landing/demo/rules.js` (so `tools/replay.mjs --set key=value` works uniformly):

| Key | Default | Meaning |
| --- | --- | --- |
| `scoreWindowMs` | `30000` | Sliding window for summing signal points |
| `alertThreshold` | `10` | Minimum window score to emit an alert |
| `alertCooldownMs` | `20000` | Minimum time between alerts (initial guess; unsure until store test) |
| `signalCooldownMs` | `10000` | Per-signal refractory period |
| `clipDurationMs` | `10000` | Total length of clip attached to an alert |
| `clipPreMs` | `7000` | Pre-alert clip buffer (`clipDurationMs - clipPreMs` post-alert; unsure on exact split) |
| `concealWindowMs` | `3000` | Max `now - holdingSince` for `shelf_to_conceal` (`+7`) |
| `loiterMs` | `20000` | Continuous dwell in `shelf` area for `shelf_loiter` |
| `headTurnWindowMs` | `5000` | Window for counting nose-x swings (unsure until store test) |
| `headTurnMinSwings` | `3` | Reversals needed for `head_turn` (unsure until store test) |
| `headTurnAmpRatio` | `0.25` | Min swing as fraction of shoulder width (unsure until store test) |
| `crouchHipKneeRatio` | `0.35` | Max `(kneeY - hipY) / torso` for `crouch` (unsure until store test) |
| `crouchDwellMs` | `400` | Min dwell in crouch pose (unsure until store test) |
| `checkoutDwellMs` | `500` | Min dwell in `checkout` to latch `visitedCheckout` (unsure) |
| `exitDwellMs` | `300` | Min dwell in `exit` to fire `exit_no_checkout` (unsure) |
| `ptsShelfReach` | `3` | Points for `shelf_reach` |
| `ptsShelfConceal` | `7` | Points for `shelf_to_conceal` |
| `ptsShelfLoiter` | `3` | Points for `shelf_loiter` |
| `ptsHeadTurn` | `3` | Points for `head_turn` |
| `ptsCrouch` | `3` | Points for `crouch` |
| `ptsExitNoCheckout` | `7` | Points for `exit_no_checkout` |
| `ptsModelConceal` | `7` | Points for `model_conceal` |
| `ptsModelAlone` | `10` | Points for `model_alone` |

## 5. Event JSON Shape (`landing/demo/recorder.js`)

Extends `recording-<stamp>.json` (`version: 2`, while keeping `version: 1` readable in `tools/replay.mjs`):

- `ZoneRow`: `{ t: number, shelf: Rect | null, bag: Rect | null, checkout?: Rect | null, exit?: Rect | null }`.
- `EventRow` keeps `{ t, side, type, place? }` for existing `stepHand` events (`side: 'left' | 'right'`), and adds person-level rows (`side: 'person'`):

```json
{
  "t": 42150,
  "side": "person",
  "type": "score_signal",
  "signal": "crouch",
  "points": 1,
  "score": 2
}
```

```json
{
  "t": 44800,
  "side": "person",
  "type": "alert",
  "score": 5,
  "signals": ["shelf_reach", "crouch", "shelf_to_conceal"],
  "clip": { "startMs": 37800, "endMs": 47800 },
  "label": "correct"
}
```

`label` (`"correct" | "false"`) is optional at capture time and filled in after staff review (or stored in a `labels` ground-truth list for offline evaluation).

## 6. Measuring Recall and False Alarms/Hour in `tools/replay.mjs`

- `validate` accepts `version` `1` or `2` and optional `checkout` / `exit` in `ZoneRow`.
- Ground truth = `marks: [{t}]` in the recording: a helper taps «Тэмдэглэх» at each staged concealment (PR #12).
- `replay` collects replayed `alert` events and calls `scoreAlerts` in `tools/score.mjs`: each mark takes one alert within `MARK_WINDOW` (−3 s / +3 s).
- **Recall**: `matchedPositives / totalGroundTruthPositives` (printed when recording contains labelled positives).
- **False alarms per hour**: `unmatchedReplayedAlerts / hours`, where `hours = lastT / 3_600_000` (extending today's `(alerts / hours)` line in `tools/replay.mjs`; on clean unlabelled store footage, `unmatchedReplayedAlerts === alerts`).
- `--set <key>=<value>` sweeps `alertThreshold` and signal weights against labelled recordings to plot the recall vs. false-alarms/hour trade-off.

## 7. Open Questions

1. **Landmark packing**: Should `packLandmarks` (`landing/demo/pipeline.js`) prepend `NOSE` (`0`) under `version: 2`, or store `nose: [x, y, vis]` separately on `FrameRow` to stay compatible with `version: 1` recordings?
2. **Waist vs. existing zones**: Should `waist` be an explicit torso band in `bodyZones` (`landing/demo/rules.js`), or is `pockets` + `chest` sufficient?
3. **`exit_no_checkout` gating**: Should `+3` require `sawShelfInteraction === true` so browsers who enter and leave empty-handed do not get `+3`?
4. **Clip buffer source**: In the browser demo (`landing/demo/recorder.js`), `MediaRecorder` flushes chunks every `10_000` ms; should the `10 s` alert clip come from a rolling ring buffer in the mini-PC/Frigate service (`docs/roadmap.md` Phase 2) rather than browser `recorder.js`?
5. **Uncalibrated thresholds**: All `headTurn*`, `crouch*`, `alertCooldownMs`, and `clipPreMs` defaults above are initial guesses (`unsure`) until measured against real store recordings in `tools/replay.mjs`.

## 8. Out of Scope

- **Face recognition / face watchlists** (`docs/roadmap.md` marks this later/optional pending legal review under Mongolia's personal data law).
- **Multi-person tracking / cross-camera Re-ID** (single-person `Tracker` with `PERSON_JUMP` reset for now).
- **Automated theft accusations or POS integration** (alerts are for human staff review only).
- **Deep sequence models** (e.g., PYSKL / ST-GCN — Phase 3 in `docs/roadmap.md`). The boosted-tree action model above
  is the first learned step; it adds a signal to this score and does not replace it.
