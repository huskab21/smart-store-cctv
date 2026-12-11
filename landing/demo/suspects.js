// «Сэжигтэн нэмэх»: save the face and clothes of the person on screen, then flag them when seen again.
// Face: face-api (MIT, tfjs). Clothes: MediaPipe image embedder on the shoulders-to-hips crop.
// Suspects live in memory only: biometric data is never stored or sent anywhere.
import { addLog, snapshot } from './ui.js';
import { bestMatch, forgetGone, headBox, hitText, torsoBox } from './suspect-match.js';

const FACE_API = 'https://cdn.jsdelivr.net/npm/@vladmandic/face-api@1.7.15/dist/face-api.esm.js';
const FACE_MODELS = 'https://cdn.jsdelivr.net/npm/@vladmandic/face-api@1.7.15/model';
const TASKS = 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14';
const CLOTHES_MODEL = 'https://storage.googleapis.com/mediapipe-models/image_embedder/mobilenet_v3_small/float32/1/mobilenet_v3_small.tflite';
const CHECK_EVERY_MS = 1000; // one face + clothes check per person per second keeps the video smooth

/**
 * @typedef {import('./rules.js').Rect} Rect
 * @typedef {import('./rules.js').Landmark} Landmark
 * @typedef {import('./suspect-match.js').Suspect} Suspect
 * @typedef {{id: number, lms: Landmark[] | null}} Person
 * @typedef {{face: (img: HTMLCanvasElement) => Promise<Float32Array | null>, clothes: (img: HTMLCanvasElement) => Float32Array | null}} Models
 * @typedef {{suspicious: (text: string, now: number) => void}} Status
 */

async function loadModels() {
  const faceapi = await import(FACE_API);
  await Promise.all([faceapi.nets.tinyFaceDetector, faceapi.nets.faceLandmark68TinyNet, faceapi.nets.faceRecognitionNet].map((n) => n.loadFromUri(FACE_MODELS)));
  const { FilesetResolver, ImageEmbedder } = await import(`${TASKS}/vision_bundle.mjs`);
  const embedder = await ImageEmbedder.createFromOptions(await FilesetResolver.forVisionTasks(`${TASKS}/wasm`), {
    baseOptions: { modelAssetPath: CLOTHES_MODEL }, runningMode: 'IMAGE', l2Normalize: true,
  });
  const options = new faceapi.TinyFaceDetectorOptions({ inputSize: 224, scoreThreshold: 0.4 });
  /** @type {Models} */
  const models = {
    async face(img) {
      const found = await faceapi.detectSingleFace(img, options).withFaceLandmarks(true).withFaceDescriptor();
      return found ? found.descriptor : null;
    },
    clothes(img) {
      const vec = embedder.embed(img).embeddings[0]?.floatEmbedding;
      return vec ? Float32Array.from(vec) : null;
    },
  };
  return models;
}

/** Crop a normalised box of the video into a canvas, scaled to at least `minSide` px. @param {HTMLVideoElement} video @param {Rect} r */
function crop(video, r, minSide = 224) {
  const sw = (r.x2 - r.x1) * video.videoWidth;
  const sh = (r.y2 - r.y1) * video.videoHeight;
  const scale = Math.max(1, minSide / Math.min(sw, sh));
  const out = document.createElement('canvas');
  out.width = Math.round(sw * scale);
  out.height = Math.round(sh * scale);
  out.getContext('2d')?.drawImage(video, r.x1 * video.videoWidth, r.y1 * video.videoHeight, sw, sh, 0, 0, out.width, out.height);
  return out;
}

/** @param {Models} models @param {HTMLVideoElement} video @param {Landmark[]} lms */
async function describe(models, video, lms) {
  const head = headBox(lms);
  const torso = torsoBox(lms);
  const headImg = head ? crop(video, head) : null;
  return {
    face: headImg ? await models.face(headImg) : null,
    clothes: torso ? models.clothes(crop(video, torso)) : null,
    headImg,
  };
}

/** @param {Person[]} people biggest body first: the one standing closest to the camera */
function closest(people) {
  const size = (/** @type {Person} */ p) => { const b = p.lms && torsoBox(p.lms, 0); return b ? (b.x2 - b.x1) * (b.y2 - b.y1) : 0; };
  return [...people].filter((p) => p.lms).sort((a, b) => size(b) - size(a))[0] ?? null;
}

/**
 * @param {{button: HTMLButtonElement, video: HTMLVideoElement, canvas: HTMLCanvasElement, log: HTMLUListElement, status: Status,
 *          evidence?: (now: number, text: string) => HTMLElement}} ui evidence: clip of the moment, else a snapshot
 */
export function createSuspects({ button, video, canvas, log, status, evidence }) {
  /** @type {Promise<Models> | null} */
  let modelsLoading = null;
  /** @type {Models | null} */
  let models = null;
  /** @type {Suspect[]} */
  const suspects = [];
  /** @type {Person[]} */
  let people = [];
  const triedAt = new Map(); // person id -> last check time
  const reported = new Set(); // "personId:name", so each track alerts once per suspect
  const matched = new Map(); // person id -> suspect name, kept while that track stays on screen
  let isBusy = false;

  const getModels = () => {
    modelsLoading ??= loadModels().then((m) => (models = m));
    return modelsLoading;
  };

  button.addEventListener('click', async () => {
    const person = closest(people);
    if (!person?.lms) return addLog(log, 'Хүн харагдахгүй байна. Сэжигтэн камерт бүтэн харагдах үед дарна уу.', false, null);
    const lms = person.lms;
    const frame = snapshot(video, canvas);
    button.disabled = true;
    const label = button.textContent;
    button.textContent = 'Хадгалж байна…';
    try {
      const { face, clothes, headImg } = await describe(await getModels(), video, lms);
      if (!face && !clothes) {
        addLog(log, 'Царай, хувцас аль аль нь тод харагдсангүй. Дахин оролдоно уу.', false, null);
        return;
      }
      const name = `Сэжигтэн ${suspects.length + 1}`;
      suspects.push({ name, face, clothes });
      reported.add(`${person.id}:${name}`); // don't alert on the person we just saved
      const parts = [face ? 'царай' : null, clothes ? 'хувцас' : null].filter(Boolean).join(', ');
      const missing = (face ? '' : ' (царай харагдсангүй, зөвхөн хувцсаар таньна)') + '. Камераас гараад буцаж ороход танина.';
      addLog(log, `${name} нэмэгдлээ: ${parts}${missing}`, false, headImg && face ? headImg.toDataURL('image/jpeg', 0.8) : frame);
    } catch {
      modelsLoading = null; // let the next click retry the download
      addLog(log, 'Царай таних загвар татаж чадсангүй. Интернэтээ шалгаад дахин дарна уу.', false, null);
    } finally {
      button.disabled = false;
      button.textContent = label;
    }
  });

  return {
    /** Call every frame with the tracked people. @param {Person[]} next @param {number} now */
    update(next, now) {
      people = next;
      forgetGone(reported, next.map((p) => p.id));
      forgetGone(triedAt, next.map((p) => p.id));
      forgetGone(matched, next.map((p) => p.id));
      if (!models || suspects.length === 0 || isBusy) return;
      const person = next.find((p) => p.lms && now - (triedAt.get(p.id) ?? -Infinity) >= CHECK_EVERY_MS);
      if (!person?.lms) return;
      triedAt.set(person.id, now);
      isBusy = true;
      describe(models, video, person.lms)
        .then(({ face, clothes }) => {
          const hit = bestMatch(suspects, face, clothes);
          if (!hit) return;
          matched.set(person.id, hit.name);
          if (reported.has(`${person.id}:${hit.name}`)) return;
          reported.add(`${person.id}:${hit.name}`);
          const tag = next.length > 1 ? `Хүн ${person.id} · ` : '';
          const at = performance.now();
          const text = tag + hitText(hit);
          status.suspicious(text, at);
          addLog(log, text, true, evidence ? evidence(at, text) : snapshot(video, canvas));
        })
        .catch(() => {}) // a failed check is retried on the next second
        .finally(() => (isBusy = false));
    },
    /** Suspect name recognised on this person, or null. @param {number} id */
    nameOf(id) {
      return matched.get(id) ?? null;
    },
  };
}
