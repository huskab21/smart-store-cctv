// Run: node --test landing/demo/*.test.js
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createAction, loadModel, stepAction } from './action-watch.js';
import { FIXTURE, landmarks } from './action-fixture.test-helper.js';

const MODEL = loadModel(FIXTURE.model);
const { aspect, frames, steps } = FIXTURE.watch;

test('fixture frames give the same chances and alerts as the Python watcher', () => {
  let state = createAction();
  let fired = 0;
  frames.forEach((frame, i) => {
    const out = stepAction(state, landmarks(frame.pose), frame.zones, frame.t, aspect, MODEL);
    state = out.state;
    const want = steps[i];
    if (want.prob === null) assert.equal(out.prob, null, `frame ${i}`);
    else assert.ok(out.prob !== null && Math.abs(out.prob - want.prob) < 1e-6, `frame ${i}: ${out.prob} vs ${want.prob}`);
    if (want.fired === null) assert.equal(out.fired, null, `frame ${i}`);
    else {
      assert.ok(out.fired, `frame ${i}`);
      assert.equal(out.fired.place, want.fired.place);
      assert.ok(Math.abs(out.fired.prob - want.fired.prob) < 1e-6);
      fired += 1;
    }
  });
  assert.ok(fired >= 2);
});

test('the place of an alert is the zone a hand was in shortly before', () => {
  /** @param {(i: number) => import('./rules.js').Zone[]} zonesAt */
  const firstPlace = (zonesAt) => {
    let state = createAction();
    for (let i = 0; i < frames.length; i += 1) {
      const out = stepAction(state, landmarks(frames[i].pose), zonesAt(i), frames[i].t, aspect, MODEL);
      state = out.state;
      if (out.fired) return out.fired.place;
    }
    return 'no alert';
  };
  assert.equal(firstPlace(() => ['none', 'none']), null);
  assert.equal(firstPlace(() => ['chest', 'none']), 'chest');
  assert.equal(firstPlace(() => ['chest', 'bag']), 'bag'); // same order as classifyZone
  assert.equal(firstPlace((i) => (i < 5 ? ['pocket', 'none'] : ['none', 'none'])), null); // too long ago
});

test('a pause in the video starts the window over', () => {
  let state = createAction();
  let at = 0;
  for (const frame of frames.slice(0, 60)) {
    at = frame.t;
    state = stepAction(state, landmarks(frame.pose), frame.zones, at, aspect, MODEL).state;
  }
  assert.notEqual(state.prob, null);
  const after = stepAction(state, landmarks(frames[60].pose), frames[60].zones, at + 2000, aspect, MODEL);
  assert.equal(after.prob, null);
  assert.equal(after.state.poses.length, 1);
});

test('no person gives no verdict', () => {
  let state = createAction();
  let prob = /** @type {number | null} */ (0);
  for (let t = 0; t < 3000; t += 66) ({ state, prob } = stepAction(state, null, [], t, aspect, MODEL));
  assert.equal(prob, null);
});
