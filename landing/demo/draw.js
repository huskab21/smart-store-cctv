// Draws zones, skeleton and hand points on the overlay canvas.

/**
 * @typedef {import('./rules.js').Rect} Rect
 * @typedef {import('./rules.js').Landmark} Landmark
 * @typedef {import('./rules.js').BodyZones} BodyZones
 * @typedef {import('./rules.js').Point} Point
 * @typedef {import('./rules.js').Polygon} Polygon
 * @typedef {{point: Point | null, isHolding: boolean}} HandView
 * @typedef {{lms: Landmark[] | null, body: BodyZones | null, hands: HandView[], label: string, isSuspicious: boolean, note?: string}} PersonView
 *   label goes before the status word, note (the action model's «AI 87%») after it
 * @typedef {{shelf: Polygon | null, bags: Rect[], draft: Rect | Point[] | null, people: PersonView[]}} Scene
 */

// MediaPipe pose landmark pairs, coloured by body part like common pose overlays.
const BONE_GROUPS = [
  { color: '#4ade80', bones: [[0, 2], [0, 5], [2, 7], [5, 8], [9, 10]] }, // head
  { color: '#e879f9', bones: [[11, 12], [11, 23], [12, 24], [23, 24]] }, // torso
  { color: '#3b82f6', bones: [[11, 13], [13, 15], [12, 14], [14, 16]] }, // arms
  { color: '#fb923c', bones: [[23, 25], [25, 27], [24, 26], [26, 28], [27, 31], [28, 32]] }, // legs
];
const NORMAL = '#22c55e';
const SUSPICIOUS = '#ef4444';

/** @param {Landmark | undefined} p @returns {p is Landmark} */
const isSeen = (p) => !!p && (p.visibility ?? 1) >= 0.5;

/**
 * @param {CanvasRenderingContext2D} ctx @param {Rect} r @param {string} color @param {string} label @param {boolean} [dashed]
 */
function drawRect(ctx, r, color, label, dashed = false) {
  const { width: w, height: h } = ctx.canvas;
  ctx.save();
  ctx.strokeStyle = color;
  ctx.setLineDash(dashed ? [w / 80, w / 120] : []);
  ctx.strokeRect(r.x1 * w, r.y1 * h, (r.x2 - r.x1) * w, (r.y2 - r.y1) * h);
  if (label) {
    ctx.fillStyle = color;
    ctx.fillText(label, Math.min(r.x1, r.x2) * w + 6, Math.min(r.y1, r.y2) * h + w / 36);
  }
  ctx.restore();
}

/**
 * Shelf outline; an open one (still being drawn) shows its corners as dots.
 * @param {CanvasRenderingContext2D} ctx @param {Point[]} pts @param {string} color @param {string} label @param {boolean} isClosed
 */
function drawOutline(ctx, pts, color, label, isClosed) {
  const { width: w, height: h } = ctx.canvas;
  if (pts.length === 0) return;
  ctx.save();
  ctx.strokeStyle = color;
  ctx.fillStyle = color;
  ctx.setLineDash(isClosed ? [] : [w / 80, w / 120]);
  ctx.beginPath();
  pts.forEach((p, i) => (i === 0 ? ctx.moveTo(p.x * w, p.y * h) : ctx.lineTo(p.x * w, p.y * h)));
  if (isClosed) ctx.closePath();
  ctx.stroke();
  if (!isClosed) for (const p of pts) ctx.fillRect(p.x * w - 4, p.y * h - 4, 8, 8);
  if (label) {
    const top = pts.reduce((a, b) => (b.y < a.y ? b : a));
    ctx.fillText(label, top.x * w + 6, top.y * h + w / 36);
  }
  ctx.restore();
}

/** @param {CanvasRenderingContext2D} ctx @param {Scene} scene */
export function drawScene(ctx, scene) {
  const { width: w, height: h } = ctx.canvas;
  ctx.clearRect(0, 0, w, h);
  ctx.lineWidth = Math.max(2, w / 320);
  ctx.font = `600 ${Math.round(w / 40)}px system-ui, sans-serif`;

  if (scene.shelf) drawOutline(ctx, scene.shelf, '#3b82f6', 'ТАВИУР', true);
  for (const bag of scene.bags) drawRect(ctx, bag, '#f59e0b', 'УУТ / ЦҮНХ');
  if (Array.isArray(scene.draft)) drawOutline(ctx, scene.draft, '#ffffff', '', false);
  else if (scene.draft) drawRect(ctx, scene.draft, '#ffffff', '', true);

  for (const person of scene.people) drawPerson(ctx, person);
}

/** @param {CanvasRenderingContext2D} ctx @param {PersonView} person */
function drawPerson(ctx, person) {
  const { width: w, height: h } = ctx.canvas;
  if (person.body) {
    drawRect(ctx, person.body.chest, 'rgba(168,85,247,0.8)', 'ӨВӨР', true);
    ctx.strokeStyle = 'rgba(168,85,247,0.8)';
    for (const c of person.body.pockets) {
      ctx.beginPath();
      ctx.ellipse(c.cx * w, c.cy * h, c.rx * w, c.ry * h, 0, 0, Math.PI * 2);
      ctx.stroke();
    }
  }

  if (person.lms) {
    drawSkeleton(ctx, person.lms);
    drawStatusBox(ctx, person.lms, person);
  }

  for (const hand of person.hands) {
    if (!hand.point) continue;
    ctx.fillStyle = hand.isHolding ? '#facc15' : '#22c55e';
    ctx.beginPath();
    ctx.arc(hand.point.x * w, hand.point.y * h, w / 70, 0, Math.PI * 2);
    ctx.fill();
  }
}

/** @param {CanvasRenderingContext2D} ctx @param {Landmark[]} lms */
function drawSkeleton(ctx, lms) {
  const { width: w, height: h } = ctx.canvas;
  for (const { color, bones } of BONE_GROUPS) {
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    for (const [a, b] of bones) {
      const p = lms[a];
      const q = lms[b];
      if (!isSeen(p) || !isSeen(q)) continue;
      ctx.beginPath();
      ctx.moveTo(p.x * w, p.y * h);
      ctx.lineTo(q.x * w, q.y * h);
      ctx.stroke();
      for (const j of [p, q]) {
        ctx.beginPath();
        ctx.arc(j.x * w, j.y * h, w / 160, 0, Math.PI * 2);
        ctx.fill();
      }
    }
  }
}

/**
 * Box around the visible joints with a status tag: green normal, red suspicious.
 * @param {CanvasRenderingContext2D} ctx @param {Landmark[]} lms @param {PersonView} person
 */
function drawStatusBox(ctx, lms, person) {
  const { width: w, height: h } = ctx.canvas;
  const seen = lms.filter(isSeen);
  if (seen.length === 0) return;
  const pad = 0.03;
  const x1 = Math.max(0, Math.min(...seen.map((p) => p.x)) - pad) * w;
  const y1 = Math.max(0, Math.min(...seen.map((p) => p.y)) - pad * 1.5) * h;
  const x2 = Math.min(1, Math.max(...seen.map((p) => p.x)) + pad) * w;
  const y2 = Math.min(1, Math.max(...seen.map((p) => p.y)) + pad) * h;
  const color = person.isSuspicious ? SUSPICIOUS : NORMAL;
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineWidth *= 1.5;
  ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
  const text = (person.label ? `${person.label} · ` : '') + (person.isSuspicious ? 'Сэжигтэй' : 'Хэвийн') + (person.note ? ` · ${person.note}` : '');
  const tagH = w / 28;
  const tagY = Math.max(0, y1 - tagH);
  ctx.fillStyle = color;
  ctx.fillRect(x1, tagY, ctx.measureText(text).width + 12, tagH);
  ctx.fillStyle = '#ffffff';
  ctx.textBaseline = 'middle';
  ctx.fillText(text, x1 + 6, tagY + tagH / 2);
  ctx.restore();
}
