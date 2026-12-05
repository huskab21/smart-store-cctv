// Pure head-turn rule (docs/specs/suspicion-score.md): repeated left/right nose swings, measured
// against the shoulder centre so walking does not count. No DOM, no MediaPipe.
import { LM } from './rules.js';

/**
 * @typedef {import('./rules.js').Landmark} Landmark
 * @typedef {{dir: -1 | 0 | 1, extreme: number | null, reversals: number[]}} HeadState
 */

export const NOSE = 0; // MediaPipe pose index; rules.js LM has no nose

export const HEAD_DEFAULTS = Object.freeze({
  headTurnWindowMs: 5000,
  headTurnMinSwings: 3,
  headTurnAmpRatio: 0.25,
  minShoulderWidth: 0.02, // side view: shoulders overlap, swing size is meaningless
  minVisibility: 0.5,
});

/** @returns {HeadState} */
export function createHeadState() {
  return { dir: 0, extreme: null, reversals: [] };
}

/** @param {Landmark | undefined} lm @param {number} minVis @returns {lm is Landmark} */
function isVisible(lm, minVis) {
  return lm !== undefined && (lm.visibility ?? 1) >= minVis;
}

/**
 * Counts direction reversals of the nose (relative to the shoulder centre) that are at least
 * headTurnAmpRatio × shoulder width. Fires once when enough reversals fall inside the window.
 * A frame without a visible nose or shoulders is skipped; old reversals still expire.
 * @param {HeadState} state @param {Landmark[] | null} lms @param {number} now
 * @param {typeof HEAD_DEFAULTS} [cfg]
 * @returns {{state: HeadState, fired: boolean}}
 */
export function stepHead(state, lms, now, cfg = HEAD_DEFAULTS) {
  let reversals = state.reversals.filter((t) => now - t <= cfg.headTurnWindowMs);
  const nose = lms?.[NOSE];
  const ls = lms?.[LM.L_SHOULDER];
  const rs = lms?.[LM.R_SHOULDER];
  const width = ls && rs ? Math.abs(ls.x - rs.x) : 0;
  const isUsable =
    isVisible(nose, cfg.minVisibility) &&
    isVisible(ls, cfg.minVisibility) &&
    isVisible(rs, cfg.minVisibility) &&
    width >= cfg.minShoulderWidth;
  if (!isUsable || !nose || !ls || !rs) return { state: { ...state, reversals }, fired: false };

  const rel = nose.x - (ls.x + rs.x) / 2;
  const amp = cfg.headTurnAmpRatio * width;
  let { dir, extreme } = state;
  if (extreme === null) {
    extreme = rel;
  } else if (dir === 0) {
    if (Math.abs(rel - extreme) >= amp) {
      dir = rel > extreme ? 1 : -1; // first swing sets the direction; it is not a reversal
      extreme = rel;
    }
  } else if ((rel - extreme) * dir > 0) {
    extreme = rel; // still moving the same way: follow the peak
  } else if (Math.abs(extreme - rel) >= amp) {
    reversals = [...reversals, now];
    dir = dir === 1 ? -1 : 1;
    extreme = rel;
  }

  const fired = reversals.length >= cfg.headTurnMinSwings;
  return { state: { dir, extreme, reversals: fired ? [] : reversals }, fired };
}
