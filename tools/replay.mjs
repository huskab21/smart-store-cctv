#!/usr/bin/env node
// Replays a demo recording (recording-*.json) through the same rules as the browser.
// Usage: node tools/replay.mjs recording.json [--set concealDwellMs=500 --set cooldownMs=2000] [--quiet]
//        [--model actions.json | --no-model]
// The action model is the demo's own landing/demo/action-model.json unless --model names another or --no-model
// turns it off; its hits feed the suspicion score like in the browser.
// If the recording has marks («Тэмдэглэх» taps), it also prints recall and false alarms per hour.
import { existsSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { DEFAULTS, toShelf } from '../landing/demo/rules.js';
import { unpackLandmarks } from '../landing/demo/pipeline.js';
import { NOSE } from '../landing/demo/head-turn.js';
import { TRACK_DEFAULTS, createTracks, stepTracks } from '../landing/demo/tracks.js';
import { loadModel } from '../landing/demo/action-watch.js';
import { MARK_WINDOW, scoreAlerts } from './score.mjs';

/**
 * @typedef {import('../landing/demo/rules.js').Rect} Rect
 * @typedef {import('../landing/demo/rules.js').Polygon} Polygon
 * @typedef {import('../landing/demo/rules.js').Landmark} Landmark
 * @typedef {{p: number[], n?: number[]}} PoseRow
 * @typedef {{t: number, p: number[] | null, n?: number[], b?: Rect[], ps?: PoseRow[]}} FrameRow p/n: first person, ps: the others
 * @typedef {{t: number, side: string, type: string, place?: string, who?: number}} EventRow
 * @typedef {{t: number, shelf: Polygon | null, bag: Rect | null}} ZoneRow
 * @typedef {{version: number, cfg?: {aspect?: unknown}, zones: ZoneRow[], marks?: {t: number}[], events: EventRow[], frames: FrameRow[]}} Recording
 * @typedef {{t: number, who: number, prob: number, place: string | null}} ModelHit
 * @typedef {import('../landing/demo/action-model.js').ActionModel} ActionModel
 */

const MATCH_MS = 1000; // a replayed alert within this time of a recorded one counts as the same alert
const DEMO_MODEL = fileURLToPath(new URL('../landing/demo/action-model.json', import.meta.url));

/** @param {string} msg @returns {never} */
function fail(msg) {
  process.stderr.write(`${msg}\n`);
  process.exit(1);
}

/** @param {unknown} v @returns {v is Rect} */
const isRect = (v) => typeof v === 'object' && v !== null && ['x1', 'y1', 'x2', 'y2'].every((k) => typeof (/** @type {Record<string, unknown>} */ (v))[k] === 'number');

/** @param {unknown} v */
const isNose = (v) => Array.isArray(v) && v.length === 3 && v.every((x) => typeof x === 'number');

/** @param {unknown} raw @returns {Recording} */
function validate(raw) {
  if (typeof raw !== 'object' || raw === null) fail('Not a recording: expected a JSON object.');
  const r = /** @type {Record<string, unknown>} */ (raw);
  if (r.version !== 1) fail(`Unsupported recording version: ${String(r.version)}`);
  if (!Array.isArray(r.frames) || !Array.isArray(r.zones) || !Array.isArray(r.events)) fail('Recording must have frames, zones and events arrays.');
  for (const f of r.frames) {
    if (typeof f?.t !== 'number' || !(f.p === null || Array.isArray(f.p))) fail('Bad frame row: each frame needs t (number) and p (array or null).');
    if (f.n !== undefined && !isNose(f.n)) fail('Bad frame row: n must be [x, y, visibility].');
    if (f.ps !== undefined && !(Array.isArray(f.ps) && f.ps.every((x) => Array.isArray(x?.p) && (x.n === undefined || isNose(x.n))))) fail('Bad frame row: ps must be a list of {p, n?}.');
    if (f.b !== undefined && !(Array.isArray(f.b) && f.b.every(isRect))) fail('Bad frame row: b must be a list of rectangles.');
  }
  for (const z of r.zones) {
    const shelf = z?.shelf === null ? null : toShelf(z?.shelf);
    if (typeof z?.t !== 'number' || (z.shelf !== null && !shelf) || !(z.bag === null || isRect(z.bag))) fail('Bad zones row.');
    z.shelf = shelf; // older recordings hold a rectangle: replay it as 4 corners
  }
  if (r.marks !== undefined && !(Array.isArray(r.marks) && r.marks.every((m) => typeof m?.t === 'number'))) fail('Bad marks: each mark needs t (number).');
  return /** @type {Recording} */ (raw);
}

/** @param {string[]} args */
function parseArgs(args) {
  /** @type {Record<string, number>} */
  const overrides = {};
  let file = '';
  let quiet = false;
  /** @type {string | null} */
  let model = existsSync(DEMO_MODEL) ? DEMO_MODEL : null;
  for (let i = 0; i < args.length; i += 1) {
    const a = args[i];
    if (a === '--quiet') quiet = true;
    else if (a === '--no-model') model = null;
    else if (a === '--model') model = args[++i] ?? fail('--model needs a file.');
    else if (a === '--set') {
      const [key, value] = (args[++i] ?? '').split('=');
      if (!(key in DEFAULTS)) fail(`Unknown setting "${key}". Known: ${Object.keys(DEFAULTS).join(', ')}`);
      const n = Number(value);
      if (!Number.isFinite(n)) fail(`--set ${key} needs a number.`);
      overrides[key] = n;
    } else file = a;
  }
  if (!file) fail('Usage: node tools/replay.mjs recording.json [--set key=value ...] [--quiet] [--model actions.json | --no-model]');
  return { file, overrides, quiet, model };
}

/** @param {number} ms */
const clock = (ms) => `${String(Math.floor(ms / 60000)).padStart(2, '0')}:${String(Math.floor(ms / 1000) % 60).padStart(2, '0')}.${String(Math.floor(ms % 1000)).padStart(3, '0')}`;

/** @param {EventRow} e */
const label = (e) => `${e.who ? `#${e.who} ` : ''}${e.side.padEnd(5)} ${e.type}${e.place ? ` (${e.place})` : ''}`;

/** @param {PoseRow} row @returns {Landmark[]} */
function poseFromRow(row) {
  const lms = unpackLandmarks(row.p);
  if (row.n) lms[NOSE] = { x: row.n[0], y: row.n[1], visibility: row.n[2] }; // older recordings have no nose
  return lms;
}

/** All people in a frame; p/n is the first one. @param {FrameRow} frame @returns {Landmark[][]} */
function framePoses(frame) {
  const first = frame.p ? [{ p: frame.p, n: frame.n }] : [];
  return [...first, ...(frame.ps ?? [])].map(poseFromRow);
}

/** @param {string} path @returns {ActionModel} */
function readModel(path) {
  try {
    return loadModel(JSON.parse(readFileSync(path, 'utf8')));
  } catch (err) {
    return fail(`Could not use the action model ${path}: ${err instanceof Error ? err.message : err}`);
  }
}

/**
 * @param {Recording} rec @param {typeof DEFAULTS} cfg @param {ActionModel | null} model
 * @returns {{events: EventRow[], scoreAlertTimes: number[], modelHits: ModelHit[]}} rule events, suspicion-score alert times, action model hits
 */
function replay(rec, cfg, model) {
  let tracks = createTracks();
  let zoneIdx = 0;
  /** @type {EventRow[]} */
  const out = [];
  /** @type {number[]} */
  const scoreAlertTimes = [];
  /** @type {ModelHit[]} */
  const modelHits = [];
  for (const frame of rec.frames) {
    while (zoneIdx + 1 < rec.zones.length && rec.zones[zoneIdx + 1].t <= frame.t) zoneIdx += 1;
    const zone = rec.zones[zoneIdx] ?? { shelf: null, bag: null };
    const bags = [...(zone.bag ? [zone.bag] : []), ...(frame.b ?? [])];
    const step = stepTracks(tracks, framePoses(frame), zone.shelf, bags, frame.t, cfg, TRACK_DEFAULTS, model);
    tracks = step.tracks;
    for (const person of step.people) {
      for (const { side, event } of person.events) {
        out.push({ t: frame.t, side, type: event.type, ...(event.type === 'suspicious' ? { place: event.place } : {}), who: person.id });
      }
      if (person.ai?.hit) modelHits.push({ t: frame.t, who: person.id, ...person.ai.hit });
      if (person.alert) scoreAlertTimes.push(frame.t);
    }
  }
  return { events: out, scoreAlertTimes, modelHits };
}

/** @param {EventRow[]} a @param {EventRow[]} b @returns {number} alerts in a with a matching alert in b */
function matched(a, b) {
  const left = b.filter((e) => e.type === 'suspicious');
  let n = 0;
  for (const e of a.filter((x) => x.type === 'suspicious')) {
    const i = left.findIndex((x) => Math.abs(x.t - e.t) <= MATCH_MS);
    if (i >= 0) {
      n += 1;
      left.splice(i, 1);
    }
  }
  return n;
}

/** @param {string} name @param {number[]} alertTimes @param {Recording} rec @param {number} lastT @returns {string} */
function markLine(name, alertTimes, rec, lastT) {
  const s = scoreAlerts(alertTimes, (rec.marks ?? []).map((m) => m.t), lastT);
  const pct = s.recall === null ? '-' : `${Math.round(s.recall * 100)}%`;
  const perHour = s.falsePerHour === null ? '-' : s.falsePerHour.toFixed(1);
  return `${name}: caught ${s.hits}, missed ${s.misses}, recall ${pct}, false alarms ${s.falseAlarms} (${perHour} per hour)`;
}

/** @param {EventRow[]} events @param {number[]} scoreAlertTimes @param {ModelHit[] | null} modelHits @param {Recording} rec @param {number} lastT @returns {string[]} */
function scoreLines(events, scoreAlertTimes, modelHits, rec, lastT) {
  if (!rec.marks || rec.marks.length === 0) return ['marks: none (tap «Тэмдэглэх» while recording to measure recall)'];
  const ruleTimes = events.filter((e) => e.type === 'suspicious').map((e) => e.t);
  return [
    `marks: ${rec.marks.length} (window -${MARK_WINDOW.beforeMs / 1000} s / +${MARK_WINDOW.afterMs / 1000} s)`,
    markLine('rule alerts ', ruleTimes, rec, lastT),
    markLine('score alerts', scoreAlertTimes, rec, lastT),
    ...(modelHits ? [markLine('model hits  ', modelHits.map((h) => h.t), rec, lastT)] : []),
  ];
}

function main() {
  const { file, overrides, quiet, model: modelPath } = parseArgs(process.argv.slice(2));
  /** @type {unknown} */
  let raw;
  try {
    raw = JSON.parse(readFileSync(file, 'utf8'));
  } catch {
    fail(`Could not read ${file} as JSON.`);
  }
  const rec = validate(raw);
  // Older recordings have no aspect: replay them as square, like the demo did then.
  const aspect = typeof rec.cfg?.aspect === 'number' && rec.cfg.aspect > 0 ? rec.cfg.aspect : DEFAULTS.aspect;
  const cfg = { ...DEFAULTS, aspect, ...overrides };
  const model = modelPath ? readModel(modelPath) : null;
  const { events, scoreAlertTimes, modelHits } = replay(rec, cfg, model);
  if (!quiet) {
    const rows = [
      ...events.map((e) => ({ t: e.t, text: label(e) })),
      ...modelHits.map((h) => ({ t: h.t, text: `#${h.who} model hide${h.place ? ` (${h.place})` : ''} ${Math.round(h.prob * 100)}%` })),
    ].sort((a, b) => a.t - b.t);
    for (const row of rows) process.stdout.write(`${clock(row.t)}  ${row.text}\n`);
  }

  const lastT = rec.frames.at(-1)?.t ?? 0;
  const hours = lastT / 3_600_000;
  const alerts = events.filter((e) => e.type === 'suspicious').length;
  const recorded = rec.events.filter((e) => e.type === 'suspicious').length;
  const same = matched(events, rec.events);
  process.stdout.write(
    [
      '',
      `frames: ${rec.frames.length}, length: ${clock(lastT)}`,
      `settings changed: ${Object.keys(overrides).length ? JSON.stringify(overrides) : 'none'}`,
      `alerts now: ${alerts}${hours > 0 ? ` (${(alerts / hours).toFixed(1)} per hour)` : ''}`,
      `alerts in recording: ${recorded}, same: ${same}, new: ${alerts - same}, gone: ${recorded - same}`,
      `score alerts: ${scoreAlertTimes.length}${hours > 0 ? ` (${(scoreAlertTimes.length / hours).toFixed(1)} per hour)` : ''}`,
      model ? `action model: ${modelHits.length} hits (alert bar ${model.alert.minProb} x ${model.alert.hits} windows${model.trained ? `, trained ${model.trained}` : ''})` : 'action model: off',
      ...scoreLines(events, scoreAlertTimes, model ? modelHits : null, rec, lastT),
      '',
    ].join('\n'),
  );
}

main();
