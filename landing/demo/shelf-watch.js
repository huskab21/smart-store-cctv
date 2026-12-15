// Live shelf check for the demo: grabs small grayscale frames from the video and runs
// shelf-confirm.js. The whole frame is scaled (no crop), so normalised zones line up with the overlay.
import { toGray } from '../shelf/shelf-diff.js';
import { confirmText } from './messages.js';
import { createConfirm, stepConfirm } from './shelf-confirm.js';

/**
 * @typedef {import('./shelf-confirm.js').ConfirmInput} ConfirmInput
 * @typedef {import('./pipeline.js').SideEvent} SideEvent
 */

const GRAB_WIDTH = 320;
const GRAB_HEIGHT = 240;

/** @param {HTMLVideoElement} video @returns {() => import('../shelf/shelf-diff.js').Gray | null} */
function createFrameGrab(video) {
  const canvas = document.createElement('canvas');
  canvas.width = GRAB_WIDTH;
  canvas.height = GRAB_HEIGHT;
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  return () => {
    if (!ctx || video.readyState < 2) return null;
    ctx.drawImage(video, 0, 0, GRAB_WIDTH, GRAB_HEIGHT);
    return toGray(ctx.getImageData(0, 0, GRAB_WIDTH, GRAB_HEIGHT).data, GRAB_WIDTH, GRAB_HEIGHT);
  };
}

/**
 * @param {HTMLVideoElement} video
 * @returns {(input: Omit<ConfirmInput, 'suspect'>, events: SideEvent[], modelAlert?: import('./action-watch.js').ActionHit | null) =>
 *   {text: string, isSuspicious: boolean} | null} modelAlert: an alert the action model set off is checked against the shelf too
 */
export function createShelfWatch(video) {
  const grab = createFrameGrab(video);
  let state = createConfirm();
  return (input, events, modelAlert = null) => {
    /** @type {import('./shelf-confirm.js').Suspect | null} */
    let suspect = modelAlert ? { side: 'right', place: modelAlert.place ?? 'pocket' } : null; // the model names no hand; the check needs none
    for (const { side, event } of events) if (event.type === 'suspicious') suspect = { side, place: event.place };
    const out = stepConfirm(state, { ...input, suspect }, grab);
    state = out.state;
    return out.result ? confirmText(out.result.verdict) : null;
  };
}
