// Short clips around suspicious moments: a rolling buffer of recent frames, and for each event the frames
// from PRE_MS before it to POST_MS after it. Frames are opaque (JPEG blobs in the page), so this stays testable.

/**
 * @template F
 * @typedef {{t: number, frame: F}} TimedFrame
 */
/**
 * @template F
 * @typedef {{at: number, frames: TimedFrame<F>[]}} Clip `at`: the event time, inside frames[0].t..frames[last].t
 */

export const PRE_MS = 2500;
export const POST_MS = 2500;
export const FRAME_EVERY_MS = 100; // 10 frames/s is smooth enough for a 5 s clip and keeps memory small

/**
 * @template F
 * @param {{preMs?: number, postMs?: number}} [opts]
 */
export function createClipBuffer({ preMs = PRE_MS, postMs = POST_MS } = {}) {
  /** @type {TimedFrame<F>[]} */
  let recent = [];
  /** @type {{at: number, frames: TimedFrame<F>[], onDone: (clip: Clip<F>) => void}[]} */
  let pending = [];

  return {
    /** Adds a frame; clips whose after-part is complete are handed to their callbacks. @param {number} t @param {F} frame */
    push(t, frame) {
      const item = { t, frame };
      recent.push(item);
      recent = recent.filter((f) => f.t >= t - preMs);
      /** @type {typeof pending} */
      const done = [];
      pending = pending.filter((c) => {
        c.frames.push(item);
        if (t - c.at < postMs) return true;
        done.push(c);
        return false;
      });
      for (const c of done) c.onDone({ at: c.at, frames: c.frames });
    },

    /** Starts a clip around an event at time `at`. @param {number} at @param {(clip: Clip<F>) => void} onDone */
    start(at, onDone) {
      pending.push({ at, frames: recent.filter((f) => f.t >= at - preMs), onDone });
    },

    /** The video ended or stopped: finish waiting clips with the frames they have. */
    flush() {
      const done = pending;
      pending = [];
      for (const c of done) c.onDone({ at: c.at, frames: c.frames });
    },

    /** Clips still waiting for frames after their event. */
    pendingCount: () => pending.length,
  };
}

/** Where the event sits in the clip, 0..1, for the marker on the progress bar. @template F @param {Clip<F>} clip */
export function eventPosition(clip) {
  const first = clip.frames[0];
  const last = clip.frames[clip.frames.length - 1];
  if (!first || !last || last.t <= first.t) return 0;
  return Math.min(1, Math.max(0, (clip.at - first.t) / (last.t - first.t)));
}
