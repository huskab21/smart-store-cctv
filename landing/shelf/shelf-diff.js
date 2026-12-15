// Pure empty-shelf check (roadmap Phase 1): compares each shelf zone of a new snapshot with a
// reference snapshot of the full shelf. No DOM, no model: grayscale pixels only, so it runs anywhere.
import { inPolygon } from '../demo/rules.js';

/**
 * @typedef {import('../demo/rules.js').Rect} Rect
 * @typedef {import('../demo/rules.js').Polygon} Polygon
 * @typedef {{width: number, height: number, data: Uint8Array}} Gray one byte per pixel
 * @typedef {'ok' | 'changed' | 'low' | 'maybe_empty' | 'unknown'} ZoneStatus
 * @typedef {{status: ZoneStatus, changed: number, refEdges: number, curEdges: number, fill: number}} ZoneCheck fill: 0..1 of the full shelf
 */

export const SHELF_DEFAULTS = Object.freeze({
  pixelDelta: 30, // brightness change (after removing the zone's mean) that counts as a changed pixel
  edgeThreshold: 40, // |dx| + |dy| that counts as an edge pixel (product outlines, labels)
  changedRatio: 0.25, // zone counts as changed when this share of its pixels changed
  strips: 8, // the zone is split into this many columns, so a busy column cannot hide an empty one
  lowFill: 0.3, // «дуусч байна» below this share of the full shelf
  emptyFill: 0.1, // «хоосон» at or below this share
  confirmChecks: 2, // auto mode alerts only after this many low checks in a row: a passer-by does not count
  minEdgeDensity: 0.02, // reference zone this plain cannot be judged
  maxLight: 2, // the current zone's edge threshold follows its brightness, at most this factor up or down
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

/** Share of zone pixels on an edge. A stocked shelf has many edges, an empty back panel few. @param {Gray} g @param {Rect} rect @param {typeof SHELF_DEFAULTS} [cfg] @param {number} [light] */
export function edgeDensity(g, rect, cfg = SHELF_DEFAULTS, light = 1) {
  const b = bounds(g, rect);
  return b ? edgesIn(g, b, cfg, light) : 0;
}

/**
 * Current / reference brightness of the zone, clamped to [1 / maxLight, maxLight]. Dimmer light shrinks every
 * brightness step by the same factor, so the current image's edge threshold is scaled by it.
 * @param {Gray} ref @param {Gray} cur @param {Rect} rect @param {typeof SHELF_DEFAULTS} [cfg]
 */
export function lightRatio(ref, cur, rect, cfg = SHELF_DEFAULTS) {
  const b = bounds(ref, rect);
  if (!b) return 1;
  const r = mean(cur, b) / Math.max(1, mean(ref, b));
  return Math.min(cfg.maxLight, Math.max(1 / cfg.maxLight, r));
}

/** @param {Gray} g @param {{x0: number, x1: number, y0: number, y1: number}} b @param {typeof SHELF_DEFAULTS} cfg @param {number} [light] */
function edgesIn(g, b, cfg, light = 1) {
  const threshold = cfg.edgeThreshold * light;
  let edges = 0;
  for (let y = b.y0; y < b.y1 - 1; y++) {
    for (let x = b.x0; x < b.x1 - 1; x++) {
      const i = y * g.width + x;
      const grad = Math.abs(g.data[i + 1] - g.data[i]) + Math.abs(g.data[i + g.width] - g.data[i]);
      if (grad > threshold) edges++;
    }
  }
  return edges / Math.max(1, (b.x1 - b.x0 - 1) * (b.y1 - b.y0 - 1));
}

/**
 * How full the zone is vs the reference, 0..1: the mean over columns of current / reference edge
 * density, each capped at 1. Plain columns of the reference (a price strip, a gap) are skipped.
 * @param {Gray} ref @param {Gray} cur @param {Rect} rect @param {typeof SHELF_DEFAULTS} [cfg] @param {number} [light]
 */
export function fillShare(ref, cur, rect, cfg = SHELF_DEFAULTS, light = lightRatio(ref, cur, rect, cfg)) {
  const b = bounds(ref, rect);
  if (!b) return 0;
  const width = (b.x1 - b.x0) / cfg.strips;
  const ratios = [];
  for (let k = 0; k < cfg.strips; k++) {
    const strip = { ...b, x0: Math.round(b.x0 + k * width), x1: Math.round(b.x0 + (k + 1) * width) };
    if (strip.x1 - strip.x0 < 2) continue;
    const refEdges = edgesIn(ref, strip, cfg);
    if (refEdges >= cfg.minEdgeDensity) ratios.push(Math.min(1, edgesIn(cur, strip, cfg, light) / refEdges));
  }
  return ratios.length ? ratios.reduce((a, v) => a + v, 0) / ratios.length : 0;
}

/**
 * Low checks in a row per zone, for alerting only when a low reading repeats.
 * @param {number[]} prev @param {(ZoneCheck | null)[]} results
 */
export function lowStreaks(prev, results) {
  return results.map((r, i) => (r?.status === 'low' || r?.status === 'maybe_empty' ? (prev[i] ?? 0) + 1 : 0));
}

/**
 * Compares one zone of the current snapshot with the full-shelf reference.
 * maybe_empty and low win over changed: an emptied shelf is also a changed one.
 * @param {Gray} ref @param {Gray} cur @param {Rect} rect @param {typeof SHELF_DEFAULTS} [cfg]
 * @returns {ZoneCheck}
 */
export function checkZone(ref, cur, rect, cfg = SHELF_DEFAULTS) {
  const unknown = { status: /** @type {ZoneStatus} */ ('unknown'), changed: 0, refEdges: 0, curEdges: 0, fill: 0 };
  if (ref.width !== cur.width || ref.height !== cur.height || !bounds(ref, rect)) return unknown;
  const refEdges = edgeDensity(ref, rect, cfg);
  if (refEdges < cfg.minEdgeDensity) return { ...unknown, refEdges };
  const light = lightRatio(ref, cur, rect, cfg);
  const curEdges = edgeDensity(cur, rect, cfg, light);
  const changed = changedShare(ref, cur, rect, cfg);
  const fill = fillShare(ref, cur, rect, cfg, light);
  /** @type {ZoneStatus} */
  let status = 'ok';
  if (fill <= cfg.emptyFill) status = 'maybe_empty';
  else if (fill < cfg.lowFill) status = 'low';
  else if (changed >= cfg.changedRatio) status = 'changed';
  return { status, changed, refEdges, curEdges, fill };
}
