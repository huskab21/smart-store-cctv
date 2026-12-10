#!/usr/bin/env node
// Replays a demo recording (recording-*.json) through the same rules as the browser.
// Usage: node tools/replay.mjs recording.json [--set concealDwellMs=500 --set cooldownMs=2000] [--quiet]
// If the recording has marks («Тэмдэглэх» taps), it also prints recall and false alarms per hour.
import { readFileSync } from 'node:fs';
import { DEFAULTS, toShelf } from '../landing/demo/rules.js';
import { unpackLandmarks } from '../landing/demo/pipeline.js';
import { NOSE } from '../landing/demo/head-turn.js';
import { createTracks, stepTracks } from '../landing/demo/tracks.js';
import { tallyEvents } from '../landing/demo/outcomes.js';
import { MARK_WINDOW, scoreAlerts } from './score.mjs';

/**
 * @typedef {import('../landing/demo/rules.js').Rect} Rect
 * @typedef {import('../landing/demo/rules.js').Polygon} Polygon
 * @typedef {import('../landing/demo/rules.js').Landmark} Landmark
 * @typedef {{p: number[], n?: number[]}} PoseRow
 * @typedef {{t: number, p: number[] | null, n?: number[], b?: Rect[], ps?: PoseRow[]}} FrameRow p/n: first person, ps: the others
 * @typedef {{t: number, side: string, type: string, place?: string, who?: number}} EventRow
 * @typedef {{t: number, shelf: Polygon | null, bag: Rect | null}} ZoneRow
 * @typedef {{version: number, zones: ZoneRow[], marks?: {t: number}[], events: EventRow[], frames: FrameRow[]}} Recording
 */

const MATCH_MS = 1000; // a replayed alert within this time of a recorded one counts as the same alert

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
  for (let i = 0; i < args.length; i += 1) {
    const a = args[i];
    if (a === '--quiet') quiet = true;
    else if (a === '--set') {
      const [key, value] = (args[++i] ?? '').split('=');
      if (!(key in DEFAULTS)) fail(`Unknown setting "${key}". Known: ${Object.keys(DEFAULTS).join(', ')}`);
      const n = Number(value);
      if (!Number.isFinite(n)) fail(`--set ${key} needs a number.`);
      overrides[key] = n;
    } else file = a;
  }
  if (!file) fail('Usage: node tools/replay.mjs recording.json [--set key=value ...] [--quiet]');
  return { file, overrides, quiet };
}

/** @param {number} ms */
const clock = (ms) => `${String(Math.floor(ms / 60000)).padStart(2, '0')}:${String(Math.floor(ms / 1000) % 60).padStart(2, '0')}.${String(Math.floor(ms % 1000)).padStart(3, '0')}`;

/** @param {EventRow} e */
const label = (e) => `${e.who ? `#${e.who} ` : ''}${e.side.padEnd(5)} ${e.type}${e.place ? ` (${e.place})` : ''}`;

/** Two outcomes of a pick: kept in view (normal) or hidden (suspicious). @param {EventRow[]} events @returns {string} */
function outcomeLine(events) {
  const t = tallyEvents(events);
  return `picks: ${t.picked} -> visible (normal): ${t.visible}, hidden (suspicious): ${t.hidden}, put back: ${t.returned}`;
}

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

/**
 * @param {Recording} rec @param {typeof DEFAULTS} cfg
 * @returns {{events: EventRow[], scoreAlertTimes: number[]}} rule events and suspicion-score alert times
 */
function replay(rec, cfg) {
  let tracks = createTracks();
  let zoneIdx = 0;
  /** @type {EventRow[]} */
  const out = [];
  /** @type {number[]} */
  const scoreAlertTimes = [];
  for (const frame of rec.frames) {
    while (zoneIdx + 1 < rec.zones.length && rec.zones[zoneIdx + 1].t <= frame.t) zoneIdx += 1;
    const zone = rec.zones[zoneIdx] ?? { shelf: null, bag: null };
    const bags = [...(zone.bag ? [zone.bag] : []), ...(frame.b ?? [])];
    const step = stepTracks(tracks, framePoses(frame), zone.shelf, bags, frame.t, cfg);
    tracks = step.tracks;
    for (const person of step.people) {
      for (const { side, event } of person.events) {
        out.push({ t: frame.t, side, type: event.type, ...(event.type === 'suspicious' ? { place: event.place } : {}), who: person.id });
      }
      if (person.alert) scoreAlertTimes.push(frame.t);
    }
  }
  return { events: out, scoreAlertTimes };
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

/** @param {EventRow[]} events @param {number[]} scoreAlertTimes @param {Recording} rec @param {number} lastT @returns {string[]} */
function scoreLines(events, scoreAlertTimes, rec, lastT) {
  if (!rec.marks || rec.marks.length === 0) return ['marks: none (tap «Тэмдэглэх» while recording to measure recall)'];
  const ruleTimes = events.filter((e) => e.type === 'suspicious').map((e) => e.t);
  return [
    `marks: ${rec.marks.length} (window -${MARK_WINDOW.beforeMs / 1000} s / +${MARK_WINDOW.afterMs / 1000} s)`,
    markLine('rule alerts ', ruleTimes, rec, lastT),
    markLine('score alerts', scoreAlertTimes, rec, lastT),
  ];
}

function main() {
  const { file, overrides, quiet } = parseArgs(process.argv.slice(2));
  /** @type {unknown} */
  let raw;
  try {
    raw = JSON.parse(readFileSync(file, 'utf8'));
  } catch {
    fail(`Could not read ${file} as JSON.`);
  }
  const rec = validate(raw);
  const cfg = { ...DEFAULTS, ...overrides };
  const { events, scoreAlertTimes } = replay(rec, cfg);
  if (!quiet) for (const e of events) process.stdout.write(`${clock(e.t)}  ${label(e)}\n`);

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
      outcomeLine(events),
      `alerts now: ${alerts}${hours > 0 ? ` (${(alerts / hours).toFixed(1)} per hour)` : ''}`,
      `alerts in recording: ${recorded}, same: ${same}, new: ${alerts - same}, gone: ${recorded - same}`,
      `score alerts: ${scoreAlertTimes.length}${hours > 0 ? ` (${(scoreAlertTimes.length / hours).toFixed(1)} per hour)` : ''}`,
      ...scoreLines(events, scoreAlertTimes, rec, lastT),
      '',
    ].join('\n'),
  );
}

main();
