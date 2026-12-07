// Continuous recorder: every frame's pose + zones + events (JSON), plus the camera video.
// The JSON is replayed by tools/replay.mjs; the video is for labelling.
import { NOSE } from './head-turn.js';
import { packLandmarks } from './pipeline.js';

/**
 * @typedef {import('./rules.js').Landmark} Landmark
 * @typedef {import('./rules.js').Rect} Rect
 * @typedef {import('./rules.js').Polygon} Polygon
 * @typedef {import('./rules.js').RuleEvent} RuleEvent
 * @typedef {{shelf: Polygon | null, bag: Rect | null}} Zones
 * @typedef {{p: number[], n?: number[]}} PoseRow
 * @typedef {{t: number, p: number[] | null, n?: number[], b?: Rect[], ps?: PoseRow[]}} FrameRow p/n: first person, ps: the others
 * @typedef {{t: number, side: string, type: string, place?: string, who?: number}} EventRow
 * @typedef {{t: number, shelf: Polygon | null, bag: Rect | null}} ZoneRow
 * @typedef {{t: number}} MarkRow
 */

const VIDEO_TYPES = ['video/webm;codecs=vp9', 'video/webm', 'video/mp4'];
const VIDEO_BITS = 600_000; // ~270 MB per hour: record in 15–20 minute parts on a phone

/** @param {Blob} blob @param {string} name */
function download(blob, name) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/** @param {Date} d */
function stamp(d) {
  const p = (/** @type {number} */ n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`;
}

/** @param {number} n */
const ms = (n) => Math.round(n);

/** @param {number} v */
const r3 = (v) => Math.round(v * 1000) / 1000;

/** One pose for the JSON; the nose is kept for head_turn. @param {Landmark[]} lms @returns {PoseRow} */
function poseRow(lms) {
  const nose = lms[NOSE];
  return nose ? { p: packLandmarks(lms), n: [nose.x, nose.y, nose.visibility ?? 0].map(r3) } : { p: packLandmarks(lms) };
}

export function createRecorder() {
  /** @type {{t0: number, started: Date, frames: FrameRow[], events: EventRow[], zones: ZoneRow[], marks: MarkRow[], cfg: object,
   *          media: MediaRecorder | null, chunks: Blob[]} | null} */
  let rec = null;

  return {
    isRecording: () => rec !== null,

    /** @param {MediaStream} stream @param {Zones} zones @param {object} cfg @param {number} now */
    start(stream, zones, cfg, now) {
      /** @type {MediaRecorder | null} */
      let media = null;
      /** @type {Blob[]} */
      const chunks = [];
      const mimeType = VIDEO_TYPES.find((t) => typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(t));
      if (mimeType) {
        try {
          media = new MediaRecorder(stream, { mimeType, videoBitsPerSecond: VIDEO_BITS });
          media.ondataavailable = (e) => e.data.size > 0 && chunks.push(e.data);
          media.start(10_000);
        } catch {
          media = null; // pose JSON still records without video
        }
      }
      rec = { t0: now, started: new Date(), frames: [], events: [], zones: [{ t: 0, ...zones }], marks: [], cfg, media, chunks };
    },

    /** @param {number} now @param {Landmark[][]} poses @param {Rect[]} autoBags */
    addFrame(now, poses, autoBags) {
      if (!rec) return;
      const [first, ...others] = poses.map(poseRow);
      /** @type {FrameRow} */
      const row = { t: ms(now - rec.t0), ...(first ?? { p: null }) };
      if (others.length > 0) row.ps = others;
      if (autoBags.length > 0) row.b = autoBags;
      rec.frames.push(row);
    },

    /** @param {number} now @param {Zones} zones */
    addZones(now, zones) {
      if (rec) rec.zones.push({ t: ms(now - rec.t0), ...zones });
    },

    /** @param {number} now @param {string} side @param {RuleEvent} event @param {number} who person id */
    addEvent(now, side, event, who) {
      if (!rec) return;
      rec.events.push({ t: ms(now - rec.t0), side, type: event.type, ...(event.type === 'suspicious' ? { place: event.place } : {}), who });
    },

    /** A person marks the moment a staged (real) concealment happens. @param {number} now @returns {number} marks so far */
    addMark(now) {
      if (!rec) return 0;
      rec.marks.push({ t: ms(now - rec.t0) });
      return rec.marks.length;
    },

    /** Stops and downloads recording-<time>.json and, if the browser supports it, the video. @returns {Promise<{frames: number, hasVideo: boolean}>} */
    async stop() {
      const r = rec;
      rec = null;
      if (!r) return { frames: 0, hasVideo: false };
      const name = `recording-${stamp(r.started)}`;
      const body = { version: 1, startedAt: r.started.toISOString(), cfg: r.cfg, zones: r.zones, marks: r.marks, events: r.events, frames: r.frames };
      download(new Blob([JSON.stringify(body)], { type: 'application/json' }), `${name}.json`);
      const media = r.media;
      if (!media || media.state === 'inactive') return { frames: r.frames.length, hasVideo: false };
      await new Promise((resolve) => {
        media.onstop = resolve;
        media.stop();
      });
      const ext = media.mimeType.includes('mp4') ? 'mp4' : 'webm';
      download(new Blob(r.chunks, { type: media.mimeType }), `${name}.${ext}`);
      return { frames: r.frames.length, hasVideo: true };
    },
  };
}
