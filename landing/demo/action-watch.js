// One person's poses -> the action model's verdict, frame by frame. Pure: no DOM.
// Keep in step with ActionWatch in services/vision/action_watch.py: same windows, same alert rule.
import { FEATURES_VERSION, FEATURE_COUNT, STEP, WINDOW, createResampler, packPose, resample, windowFeatures } from './action-features.js';
import { compileModel, suspicion } from './action-model.js';

/**
 * @typedef {import('./rules.js').Landmark} Landmark
 * @typedef {import('./rules.js').Zone} Zone
 * @typedef {import('./action-model.js').ActionModel} ActionModel
 * @typedef {'pocket'|'chest'|'bag'} Place
 * @typedef {{prob: number, place: Place | null}} ActionHit
 * @typedef {{resampler: import('./action-features.js').Resampler, poses: (import('./action-features.js').Pose | null)[],
 *            since: number, streak: number, firedAt: number, prob: number | null, place: Place | null, placeAt: number}} ActionState
 */

const HIDE_PLACES = /** @type {const} */ (['bag', 'pocket', 'chest']); // same order as classifyZone in rules.js
const PLACE_KEEP_MS = 2000; // a hand seen in a pocket / chest / bag zone this recently names the place of a model alert

/** What this page computes; a model trained on anything else is refused. */
export const EXPECT = Object.freeze({ featuresVersion: FEATURES_VERSION, featureCount: FEATURE_COUNT, window: WINDOW, step: STEP });

/** @param {unknown} spec parsed action-model.json @returns {ActionModel} throws Error when it does not fit this page */
export function loadModel(spec) {
  return compileModel(spec, EXPECT);
}

/** @returns {ActionState} */
export function createAction() {
  return { resampler: createResampler(), poses: [], since: 0, streak: 0, firedAt: -Infinity, prob: null, place: null, placeAt: -Infinity };
}

/** @param {string | null} place @returns {place is Place} */
const isPlace = (place) => place === 'pocket' || place === 'chest' || place === 'bag';

/**
 * Feed one frame of one tracked person. `prob` is the model's latest chance of "not normal" (null while it cannot
 * tell: warming up or torso hidden). `fired` is set once when `hits` windows in a row reach `minProb`.
 * @param {ActionState} prev @param {Landmark[] | null} lms @param {Zone[]} zones where each hand is this frame
 * @param {number} now ms @param {number} aspect frame width / height @param {ActionModel} model
 * @returns {{state: ActionState, prob: number | null, fired: ActionHit | null}}
 */
export function stepAction(prev, lms, zones, now, aspect, model) {
  const { alert } = model;
  const seen = HIDE_PLACES.find((place) => zones.includes(place));
  let { poses, since, streak, firedAt, prob } = prev;
  let place = seen ?? prev.place;
  const placeAt = seen ? now : prev.placeAt;
  const stream = resample(prev.resampler, now, packPose(lms));
  if (stream.restarted) [poses, since, streak, prob] = [[], 0, 0, null];
  /** @type {ActionHit | null} */
  let fired = null;
  for (const pose of stream.poses) {
    poses = [...poses.slice(-(alert.window - 1)), pose];
    since += 1;
    if (poses.length < alert.window || since < alert.step) continue;
    since = 0;
    const features = windowFeatures(poses, aspect);
    if (!features) {
      [streak, prob] = [0, null];
      continue;
    }
    const verdict = suspicion(model, features);
    prob = verdict.prob;
    streak = prob >= alert.minProb ? streak + 1 : 0;
    if (streak >= alert.hits && now - firedAt >= alert.cooldownMs) {
      const zonePlace = now - placeAt <= PLACE_KEEP_MS ? place : null;
      fired = { prob, place: isPlace(verdict.place) ? verdict.place : zonePlace };
      [firedAt, streak] = [now, 0];
    }
  }
  if (now - placeAt > PLACE_KEEP_MS) place = null;
  return { state: { resampler: stream.state, poses, since, streak, firedAt, prob, place, placeAt }, prob, fired };
}
