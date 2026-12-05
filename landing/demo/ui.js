// UI helpers: drawing zones with touch/mouse, saved zones, status badge and event log.

/** @typedef {import('./rules.js').Rect} Rect */
/** @typedef {'shelf'|'bag'} ZoneKind */
/** @typedef {{shelf: Rect | null, bag: Rect | null}} Zones */

const STORAGE_KEY = 'concealDemo.zones.v1';
const MIN_SIZE = 0.03;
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
    if (!raw) return { shelf: null, bag: null };
    const parsed = /** @type {Record<string, unknown>} */ (JSON.parse(raw));
    return { shelf: isRect(parsed.shelf) ? parsed.shelf : null, bag: isRect(parsed.bag) ? parsed.bag : null };
  } catch {
    return { shelf: null, bag: null };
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
 * Drag a rectangle on the canvas while a mode is active.
 * @param {HTMLCanvasElement} canvas
 * @param {(kind: ZoneKind, rect: Rect) => void} onDone
 */
export function createZoneDrawer(canvas, onDone) {
  /** @type {ZoneKind | null} */
  let mode = null;
  /** @type {Rect | null} */
  let draft = null;

  /** @param {PointerEvent} e */
  const toNorm = (e) => {
    const box = canvas.getBoundingClientRect();
    return { x: clamp01((e.clientX - box.left) / box.width), y: clamp01((e.clientY - box.top) / box.height) };
  };

  canvas.addEventListener('pointerdown', (e) => {
    if (!mode) return;
    e.preventDefault();
    canvas.setPointerCapture(e.pointerId);
    const p = toNorm(e);
    draft = { x1: p.x, y1: p.y, x2: p.x, y2: p.y };
  });

  canvas.addEventListener('pointermove', (e) => {
    if (!mode || !draft) return;
    const p = toNorm(e);
    draft = { ...draft, x2: p.x, y2: p.y };
  });

  canvas.addEventListener('pointerup', () => {
    if (!mode || !draft) return;
    const rect = {
      x1: Math.min(draft.x1, draft.x2),
      y1: Math.min(draft.y1, draft.y2),
      x2: Math.max(draft.x1, draft.x2),
      y2: Math.max(draft.y1, draft.y2),
    };
    const kind = mode;
    draft = null;
    if (rect.x2 - rect.x1 < MIN_SIZE || rect.y2 - rect.y1 < MIN_SIZE) return; // a tap, not a drag
    mode = null;
    onDone(kind, rect);
  });

  return {
    /** @param {ZoneKind | null} next */
    setMode(next) {
      mode = next;
      draft = null;
    },
    getMode: () => mode,
    getDraft: () => draft,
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
