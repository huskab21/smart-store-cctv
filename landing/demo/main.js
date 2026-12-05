// Phone-camera demo: pick from shelf -> hand to pocket / chest / bag => SUSPICIOUS.
import { DEFAULTS } from './rules.js';
import { SIDES, createTracker, stepFrame } from './pipeline.js';
import { addLog, createStatus, createZoneDrawer, loadZones, saveZones, snapshot } from './ui.js';
import { drawScene } from './draw.js';
import { eventText } from './messages.js';
import { createShelfWatch } from './shelf-watch.js';
import { createRecorder } from './recorder.js';
import { ALERT_THRESHOLD, createSuspicion, stepSuspicion } from './suspicion.js';
import { createScoreMeter, scoreAlertText } from './score-meter.js';

/** @typedef {import('./rules.js').Rect} Rect @typedef {import('./rules.js').Landmark} Landmark @typedef {import('./rules.js').RuleEvent} RuleEvent */

const BAG_EVERY_N_FRAMES = 5;
const BAG_HOLD_MS = 800; // keep detected bag boxes this long so short misses don't reset the dwell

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
const recordBtn = /** @type {HTMLButtonElement} */ (byId('record'));
const markBtn = /** @type {HTMLButtonElement} */ (byId('mark'));
const ctx = /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d'));
const status = createStatus(byId('status'), byId('detail'));
const meter = createScoreMeter(byId('score'), ALERT_THRESHOLD);

let zones = loadZones();
let tracker = createTracker(0);
let suspicion = createSuspicion();
const shelfWatch = createShelfWatch(video);
const recorder = createRecorder();
/** @type {Rect[]} */
let autoBags = [];
let bagsSeenAt = 0;
let frameNo = 0, lastTs = -1;

/** @param {typeof zones} next */
function setZones(next) {
  zones = next;
  saveZones(zones);
  recorder.addZones(performance.now(), zones);
  setDrawing(null);
}

const drawer = createZoneDrawer(canvas, (kind, rect) => setZones({ ...zones, [kind]: rect }));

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

/** @param {'left'|'right'} side @param {RuleEvent} event @param {number} now */
function report(side, event, now) {
  const { text, isSuspicious } = eventText(side, event);
  if (isSuspicious) status.suspicious(text, now);
  else status.normal(text, now);
  addLog(log, text, isSuspicious, isSuspicious ? snapshot(video, canvas) : null);
  recorder.addEvent(now, side, event);
}

async function toggleRecording() {
  if (recorder.isRecording()) {
    recordBtn.disabled = true;
    const { frames, hasVideo } = await recorder.stop();
    recordBtn.textContent = 'Бичих';
    recordBtn.classList.remove('is-active');
    markBtn.disabled = true;
    recordBtn.disabled = false;
    addLog(log, `Бичлэг хадгаллаа: ${frames} кадр${hasVideo ? ' + видео' : ' (видео энэ browser дээр бичигдэхгүй)'}`, false, null);
    return;
  }
  if (!(video.srcObject instanceof MediaStream)) return;
  recorder.start(video.srcObject, zones, DEFAULTS, performance.now());
  recordBtn.textContent = 'Зогсоох';
  recordBtn.classList.add('is-active');
  markBtn.disabled = false;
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
    const isHolding = SIDES.some((s) => tracker.hands[s].phase === 'holding');
    if (isHolding && frameNo % BAG_EVERY_N_FRAMES === 0) {
      const found = vision.detectBags(video, now);
      if (found.length > 0) {
        autoBags = found;
        bagsSeenAt = now;
      }
    }
    if (now - bagsSeenAt > BAG_HOLD_MS) autoBags = [];
    const bags = zones.bag ? [zones.bag, ...autoBags] : autoBags;

    const out = stepFrame(tracker, lms, zones.shelf, bags, now, DEFAULTS);
    tracker = out.tracker;
    recorder.addFrame(now, lms, autoBags);
    for (const { side, event } of out.events) report(side, event, now);
    const shelfNote = shelfWatch({ now, lms, shelf: zones.shelf, isHolding }, out.events);
    if (shelfNote) addLog(log, shelfNote.text, shelfNote.isSuspicious, shelfNote.isSuspicious ? snapshot(video, canvas) : null);
    const scored = stepSuspicion(suspicion, lms, zones.shelf, out.events.map((e) => e.event), now);
    suspicion = scored.state;
    meter.update(scored.score);
    if (scored.alert) addLog(log, scoreAlertText(scored.alert), true, snapshot(video, canvas));
    const { body, views } = out;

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
  [shelfBtn, bagBtn, clearBtn, recordBtn].forEach((b) => (b.disabled = false));
  status.normal('Бэлэн. Тавиураа зураад туршаарай.', performance.now());
  loop(vision);
}

startBtn.addEventListener('click', () => void start());
shelfBtn.addEventListener('click', () => setDrawing(drawer.getMode() === 'shelf' ? null : 'shelf'));
bagBtn.addEventListener('click', () => setDrawing(drawer.getMode() === 'bag' ? null : 'bag'));
clearBtn.addEventListener('click', () => setZones({ shelf: null, bag: null }));
recordBtn.addEventListener('click', () => void toggleRecording().catch(() => showError('Бичлэгийг хадгалж чадсангүй. Дахин оролдоно уу.')));
markBtn.addEventListener('click', () => addLog(log, `Тэмдэг #${recorder.addMark(performance.now())}`, false, null));
window.addEventListener('beforeunload', (e) => {
  if (recorder.isRecording()) e.preventDefault(); // warn before losing an unsaved recording
});
