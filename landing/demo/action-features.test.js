// Run: node --test landing/demo/*.test.js
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { FEATURE_COUNT, WINDOW, createResampler, packPose, resample, windowFeatures } from './action-features.js';
import { FIXTURE, assertClose, landmarks } from './action-fixture.test-helper.js';

/** @typedef {import('./rules.js').Landmark} Landmark */

const packed = (/** @type {import('./action-fixture.test-helper.js').WindowCase} */ c) => c.poses.map((p) => packPose(landmarks(p)));
const LEFT_RIGHT = [[11, 12], [13, 14], [15, 16], [23, 24]];

/** The same pose seen in a mirror. @param {Landmark[]} lms @returns {Landmark[]} */
function mirrored(lms) {
  const out = lms.map((p) => ({ ...p, x: 1 - p.x }));
  for (const [l, r] of LEFT_RIGHT) [out[l], out[r]] = [out[r], out[l]];
  return out;
}

test('fixture windows give the same features as the Python code', () => {
  for (const c of FIXTURE.windows) {
    const got = windowFeatures(packed(c), c.aspect);
    if (c.features === null) assert.equal(got, null, c.name);
    else {
      assert.ok(got, c.name);
      assert.equal(got.length, FEATURE_COUNT);
      assertClose(got, c.features, 1e-9, c.name);
    }
  }
});

test('left- and right-handed movements look the same', () => {
  const c = FIXTURE.windows[0];
  const plain = windowFeatures(packed(c), c.aspect);
  const flipped = windowFeatures(c.poses.map((p) => packPose(mirrored(/** @type {Landmark[]} */ (landmarks(p))))), c.aspect);
  assert.ok(plain && flipped);
  assertClose(flipped, plain, 1e-9);
});

test('place and size in the frame do not matter', () => {
  const c = FIXTURE.windows[0];
  const moved = c.poses.map((p) => packPose(/** @type {Landmark[]} */ (landmarks(p)).map((lm) => ({ ...lm, x: (lm.x - 0.5) * 0.5 + 0.3, y: (lm.y - 0.5) * 0.5 + 0.6 }))));
  const [a, b] = [windowFeatures(packed(c), c.aspect), windowFeatures(moved, c.aspect)];
  assert.ok(a && b);
  assertClose(b, a, 1e-6);
});

test('a window with the torso mostly hidden is not read', () => {
  const c = FIXTURE.windows[0];
  const poses = packed(c).map((p, i) => (i < 6 ? null : p)); // 9 of 15 left
  assert.equal(windowFeatures(poses, c.aspect), null);
  assert.equal(windowFeatures(Array.from({ length: WINDOW }, () => null), 1), null);
});

test('fixture stream is resampled like the Python code does', () => {
  let state = createResampler();
  /** @type {number[]} */
  const restarts = [];
  FIXTURE.stream.frames.forEach((frame, i) => {
    const out = resample(state, frame.t, packPose(landmarks(frame.pose)));
    state = out.state;
    if (out.restarted) restarts.push(i);
    const want = FIXTURE.stream.ticks[i];
    assert.equal(out.poses.length, want.length, `frame ${i}`);
    out.poses.forEach((pose, k) => {
      const expected = want[k];
      if (expected === null) assert.equal(pose, null, `frame ${i}`);
      else {
        assert.ok(pose, `frame ${i}`);
        assertClose(pose, expected.flat(), 1e-9, `frame ${i}`);
      }
    });
  });
  assert.deepEqual(restarts, FIXTURE.stream.restarts);
});

test('a slower camera still gives 10 poses per second', () => {
  let state = createResampler();
  let ticks = 0;
  const pose = packPose(landmarks(FIXTURE.windows[2].poses[0]));
  for (let i = 0; i <= 10; i += 1) {
    const out = resample(state, i * 200, pose); // 5 frames per second for 2 s
    state = out.state;
    ticks += out.poses.length;
  }
  assert.equal(ticks, 21); // both ends counted
});
