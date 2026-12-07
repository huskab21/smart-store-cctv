// One video frame through the rules: shared by the browser demo and the Node replay tool.
// Pure: no DOM, no MediaPipe.
import { DEFAULTS, LM, bodyZones, classifyZone, createHandState, handPoint, stepHand } from './rules.js';

/**
 * @typedef {import('./rules.js').Landmark} Landmark
 * @typedef {import('./rules.js').Rect} Rect
 * @typedef {import('./rules.js').Polygon} Polygon
 * @typedef {import('./rules.js').Point} Point
 * @typedef {import('./rules.js').Zone} Zone
 * @typedef {import('./rules.js').HandState} HandState
 * @typedef {import('./rules.js').RuleEvent} RuleEvent
 * @typedef {import('./rules.js').BodyZones} BodyZones
 * @typedef {'left'|'right'} Side
 * @typedef {{hands: Record<Side, HandState>, hipCentre: Point | null}} Tracker
 * @typedef {{point: Point | null, zone: Zone, isHolding: boolean}} HandView
 * @typedef {{side: Side, event: RuleEvent}} SideEvent
 */

export const SIDES = /** @type {const} */ (['left', 'right']);
const PERSON_JUMP = 0.25; // hip centre jump (image share) that means a different person
/** Landmarks kept in recordings: shoulders, elbows, wrists, hands, hips, knees (11..26). */
const FIRST_KEPT = 11;
const LAST_KEPT = 26;

/** @param {number} [now] @returns {Tracker} */
export function createTracker(now = 0) {
  return { hands: { left: createHandState(now), right: createHandState(now) }, hipCentre: null };
}

/** @param {Landmark[]} lms @returns {Point | null} */
function hipCentre(lms) {
  const l = lms[LM.L_HIP];
  const r = lms[LM.R_HIP];
  if (!l || !r || (l.visibility ?? 1) < 0.5 || (r.visibility ?? 1) < 0.5) return null;
  return { x: (l.x + r.x) / 2, y: (l.y + r.y) / 2 };
}

/**
 * @param {Tracker} tracker @param {Landmark[] | null} lms @param {Polygon[]} shelves @param {Rect[]} bags
 * @param {number} now @param {typeof DEFAULTS} [cfg]
 * @returns {{tracker: Tracker, body: BodyZones | null, views: HandView[], events: SideEvent[]}}
 */
export function stepFrame(tracker, lms, shelves, bags, now, cfg = DEFAULTS) {
  let hands = tracker.hands;
  const centre = lms ? hipCentre(lms) : null;
  const prev = tracker.hipCentre;
  if (centre && prev && Math.hypot(centre.x - prev.x, centre.y - prev.y) > PERSON_JUMP) {
    hands = createTracker(now).hands;
  }
  const body = lms ? bodyZones(lms, cfg) : null;
  /** @type {Record<Side, HandState>} */
  const next = { ...hands };
  /** @type {HandView[]} */
  const views = [];
  /** @type {SideEvent[]} */
  const events = [];
  for (const side of SIDES) {
    const point = lms ? handPoint(lms, side, cfg.minVisibility) : null;
    const zone = classifyZone(point, body, shelves, bags, hands[side].phase === 'holding');
    const out = stepHand(hands[side], zone, now, cfg);
    next[side] = out.state;
    if (out.event) events.push({ side, event: out.event });
    views.push({ point, zone, isHolding: out.state.phase === 'holding' });
  }
  return { tracker: { hands: next, hipCentre: centre ?? prev }, body, views, events };
}

/** @param {number} n */
const round3 = (n) => Math.round(n * 1000) / 1000;

/**
 * Flat [x, y, visibility, ...] for landmarks 11..26, rounded to keep recordings small.
 * @param {Landmark[]} lms @returns {number[]}
 */
export function packLandmarks(lms) {
  const out = [];
  for (let i = FIRST_KEPT; i <= LAST_KEPT; i += 1) {
    const lm = lms[i];
    out.push(round3(lm?.x ?? 0), round3(lm?.y ?? 0), round3(lm?.visibility ?? 0));
  }
  return out;
}

/** Inverse of packLandmarks: a 33-long array, missing landmarks have visibility 0. @param {number[]} flat @returns {Landmark[]} */
export function unpackLandmarks(flat) {
  const lms = Array.from({ length: 33 }, () => ({ x: 0, y: 0, visibility: 0 }));
  for (let i = FIRST_KEPT; i <= LAST_KEPT; i += 1) {
    const k = (i - FIRST_KEPT) * 3;
    lms[i] = { x: flat[k] ?? 0, y: flat[k + 1] ?? 0, visibility: flat[k + 2] ?? 0 };
  }
  return lms;
}
