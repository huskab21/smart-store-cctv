// Event clips in the page: grabs small JPEG frames (video + overlay), and shows each suspicious moment as a
// looping clip in the event log. A click opens it large, where it can be saved as a video file.
// Frames stay in this page's memory only; nothing is uploaded.
import { createClipBuffer, eventPosition, FRAME_EVERY_MS } from './event-clips.js';

/** @typedef {import('./event-clips.js').Clip<Blob>} BlobClip */

const CLIP_WIDTH = 480;
const JPEG_QUALITY = 0.7;
const LOOP_PAUSE_MS = 700; // hold the last frame before the clip starts over
const VIDEO_TYPES = ['video/webm;codecs=vp9', 'video/webm', 'video/mp4'];
export const LOG_REMOVED = 'log-removed'; // fired on a log item before ui.js drops it

/** @param {number} ms */
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * Loops a clip in an <img>, moving the progress dot. @param {HTMLImageElement} img @param {HTMLElement} pos
 * @param {BlobClip} clip @param {string[]} urls @returns {() => void} stop
 */
function play(img, pos, clip, urls) {
  let i = 0;
  /** @type {ReturnType<typeof setTimeout> | undefined} */
  let timer;
  const first = clip.frames[0]?.t ?? 0;
  const span = Math.max(1, (clip.frames[clip.frames.length - 1]?.t ?? 0) - first);
  const step = () => {
    img.src = urls[i];
    pos.style.width = `${(100 * ((clip.frames[i]?.t ?? first) - first)) / span}%`;
    const next = i + 1 < urls.length ? i + 1 : 0;
    const wait = next === 0 ? LOOP_PAUSE_MS : clip.frames[next].t - clip.frames[i].t;
    i = next;
    timer = setTimeout(step, Math.max(16, wait));
  };
  step();
  return () => clearTimeout(timer);
}

/** Progress bar with the event marker. @param {BlobClip | null} clip */
function progressBar(clip) {
  const bar = document.createElement('span');
  bar.className = 'clip__bar';
  const pos = document.createElement('span');
  pos.className = 'clip__pos';
  const mark = document.createElement('span');
  mark.className = 'clip__mark';
  bar.append(pos, mark);
  const setClip = (/** @type {BlobClip} */ c) => (mark.style.left = `${100 * eventPosition(c)}%`);
  if (clip) setClip(clip);
  return { bar, pos, setClip };
}

/** Encodes the frames to a video file at their real timing. @param {BlobClip} clip @returns {Promise<Blob | null>} */
async function toVideo(clip) {
  const mimeType = VIDEO_TYPES.find((t) => typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(t));
  if (!mimeType || clip.frames.length === 0) return null;
  const bitmaps = await Promise.all(clip.frames.map((f) => createImageBitmap(f.frame)));
  const out = document.createElement('canvas');
  out.width = bitmaps[0].width;
  out.height = bitmaps[0].height;
  const octx = out.getContext('2d');
  if (!octx || typeof out.captureStream !== 'function') return null;
  octx.drawImage(bitmaps[0], 0, 0);
  const media = new MediaRecorder(out.captureStream(), { mimeType });
  /** @type {Blob[]} */
  const chunks = [];
  media.ondataavailable = (e) => e.data.size > 0 && chunks.push(e.data);
  const stopped = new Promise((resolve) => (media.onstop = resolve));
  media.start();
  for (let i = 0; i < bitmaps.length; i++) {
    octx.drawImage(bitmaps[i], 0, 0);
    await sleep(i + 1 < bitmaps.length ? clip.frames[i + 1].t - clip.frames[i].t : FRAME_EVERY_MS);
  }
  media.stop();
  await stopped;
  bitmaps.forEach((b) => b.close());
  return new Blob(chunks, { type: media.mimeType });
}

/** @param {Date} d */
function stamp(d) {
  const p = (/** @type {number} */ n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`;
}

/** @type {{open: (clip: BlobClip, title: string, when: Date) => void} | null} */
let viewer = null;

/** One shared dialog that plays a clip large. Owns its own object URLs while open. */
function getViewer() {
  if (viewer) return viewer;
  const dialog = document.createElement('dialog');
  dialog.className = 'clip-dialog';
  const title = document.createElement('p');
  title.className = 'clip-dialog__title';
  const frame = document.createElement('div');
  frame.className = 'clip clip--large';
  const img = document.createElement('img');
  img.alt = 'Сэжигтэй мөчийн бичлэг';
  const { bar, pos, setClip } = progressBar(null);
  frame.append(img, bar);
  const actions = document.createElement('div');
  actions.className = 'clip-dialog__actions';
  const save = document.createElement('button');
  save.type = 'button';
  save.textContent = 'Видео татах';
  const close = document.createElement('button');
  close.type = 'button';
  close.textContent = 'Хаах';
  actions.append(save, close);
  dialog.append(title, frame, actions);
  document.body.append(dialog);

  /** @type {string[]} */
  let urls = [];
  let stop = () => {};
  /** @type {{clip: BlobClip, when: Date} | null} */
  let current = null;

  close.addEventListener('click', () => dialog.close());
  dialog.addEventListener('click', (e) => e.target === dialog && dialog.close()); // click on the backdrop
  dialog.addEventListener('close', () => {
    stop();
    urls.forEach((u) => URL.revokeObjectURL(u));
    urls = [];
    current = null;
  });
  save.addEventListener('click', async () => {
    const shown = current;
    if (!shown) return;
    save.disabled = true;
    save.textContent = 'Бэлтгэж байна…';
    try {
      const blob = await toVideo(shown.clip);
      if (!blob) {
        save.textContent = 'Энэ browser видео хийж чадахгүй';
        return;
      }
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = `event-${stamp(shown.when)}.${blob.type.includes('mp4') ? 'mp4' : 'webm'}`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 10_000);
      save.textContent = 'Видео татах';
    } catch {
      save.textContent = 'Видео хийж чадсангүй';
    } finally {
      save.disabled = false;
    }
  });

  viewer = {
    open(clip, text, when) {
      if (dialog.open) dialog.close();
      current = { clip, when };
      title.textContent = `${when.toLocaleTimeString('mn-MN', { hour12: false })} · ${text}`;
      urls = clip.frames.map((f) => URL.createObjectURL(f.frame));
      setClip(clip);
      save.textContent = 'Видео татах';
      stop = play(img, pos, clip, urls);
      dialog.showModal();
    },
  };
  return viewer;
}

/** Plays thumbnails only while they are on screen. */
const visibility = typeof IntersectionObserver === 'undefined'
  ? null
  : new IntersectionObserver((entries) => {
    for (const e of entries) e.target.dispatchEvent(new CustomEvent('clip-visible', { detail: e.isIntersecting }));
  });

/**
 * Log thumbnail: the snapshot until the after-part is recorded, then the looping clip.
 * @param {string | null} poster @param {string} text @returns {{el: HTMLButtonElement, setClip: (clip: BlobClip) => void}}
 */
function createClipThumb(poster, text) {
  const when = new Date();
  const el = document.createElement('button');
  el.type = 'button';
  el.className = 'clip is-pending';
  el.title = 'Бичлэг бэлтгэж байна…';
  const img = document.createElement('img');
  img.alt = 'Сэжигтэй мөчийн бичлэг';
  if (poster) img.src = poster;
  const { bar, pos, setClip: setBar } = progressBar(null);
  const badge = document.createElement('span');
  badge.className = 'clip__badge';
  badge.textContent = '● REC';
  el.append(img, bar, badge);

  /** @type {string[]} */
  let urls = [];
  /** @type {BlobClip | null} */
  let clip = null;
  let stop = () => {};
  let isVisible = true;

  const startPlaying = () => {
    stop();
    stop = clip && isVisible ? play(img, pos, clip, urls) : () => {};
  };
  el.addEventListener('clip-visible', (e) => {
    isVisible = /** @type {CustomEvent<boolean>} */ (e).detail;
    startPlaying();
  });
  el.addEventListener('click', () => clip && getViewer().open(clip, text, when));
  el.addEventListener(LOG_REMOVED, () => {
    stop();
    visibility?.unobserve(el);
    urls.forEach((u) => URL.revokeObjectURL(u));
    urls = [];
    clip = null;
  });
  visibility?.observe(el);

  return {
    el,
    setClip(next) {
      if (next.frames.length === 0) {
        el.classList.remove('is-pending');
        el.title = '';
        return; // no frames (paused video): keep the snapshot
      }
      clip = next;
      urls = next.frames.map((f) => URL.createObjectURL(f.frame));
      setBar(next);
      el.classList.remove('is-pending');
      el.title = 'Томоор харах';
      startPlaying();
    },
  };
}

/** @param {HTMLVideoElement} video @param {HTMLCanvasElement} overlay */
export function createEventClips(video, overlay) {
  /** @type {ReturnType<typeof createClipBuffer<Blob>>} */
  const buffer = createClipBuffer();
  const shot = document.createElement('canvas');
  const sctx = shot.getContext('2d');
  let lastShot = -Infinity;
  let isEncoding = false;
  video.addEventListener('ended', () => buffer.flush());

  return {
    /** Call once per frame after the overlay is drawn. @param {number} now */
    capture(now) {
      if (!sctx || isEncoding || video.paused || overlay.width === 0 || now - lastShot < FRAME_EVERY_MS) return;
      lastShot = now;
      const height = Math.round((CLIP_WIDTH * overlay.height) / overlay.width);
      if (shot.width !== CLIP_WIDTH || shot.height !== height) {
        shot.width = CLIP_WIDTH;
        shot.height = height;
      }
      sctx.drawImage(video, 0, 0, shot.width, shot.height);
      sctx.drawImage(overlay, 0, 0, shot.width, shot.height);
      isEncoding = true; // a slow encoder skips frames instead of piling them up
      shot.toBlob((blob) => {
        isEncoding = false;
        if (blob) buffer.push(now, blob);
      }, 'image/jpeg', JPEG_QUALITY);
    },

    /** Log media for a suspicious moment at `now`. @param {number} now @param {string} text @param {string | null} poster */
    evidence(now, text, poster) {
      const thumb = createClipThumb(poster, text);
      buffer.start(now, thumb.setClip);
      return thumb.el;
    },
  };
}
