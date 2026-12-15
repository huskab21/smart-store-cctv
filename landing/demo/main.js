// Phone-camera demo: pick from shelf -> hand to pocket / chest / bag => SUSPICIOUS.
// Two detectors feed one suspicion score: the zone rules (rules.js) and the trained action model (action-watch.js).
import { DEFAULTS } from './rules.js';
import { TRACK_DEFAULTS, createTracks, isAnyHolding, stepTracks } from './tracks.js';
import { addLog, createStatus, createZoneDrawer, loadZones, saveZones, snapshot } from './ui.js';
import { drawScene } from './draw.js';
import { MODEL_FAILED_TEXT, eventText, modelReadyText, modelText } from './messages.js';
import { createShelfWatch } from './shelf-watch.js';
import { createRecorder } from './recorder.js';
import { cameraError, openCamera } from './camera.js';
import { ALERT_THRESHOLD } from './suspicion.js';
import { createScoreMeter, scoreAlertText } from './score-meter.js';
import { createSuspects } from './suspects.js';
import { createEventClips } from './clip-view.js';
import { loadModel } from './action-watch.js';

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
const fileInput = /** @type {HTMLInputElement} */ (byId('videoFile'));
const shelfBtn = /** @type {HTMLButtonElement} */ (byId('drawShelf'));
const bagBtn = /** @type {HTMLButtonElement} */ (byId('drawBag'));
const clearBtn = /** @type {HTMLButtonElement} */ (byId('clearZones'));
const recordBtn = /** @type {HTMLButtonElement} */ (byId('record'));
const markBtn = /** @type {HTMLButtonElement} */ (byId('mark'));
const ctx = /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d'));
const status = createStatus(byId('status'), byId('detail'));
const meter = createScoreMeter(byId('score'), ALERT_THRESHOLD);

let zones = loadZones();
let rules = DEFAULTS; // gets the video's aspect once it opens
let tracks = createTracks();
const shelfWatch = createShelfWatch(video);
const recorder = createRecorder();
const clips = createEventClips(video, canvas);
/** Looping clip from 2.5 s before to 2.5 s after a suspicious moment. @param {number} now @param {string} text */
const evidence = (now, text) => clips.evidence(now, text, snapshot(video, canvas));
const suspectBtn = /** @type {HTMLButtonElement} */ (byId('addSuspect'));
const suspects = createSuspects({ button: suspectBtn, video, canvas, log, status, evidence });
/** @type {Rect[]} */
let autoBags = [];
let bagsSeenAt = 0;
let frameNo = 0, lastTs = -1;
/** Trained on labelled clips by services/vision/train.py. @type {import('./action-model.js').ActionModel | null} */
let actionModel = null;
fetch('action-model.json')
  .then((res) => (res.ok ? res.json() : null))
  .then((spec) => {
    if (!spec) return; // no model file: the rules work without it
    actionModel = loadModel(spec);
    addLog(log, modelReadyText(actionModel), false, null);
  })
  .catch(() => addLog(log, MODEL_FAILED_TEXT, false, null)); // offline, or a file made for other features

/** @param {typeof zones} next */
function setZones(next) {
  zones = next;
  saveZones(zones);
  recorder.addZones(performance.now(), zones);
  setDrawing(null);
}

const drawer = createZoneDrawer(canvas, (patch) => setZones({ ...zones, ...patch }));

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
  addLog(log, text, isSuspicious, isSuspicious ? evidence(now, text) : null);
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
  const stream = video.srcObject instanceof MediaStream ? video.srcObject : video.captureStream();
  recorder.start(stream, zones, rules, performance.now());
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

    const out = stepTracks(tracks, poses, zones.shelf, bags, now, rules, TRACK_DEFAULTS, actionModel);
    tracks = out.tracks;
    const { people } = out;
    recorder.addFrame(now, poses, autoBags);
    const tagOf = (/** @type {number} */ id) => (people.length > 1 ? `Хүн ${id} · ` : '');
    for (const p of people) {
      for (const { side, event } of p.events) report(side, event, now, p.id, tagOf(p.id));
      if (p.ai?.hit) addLog(log, tagOf(p.id) + modelText(p.ai.hit), false, null); // turns red below only if the score agrees
      if (p.alert) {
        const text = tagOf(p.id) + scoreAlertText(p.alert);
        if (p.ai?.hit) status.suspicious(text, now); // an alert the model set off has no rule event to turn the badge red
        addLog(log, text, true, evidence(now, text));
      }
    }
    const modelAlert = people.find((p) => p.ai?.hit && p.alert)?.ai?.hit ?? null;
    const shelfNote = shelfWatch({ now, people: poses, shelf: zones.shelf, isHolding }, people.flatMap((p) => p.events), modelAlert);
    if (shelfNote) addLog(log, shelfNote.text, shelfNote.isSuspicious, shelfNote.isSuspicious ? evidence(now, shelfNote.text) : null);
    meter.update(Math.max(0, ...people.map((p) => p.score)));
    suspects.update(people, now);
    const seenSuspect = people.map((p) => suspects.nameOf(p.id)).find(Boolean);
    if (seenSuspect) status.suspicious(`${seenSuspect} камерт харагдаж байна`, now); // stay red while they are on screen

    if (poses.length === 0) status.normal('Хүн харагдахгүй байна', now);
    else if (!zones.shelf) status.normal('Эхлээд «Тавиур зурах»-аар тавиураа зурна уу', now);
    const views = people.map((p) => {
      const name = suspects.nameOf(p.id);
      const label = [people.length > 1 ? `Хүн ${p.id}` : '', name ?? ''].filter(Boolean).join(' · ');
      const note = p.ai && p.ai.prob !== null ? `AI ${Math.round(p.ai.prob * 100)}%` : ''; // the model's chance of "not normal" right now
      return { lms: p.lms, body: p.body, hands: p.views, label, note, isSuspicious: p.score >= ALERT_THRESHOLD || name !== null };
    });
    drawScene(ctx, { shelf: zones.shelf, bags, draft: drawer.getDraft(), people: views });
    clips.capture(now); // after drawing, so clips show the skeleton and zones too
  };
  requestAnimationFrame(tick);
}

/** @param {() => Promise<void>} openSource @param {(err: unknown) => string} errorText */
async function start(openSource, errorText) {
  const enable = (/** @type {boolean} */ on) => [startBtn, fileInput].forEach((el) => (el.disabled = !on));
  enable(false);
  errorBox.hidden = true;
  status.off('Загвар татаж байна… (эхний удаа 10–20 сек)');
  /** @type {import('./vision.js').Vision} */
  let vision;
  try {
    const mod = await import('./vision.js');
    vision = await mod.loadVision();
  } catch {
    showError('Загвар татаж чадсангүй. Интернэтээ шалгаад дахин оролдоно уу.');
    enable(true);
    return;
  }
  try {
    await openSource();
  } catch (err) {
    showError(errorText(err));
    enable(true);
    return;
  }
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  rules = { ...DEFAULTS, aspect: video.videoWidth / video.videoHeight };
  stage.style.aspectRatio = `${video.videoWidth} / ${video.videoHeight}`;
  startBtn.hidden = true;
  fileInput.closest('label')?.setAttribute('hidden', '');
  [shelfBtn, bagBtn, clearBtn, recordBtn, suspectBtn].forEach((b) => (b.disabled = false));
  status.normal('Бэлэн. Тавиураа зураад туршаарай.', performance.now());
  loop(vision);
}

startBtn.addEventListener('click', () => {
  if (!navigator.mediaDevices?.getUserMedia) return showError('Камер зөвхөн HTTPS хаяг эсвэл localhost дээр ажиллана.');
  void start(() => openCamera(video), cameraError);
});
// A saved CCTV clip instead of the live camera, to test the rules on real footage.
fileInput.addEventListener('change', () => {
  const file = fileInput.files?.[0];
  if (!file) return;
  video.src = URL.createObjectURL(file);
  void start(() => video.play(), () => 'Видеог нээж чадсангүй. Browser энэ файлын кодекийг тоглуулж чадахгүй байна: H.264 MP4 эсвэл WebM файл сонгоно уу.');
});
// While drawing the shelf the button reads «Дуусгах»: it closes the outline, or cancels with fewer than 3 corners.
shelfBtn.addEventListener('click', () => {
  if (drawer.getMode() !== 'shelf') setDrawing('shelf');
  else if (!drawer.finish()) setDrawing(null);
});
bagBtn.addEventListener('click', () => setDrawing(drawer.getMode() === 'bag' ? null : 'bag'));
clearBtn.addEventListener('click', () => setZones({ shelf: null, bag: null }));
recordBtn.addEventListener('click', () => void toggleRecording().catch(() => showError('Бичлэгийг хадгалж чадсангүй. Дахин оролдоно уу.')));
markBtn.addEventListener('click', () => addLog(log, `Тэмдэг #${recorder.addMark(performance.now())}`, false, null));
window.addEventListener('beforeunload', (e) => {
  if (recorder.isRecording()) e.preventDefault(); // warn before losing an unsaved recording
});
