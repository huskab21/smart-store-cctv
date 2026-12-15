// The action model: boosted trees kept as plain JSON (action-model.json), written by services/vision/train.py.
// Pure: no DOM. Keep in step with services/vision/action_model.py, which reads the same file.
//
// One tree: node i is a leaf when f[i] is -1 and then t[i] is its value; else go to l[i] when feature f[i] < t[i],
// to r[i] otherwise. Numbers are compared as 32-bit floats, like XGBoost does. "g" is the tree's class group.
//
// The alert bar depends on how poses are read. This page reads them from the whole frame, so it takes
// alert.minProbFor.frame when the file has it (detect.py takes "boxes"), else alert.minProb.

/**
 * @typedef {{window: number, step: number, hits: number, minProb: number, cooldownMs: number}} AlertConfig
 * @typedef {{classes: string[], normal: number, isBinary: boolean, count: number, base: number[], roots: Int32Array,
 *            group: Int32Array, feature: Int32Array, value: Float32Array, left: Int32Array, right: Int32Array,
 *            alert: AlertConfig, trained: string}} ActionModel
 */

export const MODEL_FORMAT = 'smartstore-action-trees';
export const MODEL_VERSION = 1;

/** @param {unknown} v @returns {v is Record<string, unknown>} */
const isObject = (v) => typeof v === 'object' && v !== null && !Array.isArray(v);

/** @param {unknown} v @returns {v is number[]} */
const isNumbers = (v) => Array.isArray(v) && v.every((n) => typeof n === 'number' && Number.isFinite(n));

/** @param {unknown} v @param {number} fallback @param {number} low @param {number} high */
const numberIn = (v, fallback, low, high) => (typeof v === 'number' && v >= low && v <= high ? v : fallback);

/**
 * Checks a parsed model file and packs its trees into flat arrays. @param {unknown} spec
 * @param {{featuresVersion: number, featureCount: number, window: number, step: number}} expect what this page computes
 * @returns {ActionModel} throws Error when the file is not a usable model
 */
export function compileModel(spec, expect) {
  if (!isObject(spec) || spec.format !== MODEL_FORMAT || spec.version !== MODEL_VERSION) throw new Error('not an action model');
  const { classes, objective, base, trees } = spec;
  const features = isObject(spec.features) ? spec.features : {};
  if (!Array.isArray(classes) || !classes.every((c) => typeof c === 'string') || !classes.includes('normal')) throw new Error('bad classes');
  const isBinary = objective === 'binary:logistic';
  const groups = isBinary ? 1 : classes.length;
  if ((!isBinary && objective !== 'multi:softprob') || isBinary !== (classes.length === 2)) throw new Error('bad objective');
  if (!isNumbers(base) || base.length !== groups) throw new Error('bad base');
  const count = features.count;
  if (features.version !== expect.featuresVersion || count !== expect.featureCount || features.window !== expect.window || features.step !== expect.step) {
    throw new Error('model was trained on other features than this page computes');
  }
  if (!Array.isArray(trees) || trees.length === 0) throw new Error('no trees');

  const total = trees.reduce((sum, tree) => sum + (isObject(tree) && Array.isArray(tree.f) ? tree.f.length : 0), 0);
  const model = {
    classes: /** @type {string[]} */ (classes),
    normal: classes.indexOf('normal'),
    isBinary,
    count,
    base,
    roots: new Int32Array(trees.length),
    group: new Int32Array(trees.length),
    feature: new Int32Array(total),
    value: new Float32Array(total),
    left: new Int32Array(total),
    right: new Int32Array(total),
    alert: alertConfig(spec.alert, expect),
    trained: isObject(spec.trained) && typeof spec.trained.date === 'string' ? spec.trained.date : '',
  };
  let at = 0;
  trees.forEach((tree, row) => {
    if (!isObject(tree)) throw new Error(`tree ${row} is broken`);
    const { f, t, l, r } = tree;
    const g = tree.g ?? 0;
    if (!isNumbers(f) || !isNumbers(t) || !isNumbers(l) || !isNumbers(r) || f.length === 0) throw new Error(`tree ${row} is broken`);
    if (t.length !== f.length || l.length !== f.length || r.length !== f.length) throw new Error(`tree ${row} has uneven arrays`);
    if (typeof g !== 'number' || !Number.isInteger(g) || g < 0 || g >= groups) throw new Error(`tree ${row} has a bad group`);
    model.roots[row] = at;
    model.group[row] = g;
    for (let i = 0; i < f.length; i += 1) {
      const isSplit = f[i] >= 0;
      // Children always come after their parent, so a walk down the tree must end.
      const isBad = !Number.isInteger(f[i]) || f[i] >= count || (isSplit && !(Number.isInteger(l[i]) && Number.isInteger(r[i]) && l[i] > i && r[i] > i && l[i] < f.length && r[i] < f.length));
      if (isBad) throw new Error(`tree ${row} is broken`);
      model.feature[at + i] = isSplit ? f[i] : -1;
      model.value[at + i] = t[i];
      model.left[at + i] = isSplit ? at + l[i] : 0;
      model.right[at + i] = isSplit ? at + r[i] : 0;
    }
    at += f.length;
  });

  const test = spec.selftest;
  if (isObject(test) && isNumbers(test.x) && isNumbers(test.p)) {
    const got = predictProba(model, test.x);
    const want = test.p;
    if (got.length !== want.length || got.some((p, i) => Math.abs(p - want[i]) > 1e-4)) throw new Error('model failed its self-test');
  }
  return model;
}

/** @param {unknown} raw @param {{window: number, step: number}} expect @returns {AlertConfig} */
function alertConfig(raw, expect) {
  const a = isObject(raw) ? raw : {};
  const mine = isObject(a.minProbFor) ? a.minProbFor.frame : undefined;
  return {
    window: expect.window,
    step: expect.step,
    hits: Math.round(numberIn(a.hits, 3, 1, 50)),
    minProb: numberIn(mine, numberIn(a.minProb, 0.8, 0.01, 1), 0.01, 1),
    cooldownMs: numberIn(a.cooldownS, 5, 0, 600) * 1000,
  };
}

/** @param {ActionModel} model @param {ArrayLike<number>} features @returns {number[]} one chance per class, in the order of model.classes */
export function predictProba(model, features) {
  if (features.length !== model.count) throw new Error(`expected ${model.count} features, got ${features.length}`);
  const x = Float32Array.from(features); // XGBoost compares 32-bit floats
  const margins = [...model.base];
  for (let row = 0; row < model.roots.length; row += 1) {
    let node = model.roots[row];
    while (model.feature[node] >= 0) node = x[model.feature[node]] < model.value[node] ? model.left[node] : model.right[node];
    margins[model.group[row]] += model.value[node];
  }
  if (model.isBinary) {
    const positive = 1 / (1 + Math.exp(-margins[0]));
    return [1 - positive, positive];
  }
  const top = Math.max(...margins);
  const shifted = margins.map((m) => Math.exp(m - top));
  const sum = shifted.reduce((a, b) => a + b, 0);
  return shifted.map((s) => s / sum);
}

/**
 * The chance that one sample is not normal, and the hiding place the model names. A two-class model only says
 * "suspicious": place is null and comes from the body zones in rules.js instead.
 * @param {ActionModel} model @param {ArrayLike<number>} features @returns {{prob: number, place: string | null}}
 */
export function suspicion(model, features) {
  const probs = predictProba(model, features);
  const prob = 1 - probs[model.normal];
  if (model.classes.length === 2) return { prob, place: null };
  let best = -1;
  probs.forEach((p, i) => {
    if (i !== model.normal && (best < 0 || p > probs[best])) best = i;
  });
  return { prob, place: model.classes[best] };
}
