// Pure parts of suspect matching: where to crop the face and clothes, and how close two people are.
import { LM } from './rules.js';

/**
 * @typedef {import('./rules.js').Landmark} Landmark
 * @typedef {import('./rules.js').Rect} Rect
 * @typedef {{name: string, face: Float32Array | null, clothes: Float32Array | null}} Suspect
 * @typedef {{name: string, face: number | null, clothes: number | null}} SuspectHit
 */

export const MATCH_DEFAULTS = Object.freeze({
  maxFaceDistance: 0.5, // face-api descriptor distance; 0.6 is its own default, lower = stricter
  // shortcut: clothes threshold is a guess for a general image embedder; tune on shop footage.
  minClothesSimilarity: 0.85,
  minVisibility: 0.5,
});

const HEAD = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]; // nose, eyes, ears, mouth
const TORSO = [LM.L_SHOULDER, LM.R_SHOULDER, LM.L_HIP, LM.R_HIP];

/** @param {Landmark[]} lms @param {number[]} ids @param {number} minVis */
function visible(lms, ids, minVis) {
  return ids.map((i) => lms[i]).filter((p) => p && (p.visibility ?? 1) >= minVis);
}

/** @param {Rect} r @returns {Rect} */
function clamp(r) {
  return { x1: Math.max(0, r.x1), y1: Math.max(0, r.y1), x2: Math.min(1, r.x2), y2: Math.min(1, r.y2) };
}

/** Square-ish box around the head, wide enough for a face detector. @param {Landmark[]} lms @param {number} [minVis] @returns {Rect | null} */
export function headBox(lms, minVis = MATCH_DEFAULTS.minVisibility) {
  const pts = visible(lms, HEAD, minVis);
  if (pts.length < 3) return null;
  const xs = pts.map((p) => p.x);
  const ys = pts.map((p) => p.y);
  const cx = (Math.min(...xs) + Math.max(...xs)) / 2;
  const cy = (Math.min(...ys) + Math.max(...ys)) / 2;
  const half = Math.max(Math.max(...xs) - Math.min(...xs), 0.02) * 1.2;
  return clamp({ x1: cx - half, y1: cy - half * 1.3, x2: cx + half, y2: cy + half });
}

/** Shoulders-to-hips box: the shirt or jacket. @param {Landmark[]} lms @param {number} [minVis] @returns {Rect | null} */
export function torsoBox(lms, minVis = MATCH_DEFAULTS.minVisibility) {
  const pts = visible(lms, TORSO, minVis);
  if (pts.length < 3) return null;
  const xs = pts.map((p) => p.x);
  const ys = pts.map((p) => p.y);
  const box = clamp({ x1: Math.min(...xs), y1: Math.min(...ys), x2: Math.max(...xs), y2: Math.max(...ys) });
  return box.x2 - box.x1 > 0.02 && box.y2 - box.y1 > 0.02 ? box : null;
}

/** @param {Float32Array} a @param {Float32Array} b */
export function cosine(a, b) {
  let dot = 0, na = 0, nb = 0;
  for (let i = 0; i < a.length; i += 1) {
    dot += a[i] * b[i];
    na += a[i] * a[i];
    nb += b[i] * b[i];
  }
  return na && nb ? dot / Math.sqrt(na * nb) : 0;
}

/** @param {Float32Array} a @param {Float32Array} b */
export function distance(a, b) {
  let sum = 0;
  for (let i = 0; i < a.length; i += 1) sum += (a[i] - b[i]) ** 2;
  return Math.sqrt(sum);
}

/**
 * Closest suspect, if the face or the clothes are close enough. Scores are 0..1 similarities.
 * @param {Suspect[]} suspects @param {Float32Array | null} face @param {Float32Array | null} clothes
 * @returns {SuspectHit | null}
 */
export function bestMatch(suspects, face, clothes, cfg = MATCH_DEFAULTS) {
  /** @type {(SuspectHit & {rank: number}) | null} */
  let best = null;
  for (const s of suspects) {
    const dist = face && s.face ? distance(face, s.face) : null;
    const faceScore = dist === null ? null : Math.max(0, 1 - dist);
    const clothesScore = clothes && s.clothes ? cosine(clothes, s.clothes) : null;
    const isFace = dist !== null && dist <= cfg.maxFaceDistance;
    const isClothes = clothesScore !== null && clothesScore >= cfg.minClothesSimilarity;
    if (!isFace && !isClothes) continue;
    const rank = (isFace ? 2 : 0) + (faceScore ?? 0) + (clothesScore ?? 0); // a face match beats clothes only
    if (!best || rank > best.rank) best = { name: s.name, face: faceScore, clothes: clothesScore, rank };
  }
  return best && { name: best.name, face: best.face, clothes: best.clothes };
}

/**
 * Drop entries of people who left: track ids are reused, so a returning suspect would stay muted.
 * Keys are "<personId>:..." strings or person ids.
 * @param {Set<string> | Map<number, number>} seen @param {number[]} liveIds
 */
export function forgetGone(seen, liveIds) {
  for (const key of [...seen.keys()]) {
    const id = typeof key === 'number' ? key : Number(String(key).split(':')[0]);
    if (!liveIds.includes(id)) seen.delete(/** @type {never} */ (key));
  }
}

/** @param {SuspectHit} hit */
export function hitText(hit) {
  const pct = (/** @type {number | null} */ v) => (v === null ? 'харагдахгүй' : `${Math.round(v * 100)}%`);
  return `${hit.name} танигдлаа · царай ${pct(hit.face)} · хувцас ${pct(hit.clothes)}`;
}
