// Several people in one frame: each detected pose is matched to a track by its body centre, and
// every track keeps its own hand tracker, suspicion score and action-model window. Shared by main.js and tools/replay.mjs.
// Pure: no DOM, no MediaPipe.
import { DEFAULTS, LM } from './rules.js';
import { SIDES, createTracker, stepFrame } from './pipeline.js';
import { createSuspicion, stepSuspicion } from './suspicion.js';
import { createAction, stepAction } from './action-watch.js';

/**
 * @typedef {import('./rules.js').Landmark} Landmark
 * @typedef {import('./rules.js').Rect} Rect
 * @typedef {import('./rules.js').Polygon} Polygon
 * @typedef {import('./rules.js').Point} Point
 * @typedef {import('./rules.js').BodyZones} BodyZones
 * @typedef {import('./pipeline.js').Tracker} Tracker
 * @typedef {import('./pipeline.js').HandView} HandView
 * @typedef {import('./pipeline.js').SideEvent} SideEvent
 * @typedef {import('./suspicion.js').SuspicionState} SuspicionState
 * @typedef {import('./score.js').ScoreAlert} ScoreAlert
 * @typedef {import('./action-watch.js').ActionState} ActionState
 * @typedef {import('./action-watch.js').ActionHit} ActionHit
 * @typedef {import('./action-model.js').ActionModel} ActionModel
 * @typedef {{id: number, tracker: Tracker, suspicion: SuspicionState, action: ActionState, centre: Point, lastSeen: number}} Track
 * @typedef {{prob: number | null, hit: ActionHit | null}} AiStep the action model's view: chance of "not normal", and a hit when it fires
 * @typedef {{id: number, lms: Landmark[] | null, body: BodyZones | null, views: HandView[], events: SideEvent[],
 *            score: number, alert: ScoreAlert | null, ai: AiStep | null}} PersonStep ai is null when no model is loaded
 */

export const TRACK_DEFAULTS = Object.freeze({
  maxPeople: 3, // MediaPipe numPoses; more people make phones slow
  maxMove: 0.25, // body centre move per frame (image share) still counted as the same person
  dropMs: 1500, // forget a person not seen this long
});
const TORSO = [LM.L_SHOULDER, LM.R_SHOULDER, LM.L_HIP, LM.R_HIP];

/** @returns {Track[]} */
export function createTracks() {
  return [];
}

/** Mean of the visible shoulders and hips, or null. @param {Landmark[]} lms @returns {Point | null} */
export function bodyCentre(lms) {
  const pts = TORSO.map((i) => lms[i]).filter((p) => p && (p.visibility ?? 1) >= 0.5);
  if (pts.length < 2) return null;
  return { x: pts.reduce((s, p) => s + p.x, 0) / pts.length, y: pts.reduce((s, p) => s + p.y, 0) / pts.length };
}

/** True when any hand of any tracked person holds an item. @param {Track[]} tracks */
export function isAnyHolding(tracks) {
  return tracks.some((t) => SIDES.some((s) => t.tracker.hands[s].phase === 'holding'));
}

/**
 * Greedy nearest match: closest (pose, track) pairs first. @param {Track[]} tracks
 * @param {(Point | null)[]} centres @param {number} maxMove @returns {Map<number, number>} pose index -> track index
 */
function match(tracks, centres, maxMove) {
  /** @type {{pi: number, ti: number, d: number}[]} */
  const pairs = [];
  centres.forEach((c, pi) => {
    if (!c) return;
    tracks.forEach((t, ti) => {
      const d = Math.hypot(c.x - t.centre.x, c.y - t.centre.y);
      if (d <= maxMove) pairs.push({ pi, ti, d });
    });
  });
  pairs.sort((a, b) => a.d - b.d);
  /** @type {Map<number, number>} */
  const byPose = new Map();
  const usedTracks = new Set();
  for (const { pi, ti } of pairs) {
    if (byPose.has(pi) || usedTracks.has(ti)) continue;
    byPose.set(pi, ti);
    usedTracks.add(ti);
  }
  return byPose;
}

/** Smallest id 1, 2, 3… not used yet, so the log says «Хүн 1/2/3». @param {number[]} used */
function freeId(used) {
  let id = 1;
  while (used.includes(id)) id += 1;
  return id;
}

/**
 * @param {Track} t @param {Landmark[] | null} lms @param {Point | null} centre @param {Polygon | null} shelf
 * @param {Rect[]} bags @param {number} now @param {typeof DEFAULTS} cfg @param {ActionModel | null} model
 * @returns {{track: Track, person: PersonStep}}
 */
function stepTrack(t, lms, centre, shelf, bags, now, cfg, model) {
  const frame = stepFrame(t.tracker, lms, shelf, bags, now, cfg);
  const acted = model ? stepAction(t.action, lms, frame.views.map((v) => v.zone), now, cfg.aspect, model) : null;
  const scored = stepSuspicion(t.suspicion, lms, shelf, frame.events.map((e) => e.event), now, !!acted?.fired);
  return {
    track: { ...t, tracker: frame.tracker, suspicion: scored.state, action: acted?.state ?? t.action, centre: centre ?? t.centre, lastSeen: lms ? now : t.lastSeen },
    person: { id: t.id, lms, body: frame.body, views: frame.views, events: frame.events, score: scored.score, alert: scored.alert,
      ai: acted ? { prob: acted.prob, hit: acted.fired } : null },
  };
}

/**
 * One frame with all detected poses. Unseen people are stepped with no landmarks until dropped,
 * so a short detection miss does not reset their hands.
 * @param {Track[]} prev @param {Landmark[][]} poses @param {Polygon | null} shelf @param {Rect[]} bags @param {number} now
 * @param {typeof DEFAULTS} [cfg] @param {typeof TRACK_DEFAULTS} [tcfg]
 * @param {ActionModel | null} [model] the action model (action-watch.js loadModel); without it only the rules run
 * @returns {{tracks: Track[], people: PersonStep[]}} people sorted by id
 */
export function stepTracks(prev, poses, shelf, bags, now, cfg = DEFAULTS, tcfg = TRACK_DEFAULTS, model = null) {
  const centres = poses.map(bodyCentre);
  const byPose = match(prev, centres, tcfg.maxMove);
  /** @type {Map<number, number>} track index -> pose index */
  const byTrack = new Map([...byPose].map(([pi, ti]) => [ti, pi]));
  const kept = prev.filter((t, ti) => byTrack.has(ti) || now - t.lastSeen <= tcfg.dropMs);

  /** @type {{track: Track, pi: number | null}[]} */
  const todo = prev.flatMap((t, ti) => (kept.includes(t) ? [{ track: t, pi: byTrack.get(ti) ?? null }] : []));
  const ids = kept.map((t) => t.id);
  centres.forEach((c, pi) => {
    if (!c || byPose.has(pi) || todo.length >= tcfg.maxPeople) return;
    const id = freeId(ids);
    ids.push(id);
    todo.push({ track: { id, tracker: createTracker(now), suspicion: createSuspicion(), action: createAction(), centre: c, lastSeen: now }, pi });
  });

  const steps = todo.map(({ track, pi }) =>
    stepTrack(track, pi === null ? null : poses[pi], pi === null ? null : centres[pi], shelf, bags, now, cfg, model),
  );
  steps.sort((a, b) => a.track.id - b.track.id);
  return { tracks: steps.map((s) => s.track), people: steps.map((s) => s.person) };
}
