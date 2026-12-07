// UI helpers: drawing zones with touch/mouse, saved zones, status badge and event log.
import { toShelf } from './rules.js';

/** @typedef {import('./rules.js').Rect} Rect @typedef {import('./rules.js').Point} Point @typedef {import('./rules.js').Polygon} Polygon */
/** @typedef {'shelf'|'bag'} ZoneKind */
/** @typedef {{shelves: Polygon[], bag: Rect | null}} Zones */

const STORAGE_KEY = 'concealDemo.zones.v1';
const MIN_SIZE = 0.03;
const CLOSE_DIST = 0.04; // a tap this close to the first corner closes the shelf outline
const LOG_LIMIT = 30;

/** @param {unknown} v @returns {v is Rect} */
function isRect(v) {
  if (typeof v !== 'object' || v === null) return false;
  const r = /** @type {Record<string, unknown>} */ (v);
  return ['x1', 'y1', 'x2', 'y2'].every((k) => typeof r[k] === 'number' && Number.isFinite(r[k]));
}

/** @returns {Zones} */
export function loadZones() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return { shelves: [], bag: null };
    const parsed = /** @type {Record<string, unknown>} */ (JSON.parse(raw));
    // Older saves hold one shelf under `shelf`.
    const list = Array.isArray(parsed.shelves) ? parsed.shelves : [parsed.shelf];
    const shelves = list.map(toShelf).filter((s) => s !== null);
    return { shelves, bag: isRect(parsed.bag) ? parsed.bag : null };
  } catch {
    return { shelves: [], bag: null };
  }
}

/** @param {Zones} zones */
export function saveZones(zones) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(zones));
  } catch {
    // storage blocked (private mode): zones just won't be remembered
  }
}

/** @param {number} v */
const clamp01 = (v) => Math.min(1, Math.max(0, v));

/**
 * Shelf: tap corner by corner; a tap on the first corner (or finish()) closes the outline.
 * Bag: drag a rectangle.
 * @param {HTMLCanvasElement} canvas
 * @param {(drawn: {shelf: Polygon} | {bag: Rect}) => void} onDone
 */
export function createZoneDrawer(canvas, onDone) {
  /** @type {ZoneKind | null} */
  let mode = null;
  /** @type {Rect | null} */
  let dragRect = null;
  /** @type {Point[]} */
  let corners = [];
  /** @type {Point | null} */
  let hover = null;

  /** @param {PointerEvent} e @returns {Point} */
  const toNorm = (e) => {
    const box = canvas.getBoundingClientRect();
    return { x: clamp01((e.clientX - box.left) / box.width), y: clamp01((e.clientY - box.top) / box.height) };
  };

  const reset = () => {
    dragRect = null;
    corners = [];
    hover = null;
  };

  /** @param {{shelf: Polygon} | {bag: Rect}} drawn */
  const done = (drawn) => {
    mode = null;
    reset();
    onDone(drawn);
  };

  canvas.addEventListener('pointerdown', (e) => {
    if (!mode) return;
    e.preventDefault();
    const p = toNorm(e);
    if (mode === 'shelf') {
      const first = corners[0];
      if (first && corners.length >= 3 && Math.hypot(p.x - first.x, p.y - first.y) < CLOSE_DIST) done({ shelf: corners });
      else corners = [...corners, p];
      return;
    }
    canvas.setPointerCapture(e.pointerId);
    dragRect = { x1: p.x, y1: p.y, x2: p.x, y2: p.y };
  });

  canvas.addEventListener('pointermove', (e) => {
    if (!mode) return;
    const p = toNorm(e);
    if (mode === 'shelf') hover = p;
    else if (dragRect) dragRect = { ...dragRect, x2: p.x, y2: p.y };
  });

  canvas.addEventListener('pointerup', () => {
    if (mode !== 'bag' || !dragRect) return;
    const rect = {
      x1: Math.min(dragRect.x1, dragRect.x2),
      y1: Math.min(dragRect.y1, dragRect.y2),
      x2: Math.max(dragRect.x1, dragRect.x2),
      y2: Math.max(dragRect.y1, dragRect.y2),
    };
    dragRect = null;
    if (rect.x2 - rect.x1 < MIN_SIZE || rect.y2 - rect.y1 < MIN_SIZE) return; // a tap, not a drag
    done({ bag: rect });
  });

  return {
    /** @param {ZoneKind | null} next */
    setMode(next) {
      mode = next;
      reset();
    },
    getMode: () => mode,
    /** Closes the shelf outline. @returns {boolean} false when fewer than 3 corners */
    finish() {
      if (mode !== 'shelf' || corners.length < 3) return false;
      done({ shelf: corners });
      return true;
    },
    /** @returns {Rect | Point[] | null} rectangle being dragged, or shelf corners plus the pointer */
    getDraft: () => (mode === 'shelf' ? (hover ? [...corners, hover] : corners) : dragRect),
  };
}

/**
 * @param {HTMLElement} badge @param {HTMLElement} detail
 */
export function createStatus(badge, detail) {
  let suspiciousUntil = 0;
  return {
    /** @param {string} text @param {number} now */
    normal(text, now) {
      if (now < suspiciousUntil) return; // keep the red badge visible for a while
      badge.className = 'status status--ok';
      badge.textContent = 'ХЭВИЙН';
      detail.textContent = text;
    },
    /** @param {string} text @param {number} now */
    suspicious(text, now) {
      suspiciousUntil = now + 5000;
      badge.className = 'status status--bad';
      badge.textContent = 'СЭЖИГТЭЙ';
      detail.textContent = text;
    },
    /** @param {string} text */
    off(text) {
      badge.className = 'status status--idle';
      badge.textContent = 'Унтраатай';
      detail.textContent = text;
    },
  };
}

/**
 * @param {HTMLUListElement} list @param {string} text @param {boolean} isBad @param {string | null} snapshotUrl
 */
export function addLog(list, text, isBad, snapshotUrl) {
  const item = document.createElement('li');
  if (isBad) item.className = 'is-bad';
  const time = document.createElement('time');
  time.textContent = new Date().toLocaleTimeString('mn-MN', { hour12: false });
  const label = document.createElement('span');
  label.textContent = text;
  item.append(time, label);
  if (snapshotUrl) {
    const img = document.createElement('img');
    img.src = snapshotUrl;
    img.alt = 'Сэжигтэй мөчийн зураг';
    item.append(img);
  }
  list.prepend(item);
  while (list.children.length > LOG_LIMIT) list.lastElementChild?.remove();
}

/** Small JPEG of the current frame with the overlay, for the event log. @param {HTMLVideoElement} video @param {HTMLCanvasElement} canvas */
export function snapshot(video, canvas) {
  const shot = document.createElement('canvas');
  shot.width = 320;
  shot.height = Math.round((320 * canvas.height) / canvas.width);
  const sctx = shot.getContext('2d');
  if (!sctx) return null;
  sctx.drawImage(video, 0, 0, shot.width, shot.height);
  sctx.drawImage(canvas, 0, 0, shot.width, shot.height);
  return shot.toDataURL('image/jpeg', 0.7);
}
