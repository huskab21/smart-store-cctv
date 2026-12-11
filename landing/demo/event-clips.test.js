// Run: node --test landing/demo/*.test.js
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createClipBuffer, eventPosition } from './event-clips.js';

/** @param {ReturnType<typeof createClipBuffer<number>>} buf @param {number} from @param {number} to */
function feed(buf, from, to) {
  for (let t = from; t <= to; t += 100) buf.push(t, t);
}

test('a clip holds frames from before and after the event', () => {
  const buf = createClipBuffer({ preMs: 1000, postMs: 500 });
  feed(buf, 0, 3000);
  /** @type {import('./event-clips.js').Clip<number>[]} */
  const clips = [];
  buf.start(3000, (c) => clips.push(c));
  feed(buf, 3100, 3400);
  assert.equal(clips.length, 0, 'still waiting for the after-part');
  feed(buf, 3500, 4000);
  assert.equal(clips.length, 1);
  const times = clips[0].frames.map((f) => f.t);
  assert.equal(times[0], 2000);
  assert.equal(times[times.length - 1], 3500);
  assert.equal(buf.pendingCount(), 0);
});

test('an event at the very start has no before-part but still finishes', () => {
  const buf = createClipBuffer({ preMs: 1000, postMs: 300 });
  /** @type {number[][]} */
  const got = [];
  buf.start(0, (c) => got.push(c.frames.map((f) => f.t)));
  feed(buf, 0, 500);
  assert.deepEqual(got, [[0, 100, 200, 300]]);
});

test('two events close together get their own clips sharing frames', () => {
  const buf = createClipBuffer({ preMs: 300, postMs: 300 });
  feed(buf, 0, 1000);
  /** @type {number[]} */
  const ats = [];
  buf.start(1000, (c) => ats.push(c.at));
  buf.start(1000, (c) => ats.push(c.at));
  feed(buf, 1100, 1300);
  assert.deepEqual(ats, [1000, 1000]);
});

test('flush finishes waiting clips when the video ends', () => {
  const buf = createClipBuffer({ preMs: 300, postMs: 2000 });
  feed(buf, 0, 500);
  /** @type {number[][]} */
  const got = [];
  buf.start(500, (c) => got.push(c.frames.map((f) => f.t)));
  feed(buf, 600, 700);
  buf.flush();
  assert.deepEqual(got, [[200, 300, 400, 500, 600, 700]]);
  assert.equal(buf.pendingCount(), 0);
});

test('the event marker sits where the event happened', () => {
  const frames = [0, 100, 200, 300, 400].map((t) => ({ t, frame: t }));
  assert.equal(eventPosition({ at: 100, frames }), 0.25);
  assert.equal(eventPosition({ at: 0, frames: [] }), 0);
});
