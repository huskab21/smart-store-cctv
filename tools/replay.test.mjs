// Run: node --test tools/*.test.mjs
// End to end: a demo recording made from the fixture's made-up person goes through tools/replay.mjs with a model.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { packLandmarks } from '../landing/demo/pipeline.js';

const REPLAY = fileURLToPath(new URL('./replay.mjs', import.meta.url));
const fixture = JSON.parse(readFileSync(new URL('../landing/demo/action-fixture.json', import.meta.url), 'utf8'));

/** @param {number[][]} packed [x, y, visibility] per fixture joint -> a recorder.js frame row's p and n */
function row(packed) {
  const lms = Array.from({ length: 33 }, () => ({ x: 0, y: 0, visibility: 0 }));
  fixture.joints.forEach((/** @type {number} */ joint, /** @type {number} */ slot) => {
    const [x, y, visibility] = packed[slot];
    lms[joint] = { x, y, visibility };
  });
  return { p: packLandmarks(lms), n: [lms[0].x, lms[0].y, lms[0].visibility] };
}

/** @param {string[]} args @param {number[]} marks */
function replay(args, marks = []) {
  const dir = mkdtempSync(join(tmpdir(), 'replay-'));
  try {
    const frames = fixture.watch.frames.map((/** @type {{t: number, pose: number[][]}} */ f) => ({ t: f.t, ...row(f.pose) }));
    const recording = { version: 1, cfg: { aspect: fixture.watch.aspect }, zones: [{ t: 0, shelf: null, bag: null }], marks: marks.map((t) => ({ t })), events: [], frames };
    writeFileSync(join(dir, 'recording.json'), JSON.stringify(recording));
    writeFileSync(join(dir, 'model.json'), JSON.stringify(fixture.model));
    return execFileSync(process.execPath, [REPLAY, join(dir, 'recording.json'), ...args.map((a) => (a === 'MODEL' ? join(dir, 'model.json') : a))], { encoding: 'utf8' });
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

test('a recording replayed with a model reports its hits and they raise score alerts', () => {
  const hitAt = fixture.watch.frames[fixture.watch.steps.findIndex((/** @type {{fired: unknown}} */ s) => s.fired)].t;
  const out = replay(['--model', 'MODEL'], [hitAt]);
  const hits = Number(/action model: (\d+) hits/.exec(out)?.[1]);
  assert.ok(hits >= 2, out);
  assert.match(out, /model hide/);
  assert.match(out, /model hits {2}: caught 1, missed 0/);
  assert.ok(Number(/score alerts: (\d+)/.exec(out)?.[1]) >= 1, out); // no shelf drawn: the model alerts on its own
});

test('--no-model replays with the rules alone', () => {
  const out = replay(['--no-model', '--quiet']);
  assert.match(out, /action model: off/);
  assert.match(out, /score alerts: 0/);
});
