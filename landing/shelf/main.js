// Empty-shelf check page: the owner draws shelf zones, takes a photo of the full shelf, then
// each check compares the zones with it (shelf-diff.js). Everything stays in the browser.
import { createZoneDrawer, addLog } from '../demo/ui.js';
import { SHELF_DEFAULTS, checkZone, lowStreaks } from './shelf-diff.js';
import { isReady, drawCover, grabGray, drawZones, thumbnail, zoneText } from './view.js';

/**
 * @typedef {import('../demo/rules.js').Rect} Rect
 * @typedef {import('./shelf-diff.js').Gray} Gray
 * @typedef {import('./shelf-diff.js').ZoneCheck} ZoneCheck
 * @typedef {import('./view.js').Source} Source
 */

const STORAGE_KEY = 'shelf-check-zones';
const AUTO_MS = 10_000;

/** @param {string} id */
const el = (id) => /** @type {HTMLElement} */ (document.getElementById(id));
const canvas = /** @type {HTMLCanvasElement} */ (el('view'));
const ctx = /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d'));
const detail = el('detail');
const errorBox = el('error');
const log = /** @type {HTMLUListElement} */ (el('log'));
const buttons = {
  camera: /** @type {HTMLButtonElement} */ (el('camera')),
  addZone: /** @type {HTMLButtonElement} */ (el('addZone')),
  clearZones: /** @type {HTMLButtonElement} */ (el('clearZones')),
  setReference: /** @type {HTMLButtonElement} */ (el('setReference')),
  check: /** @type {HTMLButtonElement} */ (el('check')),
};
const photoInput = /** @type {HTMLInputElement} */ (el('photo'));
const autoBox = /** @type {HTMLInputElement} */ (el('auto'));

/** @type {Source | null} */
let source = null;
/** @type {Gray | null} */
let reference = null;
/** @type {Rect[]} */
let zones = loadShelfZones();
/** @type {(ZoneCheck | null)[]} */
let results = zones.map(() => null);
let streaks = /** @type {number[]} */ ([]); // low checks in a row per zone
/** @type {number | null} */
let autoTimer = null;

/** @param {unknown} v @returns {v is Rect} */
function isRect(v) {
  return typeof v === 'object' && v !== null && ['x1', 'y1', 'x2', 'y2'].every((k) => typeof Reflect.get(v, k) === 'number');
}

/** @returns {Rect[]} */
function loadShelfZones() {
  try {
    const parsed = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '[]');
    return Array.isArray(parsed) ? parsed.filter(isRect) : [];
  } catch {
    return [];
  }
}

function saveShelfZones() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(zones));
  } catch {
    // Private mode: zones still work until the page is closed.
  }
}

/** @param {string | null} text */
function showError(text) {
  errorBox.hidden = !text;
  errorBox.textContent = text ?? '';
}

function refreshButtons() {
  const ready = isReady(source);
  buttons.addZone.disabled = !ready;
  buttons.clearZones.disabled = zones.length === 0;
  buttons.setReference.disabled = !ready || zones.length === 0;
  buttons.check.disabled = !ready || !reference || zones.length === 0;
  autoBox.disabled = buttons.check.disabled || !(source instanceof HTMLVideoElement);
  if (autoBox.disabled && autoBox.checked) setAuto(false);
}

// A shelf level here is a dragged rectangle: the drawer's 'bag' mode (its 'shelf' mode taps a polygon for the demo).
const drawer = createZoneDrawer(canvas, ({ bag: rect }) => {
  if (!rect) return;
  zones = [...zones, rect];
  results = [...results, null];
  reference = null; // a new zone needs a new full-shelf photo
  saveShelfZones();
  el('stage').classList.remove('is-drawing');
  detail.textContent = `${zones.length} тавиур байна. Бараа дүүрэн үед «Дүүрэн үеийнх болгох» дарна уу.`;
  refreshButtons();
});

function render() {
  ctx.fillStyle = '#0b0d12';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  if (source && isReady(source)) drawCover(ctx, source, canvas.width, canvas.height);
  const draft = drawer.getDraft();
  drawZones(ctx, zones, results, Array.isArray(draft) ? null : draft);
  requestAnimationFrame(render);
}

async function startCamera() {
  showError(null);
  if (!navigator.mediaDevices?.getUserMedia) {
    showError('Энэ хөтөч камер дэмжихгүй байна. Chrome эсвэл Safari-гаар нээнэ үү.');
    return;
  }
  try {
    const video = document.createElement('video');
    video.muted = true;
    video.playsInline = true;
    video.srcObject = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'environment', width: { ideal: 1280 }, height: { ideal: 960 } },
      audio: false,
    });
    await video.play();
    source = video;
    reference = null;
    detail.textContent = 'Камер асалаа. «Тавиур нэмэх» дараад тавиурын давхрыг чирж зурна уу.';
  } catch {
    showError('Камер нээгдсэнгүй. Хөтчид камерын зөвшөөрөл өгөөд дахин оролдоно уу.');
  }
  refreshButtons();
}

/** @param {File} file */
function loadPhoto(file) {
  showError(null);
  const img = new Image();
  img.onload = () => {
    source = img;
    detail.textContent = reference
      ? 'Шинэ зураг орлоо. «Шалгах» дарна уу.'
      : 'Зураг орлоо. Тавиураа зураад «Дүүрэн үеийнх болгох» дарна уу.';
    refreshButtons();
  };
  img.onerror = () => showError('Зургийг уншиж чадсангүй. JPG эсвэл PNG зураг сонгоно уу.');
  img.src = URL.createObjectURL(file);
}

function setReference() {
  if (!source) return;
  reference = grabGray(source);
  results = zones.map(() => null);
  streaks = [];
  detail.textContent = reference
    ? 'Дүүрэн үеийн зураг хадгалагдлаа. Бараа авсны дараа «Шалгах» дарна уу.'
    : 'Зураг авч чадсангүй. Дахин оролдоно уу.';
  refreshButtons();
}

function runCheck() {
  if (!source || !reference) return;
  const current = grabGray(source);
  if (!current) {
    showError('Зураг авч чадсангүй. Дахин оролдоно уу.');
    return;
  }
  const ref = reference;
  results = zones.map((z) => checkZone(ref, current, z));
  streaks = lowStreaks(streaks, results);
  const flagged = results.flatMap((r, i) => (r && r.status !== 'ok' ? [zoneText(r, i)] : []));
  const need = autoBox.checked ? SHELF_DEFAULTS.confirmChecks : 1; // one manual check is enough
  const isBad = streaks.some((n) => n >= need);
  detail.textContent = flagged.length ? flagged.join(' · ') : 'Бүх тавиур хэвийн.';
  requestAnimationFrame(() => addLog(log, detail.textContent ?? '', isBad, isBad ? thumbnail(canvas) : null));
}

/** @param {boolean} isOn */
function setAuto(isOn) {
  autoBox.checked = isOn;
  if (autoTimer !== null) clearInterval(autoTimer);
  autoTimer = isOn ? window.setInterval(runCheck, AUTO_MS) : null;
}

buttons.camera.addEventListener('click', startCamera);
photoInput.addEventListener('change', () => {
  const file = photoInput.files?.[0];
  if (file) loadPhoto(file);
  photoInput.value = '';
});
buttons.addZone.addEventListener('click', () => {
  drawer.setMode('bag');
  el('stage').classList.add('is-drawing');
  detail.textContent = 'Тавиурын нэг давхрыг чирж зурна уу.';
});
buttons.clearZones.addEventListener('click', () => {
  zones = [];
  results = [];
  reference = null;
  saveShelfZones();
  detail.textContent = 'Тавиурууд арилгагдлаа.';
  refreshButtons();
});
buttons.setReference.addEventListener('click', setReference);
buttons.check.addEventListener('click', runCheck);
autoBox.addEventListener('change', () => setAuto(autoBox.checked));

refreshButtons();
render();
