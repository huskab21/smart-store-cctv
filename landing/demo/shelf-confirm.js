// Shelf confirmation for a suspicious event: did an item really leave the shelf?
// Keeps a snapshot of the shelf taken while nobody stands in front of it. After a suspicious
// event it waits until the shelf is clear again and compares the two snapshots.
// Pure: the caller passes a grab() that returns a grayscale frame (see frame-grab.js).
import { changedShare } from '../shelf/shelf-diff.js';
import { polygonBox } from './rules.js';

/**
 * @typedef {import('./rules.js').Landmark} Landmark
 * @typedef {import('./rules.js').Polygon} Polygon
 * @typedef {import('./rules.js').HidePlace} HidePlace
 * @typedef {import('../shelf/shelf-diff.js').Gray} Gray
 * @typedef {'confirmed'|'not_confirmed'|'unknown'} Verdict
 * @typedef {{side: 'left'|'right', place: HidePlace}} Suspect
 * @typedef {{since: number} & Suspect} Pending
 * @typedef {{ref: Gray | null, refAt: number, clearSince: number | null, pending: Pending | null}} ConfirmState
 * @typedef {{verdict: Verdict, changed: number} & Suspect} ConfirmResult
 * @typedef {{now: number, people: Landmark[][], shelves: Polygon[], isHolding: boolean, suspect: Suspect | null}} ConfirmInput
 */

export const CONFIRM_DEFAULTS = Object.freeze({
  refEveryMs: 2000, // refresh the clear-shelf snapshot this often (light drifts slowly)
  clearMs: 600, // shelf must be free of the person this long before a snapshot
  timeoutMs: 15000, // person still in front of the shelf after this => give up (unknown)
  margin: 0.03, // shelf's bounding box grown by this (image share) when looking for body points
  minVisibility: 0.5,
  minChange: 0.02, // share of shelf pixels that must change; one small item is a few percent
});

const FIRST_BODY = 11; // shoulders .. knees, the points that can cover the shelf
const LAST_BODY = 26;

/** True when no visible body point of anyone is on or next to any shelf's bounding box. @param {Landmark[][]} people @param {Polygon[]} shelves @param {typeof CONFIRM_DEFAULTS} [cfg] */
export function isShelfClear(people, shelves, cfg = CONFIRM_DEFAULTS) {
  return people.every((lms) => shelves.every((s) => isClearOf(lms, s, cfg)));
}

/** @param {Landmark[]} lms @param {Polygon} shelf @param {typeof CONFIRM_DEFAULTS} cfg */
function isClearOf(lms, shelf, cfg) {
  const m = cfg.margin;
  const box = polygonBox(shelf);
  const [x1, x2, y1, y2] = [box.x1 - m, box.x2 + m, box.y1 - m, box.y2 + m];
  for (let i = FIRST_BODY; i <= LAST_BODY; i += 1) {
    const p = lms[i];
    if (p && (p.visibility ?? 1) >= cfg.minVisibility && p.x >= x1 && p.x <= x2 && p.y >= y1 && p.y <= y2) return false;
  }
  return true;
}

/** @returns {ConfirmState} */
export function createConfirm() {
  return { ref: null, refAt: -Infinity, clearSince: null, pending: null };
}

/**
 * One frame. Returns a result once per suspicious event (or none when there was no clear-shelf
 * snapshot to compare with).
 * @param {ConfirmState} prev @param {ConfirmInput} input @param {() => Gray | null} grab
 * @param {typeof CONFIRM_DEFAULTS} [cfg]
 * @returns {{state: ConfirmState, result: ConfirmResult | null}}
 */
export function stepConfirm(prev, input, grab, cfg = CONFIRM_DEFAULTS) {
  const { now, people, shelves, isHolding, suspect } = input;
  if (shelves.length === 0) return { state: createConfirm(), result: null };
  const s = { ...prev };
  s.clearSince = isShelfClear(people, shelves, cfg) ? (s.clearSince ?? now) : null;
  const isSettled = s.clearSince !== null && now - s.clearSince >= cfg.clearMs;

  if (suspect && s.ref && !s.pending) s.pending = { since: now, ...suspect };

  if (s.pending) {
    const { since, side, place } = s.pending;
    if (isSettled) {
      const cur = grab();
      const ref = s.ref;
      const isComparable = cur !== null && ref !== null && cur.width === ref.width && cur.height === ref.height;
      // The item came from one shelf: the most changed one decides.
      const changed = isComparable ? Math.max(...shelves.map((s) => changedShare(ref, cur, polygonBox(s), undefined, s))) : 0;
      /** @type {Verdict} */
      const verdict = !isComparable ? 'unknown' : changed >= cfg.minChange ? 'confirmed' : 'not_confirmed';
      // The shelf after the event is the new baseline.
      return { state: { ...s, pending: null, ref: cur ?? s.ref, refAt: now }, result: { side, place, verdict, changed } };
    }
    if (now - since > cfg.timeoutMs) {
      return { state: { ...s, pending: null }, result: { side, place, verdict: 'unknown', changed: 0 } };
    }
    return { state: s, result: null };
  }

  // Only refresh while nobody holds an item, so the snapshot shows the shelf before the pick.
  if (isSettled && !isHolding && now - s.refAt >= cfg.refEveryMs) {
    const cur = grab();
    if (cur) return { state: { ...s, ref: cur, refAt: now }, result: null };
  }
  return { state: s, result: null };
}
