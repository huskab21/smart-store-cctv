// Canvas helpers for the shelf check page: draw the camera or photo (cropped to 4:3), grab a small
// grayscale copy for shelf-diff.js, and draw the shelf zones with their last result.
import { toGray } from './shelf-diff.js';

/**
 * @typedef {import('../demo/rules.js').Rect} Rect
 * @typedef {import('./shelf-diff.js').ZoneCheck} ZoneCheck
 * @typedef {import('./shelf-diff.js').ZoneStatus} ZoneStatus
 * @typedef {HTMLVideoElement | HTMLImageElement} Source
 */

export const GRAB_WIDTH = 320;
export const GRAB_HEIGHT = 240;

/** @type {Record<ZoneStatus, {text: string, color: string}>} */
export const STATUS_VIEW = {
  ok: { text: 'хэвийн', color: '#16a34a' },
  changed: { text: 'өөрчлөгдсөн', color: '#b45309' },
  low: { text: 'дуусч байна', color: '#ea580c' },
  maybe_empty: { text: 'хоосон байж магадгүй', color: '#dc2626' },
  unknown: { text: 'шалгах боломжгүй', color: '#9aa0ad' },
};

/** @param {Source} src @returns {{w: number, h: number}} */
function sourceSize(src) {
  return src instanceof HTMLVideoElement
    ? { w: src.videoWidth, h: src.videoHeight }
    : { w: src.naturalWidth, h: src.naturalHeight };
}

/** @param {Source | null} src */
export function isReady(src) {
  if (!src) return false;
  const { w, h } = sourceSize(src);
  return w > 0 && h > 0;
}

/** Draws the centre 4:3 part of the source so photos and camera frames line up with the zones. @param {CanvasRenderingContext2D} ctx @param {Source} src @param {number} width @param {number} height */
export function drawCover(ctx, src, width, height) {
  const { w, h } = sourceSize(src);
  const target = width / height;
  const sw = w / h > target ? h * target : w;
  const sh = w / h > target ? h : w / target;
  ctx.drawImage(src, (w - sw) / 2, (h - sh) / 2, sw, sh, 0, 0, width, height);
}

/** @param {Source} src @returns {import('./shelf-diff.js').Gray | null} */
export function grabGray(src) {
  const shot = document.createElement('canvas');
  shot.width = GRAB_WIDTH;
  shot.height = GRAB_HEIGHT;
  const ctx = shot.getContext('2d', { willReadFrequently: true });
  if (!ctx) return null;
  drawCover(ctx, src, GRAB_WIDTH, GRAB_HEIGHT);
  return toGray(ctx.getImageData(0, 0, GRAB_WIDTH, GRAB_HEIGHT).data, GRAB_WIDTH, GRAB_HEIGHT);
}

/**
 * @param {CanvasRenderingContext2D} ctx @param {Rect[]} zones @param {(ZoneCheck | null)[]} results
 * @param {Rect | null} draft
 */
export function drawZones(ctx, zones, results, draft) {
  const { width, height } = ctx.canvas;
  ctx.lineWidth = 3;
  ctx.font = 'bold 18px system-ui, sans-serif';
  zones.forEach((z, i) => {
    const view = STATUS_VIEW[results[i]?.status ?? 'unknown'];
    const color = results[i] ? view.color : '#3b82f6';
    ctx.strokeStyle = color;
    ctx.strokeRect(z.x1 * width, z.y1 * height, (z.x2 - z.x1) * width, (z.y2 - z.y1) * height);
    const label = results[i] ? zoneText(results[i], i) : `${i + 1}`;
    ctx.fillStyle = 'rgba(0, 0, 0, 0.6)';
    ctx.fillRect(z.x1 * width, z.y1 * height, ctx.measureText(label).width + 12, 26);
    ctx.fillStyle = color;
    ctx.fillText(label, z.x1 * width + 6, z.y1 * height + 19);
  });
  if (draft) {
    ctx.setLineDash([8, 6]);
    ctx.strokeStyle = '#ffffff';
    ctx.strokeRect(draft.x1 * width, draft.y1 * height, (draft.x2 - draft.x1) * width, (draft.y2 - draft.y1) * height);
    ctx.setLineDash([]);
  }
}

/** «2: дуусч байна · ~25%», the share left is shown once the zone could be judged. @param {ZoneCheck} r @param {number} i */
export function zoneText(r, i) {
  const left = r.status === 'unknown' ? '' : ` · ~${Math.round(r.fill * 100)}%`;
  return `${i + 1}: ${STATUS_VIEW[r.status].text}${left}`;
}

/** Small JPEG of what the page shows, for the log. @param {HTMLCanvasElement} canvas */
export function thumbnail(canvas) {
  const shot = document.createElement('canvas');
  shot.width = 320;
  shot.height = Math.round((320 * canvas.height) / canvas.width);
  const ctx = shot.getContext('2d');
  if (!ctx) return null;
  ctx.drawImage(canvas, 0, 0, shot.width, shot.height);
  return shot.toDataURL('image/jpeg', 0.7);
}
