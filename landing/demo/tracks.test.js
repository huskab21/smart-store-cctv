// Run: node --test landing/demo/*.test.js
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { DEFAULTS, LM, toShelf } from './rules.js';
import { TRACK_DEFAULTS, bodyCentre, createTracks, isAnyHolding, stepTracks } from './tracks.js';
import { loadModel } from './action-watch.js';
import { FIXTURE, landmarks } from './action-fixture.test-helper.js';

/** Standing person, centre x = 0.5 + shiftX, right wrist at (hx, hy). @param {number} hx @param {number} hy @param {number} shiftX */
function person(hx, hy, shiftX = 0) {
  const lms = Array.from({ length: 33 }, () => ({ x: 0, y: 0, visibility: 0 }));
  lms[LM.L_SHOULDER] = { x: 0.6 + shiftX, y: 0.3, visibility: 1 };
  lms[LM.R_SHOULDER] = { x: 0.4 + shiftX, y: 0.3, visibility: 1 };
  lms[LM.L_HIP] = { x: 0.58 + shiftX, y: 0.6, visibility: 1 };
  lms[LM.R_HIP] = { x: 0.42 + shiftX, y: 0.6, visibility: 1 };
  lms[LM.R_WRIST] = { x: hx, y: hy, visibility: 1 };
  return lms;
}

const SHELF = toShelf({ x1: 0.7, y1: 0.2, x2: 0.95, y2: 0.5 });
const LEFT = -0.35; // a second person standing on the left, hands down
const idle = () => person(0.1, 0.9, LEFT);

/**
 * @param {[() => import('./rules.js').Landmark[][], number][]} steps [poses each frame, duration ms] at 50 ms frames
 * @returns {{tracks: import('./tracks.js').Track[], log: string[], now: number}}
 */
function run(steps, start = createTracks(), t0 = 0) {
  let tracks = start;
  let now = t0;
  const log = [];
  for (const [poses, ms] of steps) {
    for (let t = 0; t < ms; t += 50) {
      now += 50;
      const out = stepTracks(tracks, poses(), SHELF, [], now);
      tracks = out.tracks;
      for (const p of out.people) for (const { side, event } of p.events) log.push(`${p.id}:${side}:${event.type}`);
    }
  }
  return { tracks, log, now };
}

test('bodyCentre uses visible shoulders and hips', () => {
  const c = bodyCentre(person(0, 0));
  assert.ok(c && Math.abs(c.x - 0.5) < 1e-9 && Math.abs(c.y - 0.45) < 1e-9);
  const hidden = person(0, 0);
  for (const i of [LM.L_SHOULDER, LM.R_SHOULDER, LM.L_HIP]) hidden[i] = { x: 0, y: 0, visibility: 0 };
  assert.equal(bodyCentre(hidden), null);
});

test('two people keep their own ids and only the one hiding an item is reported', () => {
  const { log, tracks } = run([
    [() => [idle()], 100],
    [() => [person(0.8, 0.3), idle()], 500],
    [() => [idle(), person(0.2, 0.2)], 300], // pose order from the model changes; ids must not
    [() => [person(0.42, 0.63), idle()], 600],
  ]);
  assert.deepEqual(log, ['2:right:picked', '2:right:suspicious']);
  assert.deepEqual(tracks.map((t) => t.id), [1, 2]);
});

test('a short miss keeps the hand state; a long one drops the person', () => {
  const held = run([[() => [person(0.8, 0.3)], 500]]);
  assert.equal(isAnyHolding(held.tracks), true);
  const brief = run([[() => [], 1000]], held.tracks, held.now);
  assert.equal(brief.tracks.length, 1);
  assert.equal(isAnyHolding(brief.tracks), true);
  const long = run([[() => [], 700]], brief.tracks, brief.now);
  assert.equal(long.tracks.length, 0);
});

test('at most 3 people are tracked and a freed id is reused', () => {
  const four = () => [-0.45, -0.15, 0.15, 0.45].map((s) => person(0.1, 0.9, s));
  const { tracks, now } = run([[four, 100]]);
  assert.deepEqual(tracks.map((t) => t.id), [1, 2, 3]);
  // Person 1 leaves for good, a new person comes in where they stood.
  const later = run([[() => four().slice(1, 3), 1600], [() => [person(0.1, 0.9, -0.45), ...four().slice(1, 3)], 100]], tracks, now);
  assert.deepEqual(later.tracks.map((t) => t.id), [1, 2, 3]);
  assert.equal(later.tracks[0].lastSeen, later.now);
});

test('without a model nobody gets an AI verdict', () => {
  const out = stepTracks(createTracks(), [person(0.1, 0.9)], SHELF, [], 50);
  assert.equal(out.people[0].ai, null);
});

/** The fixture's person hiding something twice (action-fixture.json), through the tracks with the fixture's model. */
function runFixture(/** @type {import('./rules.js').Polygon | null} */ shelf) {
  const model = loadModel(FIXTURE.model);
  const cfg = { ...DEFAULTS, aspect: FIXTURE.watch.aspect };
  let tracks = createTracks();
  let hits = 0;
  let alerts = 0;
  let maxScore = 0;
  let sawProb = false;
  for (const frame of FIXTURE.watch.frames) {
    const out = stepTracks(tracks, [/** @type {import('./rules.js').Landmark[]} */ (landmarks(frame.pose))], shelf, [], frame.t, cfg, TRACK_DEFAULTS, model);
    tracks = out.tracks;
    const [p] = out.people;
    if (p.ai?.hit) hits += 1;
    if (p.alert) alerts += 1;
    if (typeof p.ai?.prob === 'number') sawProb = true;
    maxScore = Math.max(maxScore, p.score);
  }
  return { hits, alerts, maxScore, sawProb };
}

test('with no shelf drawn a model hit alerts on its own', () => {
  const out = runFixture(null);
  assert.ok(out.sawProb);
  assert.ok(out.hits >= 2);
  assert.ok(out.alerts >= 1);
});

test('beside a drawn shelf nobody reached, model hits only raise the score to 3', () => {
  const out = runFixture(toShelf({ x1: 0.0, y1: 0.0, x2: 0.08, y2: 0.08 }));
  assert.ok(out.hits >= 2);
  assert.equal(out.alerts, 0);
  assert.equal(out.maxScore, 3);
});
