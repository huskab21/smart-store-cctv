// Phone-camera demo: pick from shelf -> hand to pocket / chest / bag => SUSPICIOUS.
import { DEFAULTS } from './rules.js';
import { createTracks, isAnyHolding, stepTracks } from './tracks.js';
import { addLog, createStatus, createZoneDrawer, loadZones, saveZones, snapshot } from './ui.js';
import { drawScene } from './draw.js';
import { eventText } from './messages.js';
import { createShelfWatch } from './shelf-watch.js';
import { createRecorder } from './recorder.js';
import { ALERT_THRESHOLD } from './suspicion.js';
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
let tracks = createTracks();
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

// Each drawn shelf is added; a new bag replaces the old one.
const drawer = createZoneDrawer(canvas, (drawn) =>
  setZones('shelf' in drawn ? { ...zones, shelves: [...zones.shelves, drawn.shelf] } : { ...zones, bag: drawn.bag }),
);

/** @param {'shelf'|'bag'|null} mode */
function setDrawing(mode) {
  drawer.setMode(mode);
  stage.classList.toggle('is-drawing', mode !== null);
  shelfBtn.classList.toggle('is-active', mode === 'shelf');
  shelfBtn.textContent = mode === 'shelf' ? 'Дуусгах' : 'Тавиур зурах';
  bagBtn.classList.toggle('is-active', mode === 'bag');
}

/** @param {string} text */
function showError(text) {
  errorBox.textContent = text;
  errorBox.hidden = false;
}

/** @param {'left'|'right'} side @param {RuleEvent} event @param {number} now @param {number} who @param {string} tag */
function report(side, event, now, who, tag) {
  const { text: raw, isSuspicious } = eventText(side, event);
  const text = tag + raw;
  if (isSuspicious) status.suspicious(text, now);
  else status.normal(text, now);
  addLog(log, text, isSuspicious, isSuspicious ? snapshot(video, canvas) : null);
  recorder.addEvent(now, side, event, who);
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

    /** @type {Landmark[][]} */
    let poses;
    try {
      poses = vision.detectPoses(video, now);
    } catch {
      if (errorBox.hidden) showError('Хүн илрүүлэх загвар алдаа өглөө. Хуудсаа дахин ачаална уу.');
      return;
    }
    const isHolding = isAnyHolding(tracks);
    if (isHolding && frameNo % BAG_EVERY_N_FRAMES === 0) {
      const found = vision.detectBags(video, now);
      if (found.length > 0) {
        autoBags = found;
        bagsSeenAt = now;
      }
    }
    if (now - bagsSeenAt > BAG_HOLD_MS) autoBags = [];
    const bags = zones.bag ? [zones.bag, ...autoBags] : autoBags;

    const out = stepTracks(tracks, poses, zones.shelves, bags, now, DEFAULTS);
    tracks = out.tracks;
    const { people } = out;
    recorder.addFrame(now, poses, autoBags);
    const tagOf = (/** @type {number} */ id) => (people.length > 1 ? `Хүн ${id} · ` : '');
    for (const p of people) {
      for (const { side, event } of p.events) report(side, event, now, p.id, tagOf(p.id));
      if (p.alert) addLog(log, tagOf(p.id) + scoreAlertText(p.alert), true, snapshot(video, canvas));
    }
    const shelfNote = shelfWatch({ now, people: poses, shelves: zones.shelves, isHolding }, people.flatMap((p) => p.events));
    if (shelfNote) addLog(log, shelfNote.text, shelfNote.isSuspicious, shelfNote.isSuspicious ? snapshot(video, canvas) : null);
    meter.update(Math.max(0, ...people.map((p) => p.score)));

    if (poses.length === 0) status.normal('Хүн харагдахгүй байна', now);
    else if (zones.shelves.length === 0) status.normal('Эхлээд «Тавиур зурах»-аар тавиураа зурна уу', now);
    const views = people.map((p) => ({ lms: p.lms, body: p.body, hands: p.views, label: people.length > 1 ? `Хүн ${p.id}` : '' }));
    drawScene(ctx, { shelves: zones.shelves, bags, draft: drawer.getDraft(), people: views });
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
// While drawing the shelf the button reads «Дуусгах»: it closes the outline, or cancels with fewer than 3 corners.
shelfBtn.addEventListener('click', () => {
  if (drawer.getMode() !== 'shelf') setDrawing('shelf');
  else if (!drawer.finish()) setDrawing(null);
});
bagBtn.addEventListener('click', () => setDrawing(drawer.getMode() === 'bag' ? null : 'bag'));
clearBtn.addEventListener('click', () => setZones({ shelves: [], bag: null }));
recordBtn.addEventListener('click', () => void toggleRecording().catch(() => showError('Бичлэгийг хадгалж чадсангүй. Дахин оролдоно уу.')));
markBtn.addEventListener('click', () => addLog(log, `Тэмдэг #${recorder.addMark(performance.now())}`, false, null));
window.addEventListener('beforeunload', (e) => {
  if (recorder.isRecording()) e.preventDefault(); // warn before losing an unsaved recording
});
