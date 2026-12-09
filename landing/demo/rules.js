// Pure rules for the concealment demo: no DOM, no MediaPipe.
// Coordinates are normalised (0..1) image coordinates, as MediaPipe returns them.

/** MediaPipe Pose landmark indices used here. */
export const LM = Object.freeze({
  L_SHOULDER: 11,
  R_SHOULDER: 12,
  L_WRIST: 15,
  R_WRIST: 16,
  L_INDEX: 19,
  R_INDEX: 20,
  NOSE: 0,
  L_HIP: 23,
  R_HIP: 24,
});

export const DEFAULTS = Object.freeze({
  minVisibility: 0.5,
  shelfDwellMs: 300, // hand must stay this long in the shelf to count as "picked"
  concealDwellMs: 400, // hand must stay this long in pocket/chest/bag (arm swing is shorter)
  pocketDwellMs: 600, // empty hand in pocket this long => "hand in pocket (normal)"
  holdTimeoutMs: 8000, // item still in hand after this => forget it (normal shopping)
  pocketRadius: 0.22, // × torso height (smaller = fewer "hands on hips" hits)
  pocketDrop: 0.12, // pocket centre below the hip, × torso height
  chestShrink: 0.2, // chest box is the torso box shrunk by this share on each side
  minChestWidth: 0.5, // × torso height; keeps the chest box usable in side views
  sideReach: 0.3, // side view: chest box reaches this far (× torso) in front of the body, where a hoodie pocket is
  aspect: 1, // video width / height: zones are sized in pixels, so a portrait or 16:9 video keeps their shape
  dropGraceMs: 200, // a hand lost for less than this keeps its zone (one-frame misses)
  cooldownMs: 1500, // after an alert, ignore idle events this long (no 'normal pocket' right after it)
});

/**
 * @typedef {{x:number, y:number, visibility?:number}} Landmark
 * @typedef {{x:number, y:number}} Point
 * @typedef {{x1:number, y1:number, x2:number, y2:number}} Rect
 * @typedef {Point[]} Polygon shelf outline, 3+ corners in drawing order
 * @typedef {{cx:number, cy:number, rx:number, ry:number}} Ellipse a circle in pixels, in image shares
 * @typedef {{pockets: Ellipse[], chest: Rect}} BodyZones
 * @typedef {'shelf'|'pocket'|'chest'|'bag'|'none'} Zone
 * @typedef {'pocket'|'chest'|'bag'} HidePlace
 * @typedef {{phase:'idle'|'holding', zone:Zone, zoneSince:number, lastSeen:number, fired:boolean, holdingSince:number, leftShelf:boolean, cooldownUntil:number}} HandState
 * @typedef {{type:'picked'}|{type:'put_back'}|{type:'hold_timeout'}|{type:'hand_in_pocket'}|{type:'suspicious', place:HidePlace}} RuleEvent
 */

/** @param {Landmark | undefined} lm @param {number} minVis */
function isVisible(lm, minVis) {
  return lm !== undefined && (lm.visibility ?? 1) >= minVis;
}

/**
 * Hand point = middle of wrist and index knuckle (closer to where the item is held).
 * @param {Landmark[]} lms @param {'left'|'right'} side @param {number} [minVis]
 * @returns {Point | null}
 */
export function handPoint(lms, side, minVis = DEFAULTS.minVisibility) {
  const wrist = lms[side === 'left' ? LM.L_WRIST : LM.R_WRIST];
  const index = lms[side === 'left' ? LM.L_INDEX : LM.R_INDEX];
  if (!isVisible(wrist, minVis)) return null;
  if (!isVisible(index, minVis)) return { x: wrist.x, y: wrist.y };
  return { x: (wrist.x + index.x) / 2, y: (wrist.y + index.y) / 2 };
}

/**
 * Pocket circles near each hip and a chest box inside the torso.
 * @param {Landmark[]} lms @param {typeof DEFAULTS} [cfg]
 * @returns {BodyZones | null}
 */
export function bodyZones(lms, cfg = DEFAULTS) {
  const ls = lms[LM.L_SHOULDER];
  const rs = lms[LM.R_SHOULDER];
  const lh = lms[LM.L_HIP];
  const rh = lms[LM.R_HIP];
  const v = cfg.minVisibility;
  if (!isVisible(ls, v) || !isVisible(rs, v) || !isVisible(lh, v) || !isVisible(rh, v)) return null;

  const a = cfg.aspect;
  // Torso length in image heights; a length L is L in y and L / aspect in x.
  const torso = Math.hypot(((ls.x + rs.x) / 2 - (lh.x + rh.x) / 2) * a, (ls.y + rs.y) / 2 - (lh.y + rh.y) / 2);
  if (torso < 0.02) return null;

  const r = cfg.pocketRadius * torso;
  const drop = cfg.pocketDrop * torso;
  const pockets = [lh, rh].map((h) => ({ cx: h.x, cy: h.y + drop, rx: r / a, ry: r }));

  const x1 = Math.min(ls.x, rs.x, lh.x, rh.x);
  const x2 = Math.max(ls.x, rs.x, lh.x, rh.x);
  const y1 = Math.min(ls.y, rs.y);
  const y2 = Math.max(lh.y, rh.y);
  const sx = (x2 - x1) * cfg.chestShrink;
  const sy = (y2 - y1) * cfg.chestShrink;
  const chest = { x1: x1 + sx, y1: y1 + sy, x2: x2 - sx, y2: y2 - sy };
  // Side view: shoulders and hips line up, so the box collapses. Widen it around its centre.
  const minHalf = (cfg.minChestWidth * torso) / 2 / a;
  const mid = (chest.x1 + chest.x2) / 2;
  if (chest.x2 - chest.x1 >= 2 * minHalf) return { pockets, chest };
  Object.assign(chest, { x1: mid - minHalf, x2: mid + minHalf });
  // The nose shows which way a side-on person faces; items go into a hoodie pocket in front of the body line.
  const nose = lms[LM.NOSE];
  if (!isVisible(nose, v)) return { pockets, chest };
  const reach = (cfg.sideReach * torso) / a;
  if (nose.x > mid) chest.x2 += reach;
  else chest.x1 -= reach;
  return { pockets, chest };
}

/** @param {Point} p @param {Rect} r */
export function inRect(p, r) {
  return p.x >= Math.min(r.x1, r.x2) && p.x <= Math.max(r.x1, r.x2) && p.y >= Math.min(r.y1, r.y2) && p.y <= Math.max(r.y1, r.y2);
}

/** Even-odd ray cast, so any simple outline (also a concave one) works. @param {Point} p @param {Polygon} poly */
export function inPolygon(p, poly) {
  let isInside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const a = poly[i];
    const b = poly[j];
    if (a.y > p.y !== b.y > p.y && p.x < ((b.x - a.x) * (p.y - a.y)) / (b.y - a.y) + a.x) isInside = !isInside;
  }
  return isInside;
}

/** Bounding box of an outline. @param {Polygon} poly @returns {Rect} */
export function polygonBox(poly) {
  const xs = poly.map((p) => p.x);
  const ys = poly.map((p) => p.y);
  return { x1: Math.min(...xs), y1: Math.min(...ys), x2: Math.max(...xs), y2: Math.max(...ys) };
}

/** @param {unknown} v */
const isNum = (v) => typeof v === 'number' && Number.isFinite(v);

/**
 * Validates a saved or recorded shelf. Old saves and recordings hold a rectangle: it becomes 4 corners.
 * @param {unknown} v @returns {Polygon | null}
 */
export function toShelf(v) {
  if (Array.isArray(v)) {
    const isValid = v.length >= 3 && v.every((p) => typeof p === 'object' && p !== null && isNum(p.x) && isNum(p.y));
    return isValid ? v.map((p) => ({ x: p.x, y: p.y })) : null;
  }
  if (typeof v !== 'object' || v === null) return null;
  const r = /** @type {Record<string, unknown>} */ (v);
  if (![r.x1, r.y1, r.x2, r.y2].every(isNum)) return null;
  const [x1, y1, x2, y2] = /** @type {number[]} */ ([r.x1, r.y1, r.x2, r.y2]);
  return [{ x: x1, y: y1 }, { x: x2, y: y1 }, { x: x2, y: y2 }, { x: x1, y: y2 }];
}

/** @param {Point} p @param {Ellipse} e */
export function inEllipse(p, e) {
  return ((p.x - e.cx) / e.rx) ** 2 + ((p.y - e.cy) / e.ry) ** 2 <= 1;
}

/**
 * Which zone the hand is in. Shelf wins for an empty hand; while holding an item the hiding
 * places win, because a person standing in front of the shelf overlaps the shelf outline.
 * @param {Point | null} hand @param {BodyZones | null} body @param {Polygon | null} shelf @param {Rect[]} bags
 * @param {boolean} [isHolding]
 * @returns {Zone}
 */
export function classifyZone(hand, body, shelf, bags, isHolding = false) {
  if (!hand) return 'none';
  const inShelf = shelf !== null && inPolygon(hand, shelf);
  if (inShelf && !isHolding) return 'shelf';
  if (bags.some((b) => inRect(hand, b))) return 'bag';
  if (body?.pockets.some((e) => inEllipse(hand, e))) return 'pocket';
  if (body && inRect(hand, body.chest)) return 'chest';
  return inShelf ? 'shelf' : 'none';
}

/** @param {Zone} z @returns {z is HidePlace} */
const isHidePlace = (z) => z === 'pocket' || z === 'chest' || z === 'bag';

/** @param {number} now @returns {HandState} */
export function createHandState(now = 0) {
  return { phase: 'idle', zone: 'none', zoneSince: now, lastSeen: now, fired: false, holdingSince: 0, leftShelf: false, cooldownUntil: 0 };
}

/**
 * One step of the per-hand state machine.
 * idle --(dwell in shelf)--> holding --(dwell in pocket/chest/bag)--> SUSPICIOUS
 * holding --(back to shelf)--> put back; holding --(timeout)--> idle.
 * @param {HandState} prev @param {Zone} rawZone @param {number} now @param {typeof DEFAULTS} [cfg]
 * @returns {{state: HandState, event: RuleEvent | null}}
 */
export function stepHand(prev, rawZone, now, cfg = DEFAULTS) {
  const s = { ...prev };
  // Debounce: a short loss of the hand keeps the current zone, so dwell is not reset.
  const isBlip = rawZone === 'none' && s.zone !== 'none' && now - s.lastSeen < cfg.dropGraceMs;
  if (isBlip) return { state: s, event: null }; // keep the zone, but never fire on a guessed frame
  const zone = rawZone;
  s.lastSeen = now;
  // Moving between hiding places (pocket <-> chest <-> bag) is one hiding move: keep the dwell running.
  const isSameMove = isHidePlace(zone) && isHidePlace(s.zone);
  if (zone !== s.zone && !isSameMove) {
    s.zoneSince = now;
    s.fired = false;
  }
  s.zone = zone;
  const dwell = now - s.zoneSince;

  if (s.phase === 'idle') {
    if (s.fired || now < s.cooldownUntil) return { state: s, event: null };
    if (zone === 'shelf' && dwell >= cfg.shelfDwellMs) {
      return { state: { ...s, fired: true, phase: 'holding', holdingSince: now, leftShelf: false }, event: { type: 'picked' } };
    }
    if (zone === 'pocket' && dwell >= cfg.pocketDwellMs) {
      return { state: { ...s, fired: true }, event: { type: 'hand_in_pocket' } };
    }
    return { state: s, event: null };
  }

  if (zone !== 'shelf') s.leftShelf = true;
  if (s.fired) return { state: s, event: null };

  if (zone === 'shelf' && s.leftShelf && dwell >= cfg.shelfDwellMs) {
    return { state: { ...s, fired: true, phase: 'idle' }, event: { type: 'put_back' } };
  }
  if (isHidePlace(zone) && dwell >= cfg.concealDwellMs) {
    return { state: { ...s, fired: true, phase: 'idle', cooldownUntil: now + cfg.cooldownMs }, event: { type: 'suspicious', place: zone } };
  }
  if (zone !== 'shelf' && now - s.holdingSince > cfg.holdTimeoutMs) {
    return { state: { ...s, phase: 'idle' }, event: { type: 'hold_timeout' } };
  }
  return { state: s, event: null };
}
