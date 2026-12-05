// Pure body-posture rules (shelf loitering and crouching): no DOM, no MediaPipe.
// Coordinates are normalised (0..1) image coordinates, as MediaPipe returns them.
import { LM } from './rules.js';

/**
 * @typedef {import('./rules.js').Landmark} Landmark
 * @typedef {import('./rules.js').Rect} Rect
 * @typedef {'shelf_loiter' | 'crouch'} BodySignal
 * @typedef {{loiterSince: number | null, loiterFired: boolean, crouchSince: number | null, crouchFired: boolean}} BodyState
 */

const L_KNEE = 25; // MediaPipe pose indices; rules.js LM has no knees
const R_KNEE = 26;

export const BODY_DEFAULTS = Object.freeze({
  loiterMs: 20000,
  loiterMargin: 0.1,
  crouchHipKneeRatio: 0.35,
  crouchDwellMs: 400,
  minVisibility: 0.5,
});

/**
 * Create initial state for body-signal tracking.
 * @returns {BodyState}
 */
export function createBodyState() {
  return { loiterSince: null, loiterFired: false, crouchSince: null, crouchFired: false };
}

/**
 * @param {Landmark | undefined | null} lm
 * @param {number} minVis
 * @returns {lm is Landmark}
 */
function isVisible(lm, minVis) {
  return lm !== undefined && lm !== null && (lm.visibility ?? 1) >= minVis;
}

/**
 * Check whether the hip centre is inside the shelf rect expanded by loiterMargin.
 * @param {Landmark[]} lms
 * @param {Rect | null} shelf
 * @param {typeof BODY_DEFAULTS} cfg
 * @returns {boolean}
 */
function isLoitering(lms, shelf, cfg) {
  if (!shelf) return false;
  const lh = lms[LM.L_HIP];
  const rh = lms[LM.R_HIP];
  if (!isVisible(lh, cfg.minVisibility) || !isVisible(rh, cfg.minVisibility)) return false;
  const x = (lh.x + rh.x) / 2;
  const y = (lh.y + rh.y) / 2;
  const m = cfg.loiterMargin;
  return (
    x >= Math.min(shelf.x1, shelf.x2) - m &&
    x <= Math.max(shelf.x1, shelf.x2) + m &&
    y >= Math.min(shelf.y1, shelf.y2) - m &&
    y <= Math.max(shelf.y1, shelf.y2) + m
  );
}

/**
 * Check whether knee-to-hip vertical span is collapsed relative to torso height.
 * @param {Landmark[]} lms
 * @param {typeof BODY_DEFAULTS} cfg
 * @returns {boolean}
 */
function isCrouching(lms, cfg) {
  const ls = lms[LM.L_SHOULDER];
  const rs = lms[LM.R_SHOULDER];
  const lh = lms[LM.L_HIP];
  const rh = lms[LM.R_HIP];
  const lk = lms[L_KNEE];
  const rk = lms[R_KNEE];
  const v = cfg.minVisibility;
  if (![ls, rs, lh, rh, lk, rk].every((lm) => isVisible(lm, v))) return false;
  const shoulderY = (ls.y + rs.y) / 2;
  const hipY = (lh.y + rh.y) / 2;
  const kneeY = (lk.y + rk.y) / 2;
  const torso = hipY - shoulderY;
  return torso > 0 && kneeY - hipY <= cfg.crouchHipKneeRatio * torso;
}

/**
 * Advance a single continuous-dwell detector.
 * @param {boolean} active
 * @param {number | null} prevSince
 * @param {boolean} prevFired
 * @param {number} now
 * @param {number} dwellMs
 * @param {boolean} strict
 * @returns {{since: number | null, fired: boolean, trigger: boolean}}
 */
function stepDwell(active, prevSince, prevFired, now, dwellMs, strict) {
  if (!active) return { since: null, fired: false, trigger: false };
  const since = prevSince ?? now;
  const elapsed = now - since;
  const ready = strict ? elapsed > dwellMs : elapsed >= dwellMs;
  const trigger = !prevFired && ready;
  return { since, fired: prevFired || trigger, trigger };
}

/**
 * Advance loiter and crouch detectors for one pose frame.
 * @param {BodyState} state
 * @param {Landmark[] | null} lms
 * @param {Rect | null} shelf
 * @param {number} now
 * @param {typeof BODY_DEFAULTS} [cfg]
 * @returns {{state: BodyState, signals: Array<BodySignal>}}
 */
export function stepBody(state, lms, shelf, now, cfg = BODY_DEFAULTS) {
  if (!lms) return { state: createBodyState(), signals: [] };
  const loiter = stepDwell(isLoitering(lms, shelf, cfg), state.loiterSince, state.loiterFired, now, cfg.loiterMs, true);
  const crouch = stepDwell(isCrouching(lms, cfg), state.crouchSince, state.crouchFired, now, cfg.crouchDwellMs, false);
  /** @type {Array<BodySignal>} */
  const signals = [];
  if (loiter.trigger) signals.push('shelf_loiter');
  if (crouch.trigger) signals.push('crouch');
  return {
    state: { loiterSince: loiter.since, loiterFired: loiter.fired, crouchSince: crouch.since, crouchFired: crouch.fired },
    signals,
  };
}
