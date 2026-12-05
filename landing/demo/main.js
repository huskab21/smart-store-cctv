// Phone-camera demo: pick from shelf -> hand to pocket / chest / bag => SUSPICIOUS.
import { DEFAULTS, LM, bodyZones, classifyZone, createHandState, handPoint, stepHand } from './rules.js';
import { addLog, createStatus, createZoneDrawer, loadZones, saveZones } from './ui.js';
import { drawScene } from './draw.js';

/** @typedef {import('./rules.js').Rect} Rect @typedef {import('./rules.js').Landmark} Landmark @typedef {import('./rules.js').RuleEvent} RuleEvent @typedef {import('./rules.js').HandState} HandState */

const BAG_EVERY_N_FRAMES = 5;
const BAG_HOLD_MS = 800; // keep detected bag boxes this long so short misses don't reset the dwell
const SIDES = /** @type {const} */ (['left', 'right']);
const SIDE_NAME = { left: 'Зүүн гар', right: 'Баруун гар' };
const PLACE_NAME = { pocket: 'халаас', chest: 'өвөр', bag: 'уут / цүнх' };

/** @param {string} id */
function byId(id) {
  const el = document.getElementById(id);
  if (!el) throw new Error(`missing #${id}`);
  return el;
}

const video = /** @type {HTMLVideoElement} */ (byId('video'));
const canvas = /** @type {HTMLCanvasElement} */ (byId('overlay'));
const stage = byId('stage');
const errorBox = byId('error');
const log = /** @type {HTMLUListElement} */ (byId('log'));
const startBtn = /** @type {HTMLButtonElement} */ (byId('start'));
const shelfBtn = /** @type {HTMLButtonElement} */ (byId('drawShelf'));
const bagBtn = /** @type {HTMLButtonElement} */ (byId('drawBag'));
const clearBtn = /** @type {HTMLButtonElement} */ (byId('clearZones'));
const ctx = /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d'));
const status = createStatus(byId('status'), byId('detail'));

let zones = loadZones();
/** @type {Record<'left'|'right', HandState>} */
let hands = { left: createHandState(0), right: createHandState(0) };
/** @type {Rect[]} */
let autoBags = [];
let bagsSeenAt = 0;
let frameNo = 0, lastTs = -1;
/** @type {{x:number, y:number} | null} */
let lastHipCenter = null;

const drawer = createZoneDrawer(canvas, (kind, rect) => {
  zones = { ...zones, [kind]: rect };
  saveZones(zones);
  setDrawing(null);
});

/** @param {'shelf'|'bag'|null} mode */
function setDrawing(mode) {
  drawer.setMode(mode);
  stage.classList.toggle('is-drawing', mode !== null);
  shelfBtn.classList.toggle('is-active', mode === 'shelf');
  bagBtn.classList.toggle('is-active', mode === 'bag');
}

/** @param {string} text */
function showError(text) {
  errorBox.textContent = text;
  errorBox.hidden = false;
}

/** Small JPEG of the current frame with the overlay, for the event log. */
function snapshot() {
  const shot = document.createElement('canvas');
  shot.width = 320;
  shot.height = Math.round((320 * canvas.height) / canvas.width);
  const sctx = shot.getContext('2d');
  if (!sctx) return null;
  sctx.drawImage(video, 0, 0, shot.width, shot.height);
  sctx.drawImage(canvas, 0, 0, shot.width, shot.height);
  return shot.toDataURL('image/jpeg', 0.7);
}

/** @param {'left'|'right'} side @param {RuleEvent} event @param {number} now */
function report(side, event, now) {
  const who = SIDE_NAME[side];
  if (event.type === 'suspicious') {
    const text = `${who}: тавиураас авсан зүйлээ ${PLACE_NAME[event.place]} руу хийлээ`;
    status.suspicious(text, now);
    addLog(log, text, true, snapshot());
    return;
  }
  const texts = {
    picked: `${who}: тавиураас бараа авлаа`,
    put_back: `${who}: барааг буцааж тавилаа`,
    hold_timeout: `${who}: бараа гартаа удсан тул хяналтаас хаслаа`,
    hand_in_pocket: `${who}: хоосон гараа халаасандаа хийлээ (хэвийн)`,
  };
  status.normal(texts[event.type], now);
  addLog(log, texts[event.type], false, null);
}

/** Reset hand states when a different person seems to appear (big jump of the hip centre). @param {Landmark[]} lms @param {number} now */
function checkPersonSwap(lms, now) {
  const l = lms[LM.L_HIP];
  const r = lms[LM.R_HIP];
  if (!l || !r || (l.visibility ?? 1) < 0.5 || (r.visibility ?? 1) < 0.5) return;
  const centre = { x: (l.x + r.x) / 2, y: (l.y + r.y) / 2 };
  if (lastHipCenter && Math.hypot(centre.x - lastHipCenter.x, centre.y - lastHipCenter.y) > 0.25) {
    hands = { left: createHandState(now), right: createHandState(now) };
  }
  lastHipCenter = centre;
}

/** @param {import('./vision.js').Vision} vision */
function loop(vision) {
  const tick = () => {
    requestAnimationFrame(tick);
    const now = performance.now();
    if (video.readyState < 2 || now <= lastTs) return;
    lastTs = now;
    frameNo += 1;

    /** @type {Landmark[] | null} */
    let lms;
    try {
      lms = vision.detectPose(video, now);
    } catch {
      if (errorBox.hidden) showError('Хүн илрүүлэх загвар алдаа өглөө. Хуудсаа дахин ачаална уу.');
      return;
    }
    if (lms) checkPersonSwap(lms, now);
    const isHolding = SIDES.some((s) => hands[s].phase === 'holding');
    if (isHolding && frameNo % BAG_EVERY_N_FRAMES === 0) {
      const found = vision.detectBags(video, now);
      if (found.length > 0) {
        autoBags = found;
        bagsSeenAt = now;
      }
    }
    if (now - bagsSeenAt > BAG_HOLD_MS) autoBags = [];
    const bags = zones.bag ? [zones.bag, ...autoBags] : autoBags;

    const body = lms ? bodyZones(lms, DEFAULTS) : null;
    const views = SIDES.map((side) => {
      const point = lms ? handPoint(lms, side, DEFAULTS.minVisibility) : null;
      const zone = classifyZone(point, body, zones.shelf, bags);
      const out = stepHand(hands[side], zone, now, DEFAULTS);
      hands[side] = out.state;
      if (out.event) report(side, out.event, now);
      return { point, isHolding: out.state.phase === 'holding' };
    });

    if (!lms) status.normal('Хүн харагдахгүй байна', now);
    else if (!zones.shelf) status.normal('Эхлээд «Тавиур зурах»-аар тавиураа зурна уу', now);
    drawScene(ctx, { shelf: zones.shelf, bags, draft: drawer.getDraft(), lms, body, hands: views });
  };
  requestAnimationFrame(tick);
}

async function start() {
  startBtn.disabled = true;
  errorBox.hidden = true;
  if (!navigator.mediaDevices?.getUserMedia) {
    showError('Камер зөвхөн HTTPS хаяг эсвэл localhost дээр ажиллана.');
    startBtn.disabled = false;
    return;
  }
  status.off('Загвар татаж байна… (эхний удаа 10–20 сек)');
  /** @type {import('./vision.js').Vision} */
  let vision;
  try {
    const mod = await import('./vision.js');
    vision = await mod.loadVision();
  } catch {
    showError('Загвар татаж чадсангүй. Интернэтээ шалгаад дахин оролдоно уу.');
    startBtn.disabled = false;
    return;
  }
  try {
    video.srcObject = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'environment', width: { ideal: 640 }, height: { ideal: 480 } },
      audio: false,
    });
    await video.play();
  } catch (err) {
    const denied = err instanceof DOMException && err.name === 'NotAllowedError';
    showError(denied ? 'Камерын зөвшөөрөл өгөөгүй байна. Browser-ийн тохиргооноос зөвшөөрөөд дахин дарна уу.' : 'Камер нээж чадсангүй. Өөр апп камер ашиглаж байгаа эсэхийг шалгана уу.');
    startBtn.disabled = false;
    return;
  }
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  stage.style.aspectRatio = `${video.videoWidth} / ${video.videoHeight}`;
  startBtn.hidden = true;
  [shelfBtn, bagBtn, clearBtn].forEach((b) => (b.disabled = false));
  status.normal('Бэлэн. Тавиураа зураад туршаарай.', performance.now());
  loop(vision);
}

startBtn.addEventListener('click', () => void start());
shelfBtn.addEventListener('click', () => setDrawing(drawer.getMode() === 'shelf' ? null : 'shelf'));
bagBtn.addEventListener('click', () => setDrawing(drawer.getMode() === 'bag' ? null : 'bag'));
clearBtn.addEventListener('click', () => {
  zones = { shelf: null, bag: null };
  saveZones(zones);
  setDrawing(null);
});
