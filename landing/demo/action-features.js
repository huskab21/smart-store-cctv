// Pose-sequence features, version 2, for the tree model in action-model.json. Pure: no DOM, no MediaPipe.
// One sample is WINDOW poses of one person at FPS poses per second. Everything is measured from the hip
// centre in torso lengths after scaling x by the frame's aspect, so the place in the frame, the distance
// from the camera and the frame's shape do not matter. The busier hand is always described first (the window
// is mirrored when that is the right hand), so left- and right-handed movements look the same.
// Keep in step with services/vision/action_features.py: same joints, same order, same numbers
// (action-fixture.json holds poses with the features both sides must give).

/** @typedef {import('./rules.js').Landmark} Landmark */
/** One pose as [x, y, visibility] for each of JOINTS. @typedef {Float64Array} Pose */
/** @typedef {{start: number, count: number, last: {t: number, pose: Pose | null} | null}} Resampler */
/** @typedef {{values: number[], hipX: number, hipY: number, torso: number}} Frame */

export const FEATURES_VERSION = 2;
export const FPS = 10; // poses per second the model was trained on
export const WINDOW = 15; // poses in one sample: 1.5 s of movement
export const STEP = 2; // poses between two samples
const MIN_SEEN = 0.7; // share of the window's poses that must show the torso
const MIN_VISIBILITY = 0.5; // same bar as rules.js for "this joint is really there"
const MIN_TORSO = 0.02; // torso shorter than this share of the frame height is too small to read
const CLIP = 6; // torso lengths; a collapsed torso must not blow the numbers up
const MAX_GAP_MS = 500; // poses further apart than this are not joined into one movement
const [NEAR_HIP, BY_HIP, NEAR_CHEST] = [0.35, 0.6, 0.45]; // torso lengths: wrist "at the pocket", "by the hip", "at the chest"

// nose, shoulders, elbows, wrists, hips (MediaPipe indices); all are kept in demo recordings.
const JOINTS = [0, 11, 12, 13, 14, 15, 16, 23, 24];
const [L_SHOULDER, R_SHOULDER, L_ELBOW, R_ELBOW, L_WRIST, R_WRIST, L_HIP, R_HIP] = [1, 2, 3, 4, 5, 6, 7, 8]; // slots in JOINTS
const TORSO = [L_SHOULDER, R_SHOULDER, L_HIP, R_HIP];
const SEEN_JOINTS = [L_ELBOW, R_ELBOW, L_WRIST, R_WRIST]; // a hand going into a pocket or under a coat gets hidden
const COORDS = 2 * JOINTS.length; // the first COORDS frame values are joint positions
const SEEN = COORDS; // then how visible the elbows and wrists are
const DERIVED = COORDS + SEEN_JOINTS.length; // then 7 distances and angles
const FRAME_VALUES = DERIVED + 7;
const WRIST_X = [2 * L_WRIST, 2 * R_WRIST];
export const FEATURE_COUNT = 2 * FRAME_VALUES + COORDS + 2 * (FRAME_VALUES - COORDS) + 8 + 2 * 12 + 7;

/** Where each frame value comes from, and its sign, when left and right swap. */
const MIRROR = (() => {
  const from = Array.from({ length: FRAME_VALUES }, (_, i) => i);
  const swap = (/** @type {number} */ a, /** @type {number} */ b) => {
    from[a] = b;
    from[b] = a;
  };
  for (const [left, right] of [[L_SHOULDER, R_SHOULDER], [L_ELBOW, R_ELBOW], [L_WRIST, R_WRIST], [L_HIP, R_HIP]]) {
    swap(2 * left, 2 * right);
    swap(2 * left + 1, 2 * right + 1);
  }
  for (const first of [SEEN, SEEN + 2, DERIVED, DERIVED + 2, DERIVED + 5]) swap(first, first + 1);
  return { from, sign: from.map((_, i) => (i < COORDS && i % 2 === 0 ? -1 : 1)) };
})();

/** @param {Landmark[] | null} lms @returns {Pose | null} */
export function packPose(lms) {
  if (!lms) return null;
  const pose = new Float64Array(JOINTS.length * 3);
  JOINTS.forEach((joint, slot) => {
    const p = lms[joint];
    pose[slot * 3] = p?.x ?? 0;
    pose[slot * 3 + 1] = p?.y ?? 0;
    pose[slot * 3 + 2] = p ? (p.visibility ?? 1) : 0;
  });
  return pose;
}

/** Angle between two vectors as a share of a half turn, 0 when either has no length. */
function angle(/** @type {number} */ ax, /** @type {number} */ ay, /** @type {number} */ bx, /** @type {number} */ by) {
  const size = Math.hypot(ax, ay) * Math.hypot(bx, by);
  if (size < 1e-9) return 0;
  return Math.acos(Math.max(-1, Math.min(1, (ax * bx + ay * by) / size))) / Math.PI;
}

/**
 * One pose -> the per-frame numbers, the hip centre and the torso length; null when the torso is not visible.
 * @param {Pose} pose @param {number} aspect frame width / height @returns {Frame | null}
 */
export function frameValues(pose, aspect) {
  if (TORSO.some((slot) => !(pose[slot * 3 + 2] >= MIN_VISIBILITY))) return null;
  const x = (/** @type {number} */ slot) => pose[slot * 3] * aspect;
  const y = (/** @type {number} */ slot) => pose[slot * 3 + 1];
  const hipX = (x(L_HIP) + x(R_HIP)) / 2;
  const hipY = (y(L_HIP) + y(R_HIP)) / 2;
  const torso = Math.hypot((x(L_SHOULDER) + x(R_SHOULDER)) / 2 - hipX, (y(L_SHOULDER) + y(R_SHOULDER)) / 2 - hipY);
  if (!(torso >= MIN_TORSO)) return null;
  const clip = (/** @type {number} */ v) => Math.max(-CLIP, Math.min(CLIP, v));
  /** @type {number[]} */
  const values = [];
  for (let slot = 0; slot < JOINTS.length; slot += 1) values.push(clip((x(slot) - hipX) / torso), clip((y(slot) - hipY) / torso));
  const rx = (/** @type {number} */ slot) => values[slot * 2];
  const ry = (/** @type {number} */ slot) => values[slot * 2 + 1];
  const chestX = ((rx(L_SHOULDER) + rx(R_SHOULDER)) / 2) * 0.6;
  const chestY = ((ry(L_SHOULDER) + ry(R_SHOULDER)) / 2) * 0.6;
  for (const slot of SEEN_JOINTS) values.push(pose[slot * 3 + 2]);
  values.push(
    Math.hypot(rx(L_WRIST) - rx(L_HIP), ry(L_WRIST) - ry(L_HIP)),
    Math.hypot(rx(R_WRIST) - rx(R_HIP), ry(R_WRIST) - ry(R_HIP)),
    Math.hypot(rx(L_WRIST) - chestX, ry(L_WRIST) - chestY),
    Math.hypot(rx(R_WRIST) - chestX, ry(R_WRIST) - chestY),
    Math.hypot(rx(L_WRIST) - rx(R_WRIST), ry(L_WRIST) - ry(R_WRIST)),
    angle(rx(L_SHOULDER) - rx(L_ELBOW), ry(L_SHOULDER) - ry(L_ELBOW), rx(L_WRIST) - rx(L_ELBOW), ry(L_WRIST) - ry(L_ELBOW)),
    angle(rx(R_SHOULDER) - rx(R_ELBOW), ry(R_SHOULDER) - ry(R_ELBOW), rx(R_WRIST) - rx(R_ELBOW), ry(R_WRIST) - ry(R_ELBOW)),
  );
  return { values, hipX, hipY, torso };
}

/** Summed |step| of both wrists over the window: [left x, left y, right x, right y]. @param {Frame[]} frames */
function wristPaths(frames) {
  const path = [0, 0, 0, 0];
  for (let i = 1; i < frames.length; i += 1) {
    WRIST_X.forEach((at, hand) => {
      path[hand * 2] += Math.abs(frames[i].values[at] - frames[i - 1].values[at]);
      path[hand * 2 + 1] += Math.abs(frames[i].values[at + 1] - frames[i - 1].values[at + 1]);
    });
  }
  return path;
}

/** @param {number[]} list @param {number} from @param {number} to */
const meanOf = (list, from, to) => {
  let sum = 0;
  for (let i = from; i < to; i += 1) sum += list[i];
  return sum / (to - from);
};

/**
 * How one hand moved between shelf and body: where it stayed, and whether hiding came after reaching.
 * @param {Frame[]} frames @param {number} hand 0 = left, 1 = right @returns {number[]}
 */
function handFeatures(frames, hand) {
  const n = frames.length;
  const half = Math.floor(n / 2);
  const toHip = frames.map((f) => f.values[DERIVED + hand]);
  const toChest = frames.map((f) => f.values[DERIVED + 2 + hand]);
  const seen = frames.map((f) => f.values[SEEN + 2 + hand]);
  const share = (/** @type {(f: Frame, i: number) => boolean} */ test) => frames.filter(test).length / n;
  let reachAt = 0;
  let hideAt = 0;
  for (let i = 1; i < n; i += 1) {
    if (toChest[i] > toChest[reachAt]) reachAt = i;
    if (toHip[i] < toHip[hideAt]) hideAt = i;
  }
  return [
    share((_, i) => toHip[i] < NEAR_HIP),
    share((_, i) => toHip[i] < BY_HIP),
    share((_, i) => toChest[i] < NEAR_CHEST),
    share((_, i) => seen[i] < MIN_VISIBILITY),
    share((f) => f.values[WRIST_X[hand] + 1] > 0),
    reachAt / n,
    hideAt / n,
    (hideAt - reachAt) / n,
    toChest[reachAt] - toHip[hideAt],
    meanOf(toHip, half, n) - meanOf(toHip, 0, half),
    meanOf(toChest, half, n) - meanOf(toChest, 0, half),
    meanOf(seen, half, n) - meanOf(seen, 0, half),
  ];
}

/**
 * One window of poses -> FEATURE_COUNT numbers, or null when the torso is hidden in too many of them.
 * @param {(Pose | null)[]} poses @param {number} aspect @returns {number[] | null}
 */
export function windowFeatures(poses, aspect) {
  let frames = poses.flatMap((pose) => {
    const frame = pose ? frameValues(pose, aspect) : null;
    return frame ? [frame] : [];
  });
  const n = frames.length;
  if (poses.length === 0 || n < MIN_SEEN * poses.length || n < 2) return null;
  const busy = wristPaths(frames);
  if (busy[2] + busy[3] > busy[0] + busy[1]) {
    // the right hand is the busier one: describe the mirror image
    frames = frames.map((f) => ({ ...f, values: MIRROR.from.map((from, i) => f.values[from] * MIRROR.sign[i]) }));
  }
  /** @type {number[]} */
  const mean = [];
  /** @type {number[]} */
  const std = [];
  /** @type {number[]} */
  const min = [];
  /** @type {number[]} */
  const max = [];
  for (let k = 0; k < FRAME_VALUES; k += 1) {
    let sum = 0;
    let low = Infinity;
    let high = -Infinity;
    for (const frame of frames) {
      const v = frame.values[k];
      sum += v;
      if (v < low) low = v;
      if (v > high) high = v;
    }
    const m = sum / n;
    let spread = 0;
    for (const frame of frames) spread += (frame.values[k] - m) ** 2;
    mean.push(m);
    std.push(Math.sqrt(spread / n));
    if (k >= COORDS) {
      min.push(low);
      max.push(high);
    }
  }
  const first = frames[0].values;
  const last = frames[n - 1].values;
  const jump = [0, 0];
  let travel = 0;
  let torso = frames[0].torso;
  for (let i = 1; i < n; i += 1) {
    const a = frames[i - 1];
    const b = frames[i];
    WRIST_X.forEach((at, hand) => {
      jump[hand] = Math.max(jump[hand], Math.hypot(b.values[at] - a.values[at], b.values[at + 1] - a.values[at + 1]));
    });
    travel += Math.hypot(b.hipX - a.hipX, b.hipY - a.hipY);
    torso += b.torso;
  }
  return [
    ...mean,
    ...std,
    ...last.slice(0, COORDS).map((v, k) => v - first[k]),
    ...min,
    ...max,
    ...wristPaths(frames),
    ...jump,
    travel / (torso / n),
    n / poses.length,
    ...handFeatures(frames, 0),
    ...handFeatures(frames, 1),
    ...last.slice(DERIVED).map((v, k) => v - first[DERIVED + k]),
  ];
}

/** @returns {Resampler} */
export function createResampler() {
  return { start: 0, count: 0, last: null };
}

/**
 * Poses arriving at any frame rate -> a steady FPS stream, by blending the two poses around each tick.
 * @param {Resampler} state @param {number} t ms @param {Pose | null} pose
 * @returns {{state: Resampler, poses: (Pose | null)[], restarted: boolean}} poses for the ticks reached
 */
export function resample(state, t, pose) {
  const { last } = state;
  if (last && t <= last.t) return { state, poses: [], restarted: false };
  if (!last || t - last.t > MAX_GAP_MS) return { state: { start: t, count: 1, last: { t, pose } }, poses: [pose], restarted: true };
  /** @type {(Pose | null)[]} */
  const poses = [];
  let { count } = state;
  // the slack keeps the browser and Python in step when a tick falls exactly on a frame
  for (let tick = state.start + (count * 1000) / FPS; tick <= t + 1e-6; tick = state.start + (count * 1000) / FPS) {
    const share = (tick - last.t) / (t - last.t);
    const before = last.pose;
    if (!before || !pose) poses.push(share >= 0.5 ? pose : before); // nothing to blend with: take the nearer one
    else poses.push(before.map((v, k) => v + (pose[k] - v) * share));
    count += 1;
  }
  return { state: { start: state.start, count, last: { t, pose } }, poses, restarted: false };
}
