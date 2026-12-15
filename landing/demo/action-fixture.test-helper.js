// Shared by the action-*.test.js files: reads action-fixture.json (made by services/vision/make_fixture.py),
// the made-up poses with the numbers the Python code gives for them.
import { readFileSync } from 'node:fs';

/**
 * @typedef {import('./rules.js').Landmark} Landmark
 * @typedef {number[][] | null} Packed [x, y, visibility] for each fixture joint, or null for "no person"
 * @typedef {{name: string, aspect: number, poses: Packed[], features: number[] | null, probs?: number[]}} WindowCase
 * @typedef {{prob: number | null, fired: {place: string | null, prob: number} | null}} WatchStep
 * @typedef {{joints: number[], windows: WindowCase[], model: unknown,
 *            stream: {frames: {t: number, pose: Packed}[], ticks: (number[][] | null)[][], restarts: number[]},
 *            watch: {aspect: number, frames: {t: number, pose: Packed, zones: import('./rules.js').Zone[]}[], steps: WatchStep[]}}} Fixture
 */

/** @type {Fixture} */
export const FIXTURE = JSON.parse(readFileSync(new URL('./action-fixture.json', import.meta.url), 'utf8'));

/** The fixture's packed pose -> MediaPipe's 33 landmarks (the others unseen). @param {Packed} packed @returns {Landmark[] | null} */
export function landmarks(packed) {
  if (!packed) return null;
  const lms = Array.from({ length: 33 }, () => ({ x: 0, y: 0, visibility: 0 }));
  FIXTURE.joints.forEach((joint, slot) => {
    const [x, y, visibility] = packed[slot];
    lms[joint] = { x, y, visibility };
  });
  return lms;
}

/** @param {ArrayLike<number>} got @param {number[]} want @param {number} tolerance @param {string} [what] */
export function assertClose(got, want, tolerance, what = '') {
  if (got.length !== want.length) throw new Error(`${what}: ${got.length} numbers, expected ${want.length}`);
  for (let i = 0; i < want.length; i += 1) {
    if (!(Math.abs(got[i] - want[i]) <= tolerance)) throw new Error(`${what}: number ${i} is ${got[i]}, expected ${want[i]}`);
  }
}
