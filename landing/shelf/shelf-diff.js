// Pure empty-shelf check (roadmap Phase 1): compares each shelf zone of a new snapshot with a
// reference snapshot of the full shelf. No DOM, no model: grayscale pixels only, so it runs anywhere.
import { inPolygon } from '../demo/rules.js';

/**
 * @typedef {import('../demo/rules.js').Rect} Rect
 * @typedef {import('../demo/rules.js').Polygon} Polygon
 * @typedef {{width: number, height: number, data: Uint8Array}} Gray one byte per pixel
 * @typedef {'ok' | 'changed' | 'maybe_empty' | 'unknown'} ZoneStatus
 * @typedef {{status: ZoneStatus, changed: number, refEdges: number, curEdges: number, edgeDrop: number}} ZoneCheck
 */

export const SHELF_DEFAULTS = Object.freeze({
  pixelDelta: 30, // brightness change (after removing the zone's mean) that counts as a changed pixel
  edgeThreshold: 40, // |dx| + |dy| that counts as an edge pixel (product outlines, labels)
  changedRatio: 0.25, // zone counts as changed when this share of its pixels changed
  emptyEdgeDrop: 0.5, // maybe empty when edge density falls by this share vs the full shelf
  minEdgeDensity: 0.02, // reference zone this plain cannot be judged
});

/** @param {Uint8ClampedArray} rgba @param {number} width @param {number} height @returns {Gray} */
export function toGray(rgba, width, height) {
  const data = new Uint8Array(width * height);
  for (let i = 0; i < data.length; i++) {
    const o = i * 4;
    data[i] = Math.round(0.299 * rgba[o] + 0.587 * rgba[o + 1] + 0.114 * rgba[o + 2]);
  }
  return { width, height, data };
}

/** Normalised rect -> pixel bounds, clamped; null when the zone has no pixels. @param {Gray} g @param {Rect} r */
function bounds(g, r) {
  const x0 = Math.max(0, Math.floor(Math.min(r.x1, r.x2) * g.width));
  const x1 = Math.min(g.width, Math.ceil(Math.max(r.x1, r.x2) * g.width));
  const y0 = Math.max(0, Math.floor(Math.min(r.y1, r.y2) * g.height));
  const y1 = Math.min(g.height, Math.ceil(Math.max(r.y1, r.y2) * g.height));
  return x1 - x0 >= 2 && y1 - y0 >= 2 ? { x0, x1, y0, y1 } : null;
}

/** @param {Gray} g @param {{x0: number, x1: number, y0: number, y1: number}} b */
function mean(g, b) {
  let sum = 0;
  for (let y = b.y0; y < b.y1; y++) for (let x = b.x0; x < b.x1; x++) sum += g.data[y * g.width + x];
  return sum / ((b.x1 - b.x0) * (b.y1 - b.y0));
}

/**
 * Share of zone pixels that changed. Each image's zone mean is removed first, so a light that is
 * a bit brighter or darker does not count as a change. With an outline, only pixels inside it count.
 * @param {Gray} ref @param {Gray} cur @param {Rect} rect @param {typeof SHELF_DEFAULTS} [cfg] @param {Polygon | null} [outline]
 */
export function changedShare(ref, cur, rect, cfg = SHELF_DEFAULTS, outline = null) {
  const b = bounds(ref, rect);
  if (!b) return 0;
  const shift = mean(cur, b) - mean(ref, b);
  let changed = 0;
  let total = 0;
  for (let y = b.y0; y < b.y1; y++) {
    for (let x = b.x0; x < b.x1; x++) {
      if (outline && !inPolygon({ x: (x + 0.5) / ref.width, y: (y + 0.5) / ref.height }, outline)) continue;
      const i = y * ref.width + x;
      total++;
      if (Math.abs(cur.data[i] - ref.data[i] - shift) > cfg.pixelDelta) changed++;
    }
  }
  return total > 0 ? changed / total : 0;
}

/** Share of zone pixels on an edge. A stocked shelf has many edges, an empty back panel few. @param {Gray} g @param {Rect} rect @param {typeof SHELF_DEFAULTS} [cfg] */
export function edgeDensity(g, rect, cfg = SHELF_DEFAULTS) {
  const b = bounds(g, rect);
  if (!b) return 0;
  let edges = 0;
  for (let y = b.y0; y < b.y1 - 1; y++) {
    for (let x = b.x0; x < b.x1 - 1; x++) {
      const i = y * g.width + x;
      const grad = Math.abs(g.data[i + 1] - g.data[i]) + Math.abs(g.data[i + g.width] - g.data[i]);
      if (grad > cfg.edgeThreshold) edges++;
    }
  }
  return edges / ((b.x1 - b.x0 - 1) * (b.y1 - b.y0 - 1));
}

/**
 * Compares one zone of the current snapshot with the full-shelf reference.
 * maybe_empty wins over changed: an emptied shelf is also a changed one.
 * @param {Gray} ref @param {Gray} cur @param {Rect} rect @param {typeof SHELF_DEFAULTS} [cfg]
 * @returns {ZoneCheck}
 */
export function checkZone(ref, cur, rect, cfg = SHELF_DEFAULTS) {
  const unknown = { status: /** @type {ZoneStatus} */ ('unknown'), changed: 0, refEdges: 0, curEdges: 0, edgeDrop: 0 };
  if (ref.width !== cur.width || ref.height !== cur.height || !bounds(ref, rect)) return unknown;
  const refEdges = edgeDensity(ref, rect, cfg);
  if (refEdges < cfg.minEdgeDensity) return { ...unknown, refEdges };
  const curEdges = edgeDensity(cur, rect, cfg);
  const changed = changedShare(ref, cur, rect, cfg);
  const edgeDrop = 1 - curEdges / refEdges;
  /** @type {ZoneStatus} */
  let status = 'ok';
  if (edgeDrop >= cfg.emptyEdgeDrop) status = 'maybe_empty';
  else if (changed >= cfg.changedRatio) status = 'changed';
  return { status, changed, refEdges, curEdges, edgeDrop };
}
