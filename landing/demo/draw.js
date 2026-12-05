// Draws zones, skeleton and hand points on the overlay canvas.

/**
 * @typedef {import('./rules.js').Rect} Rect
 * @typedef {import('./rules.js').Landmark} Landmark
 * @typedef {import('./rules.js').BodyZones} BodyZones
 * @typedef {import('./rules.js').Point} Point
 * @typedef {{point: Point | null, isHolding: boolean}} HandView
 * @typedef {{lms: Landmark[] | null, body: BodyZones | null, hands: HandView[], label: string}} PersonView label is empty for one person
 * @typedef {{shelf: Rect | null, bags: Rect[], draft: Rect | null, people: PersonView[]}} Scene
 */

const BONES = [
  [11, 12], [11, 13], [13, 15], [12, 14], [14, 16],
  [11, 23], [12, 24], [23, 24], [23, 25], [24, 26],
];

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

/** @param {CanvasRenderingContext2D} ctx @param {Scene} scene */
export function drawScene(ctx, scene) {
  const { width: w, height: h } = ctx.canvas;
  ctx.clearRect(0, 0, w, h);
  ctx.lineWidth = Math.max(2, w / 320);
  ctx.font = `600 ${Math.round(w / 40)}px system-ui, sans-serif`;

  if (scene.shelf) drawRect(ctx, scene.shelf, '#3b82f6', 'ТАВИУР');
  for (const bag of scene.bags) drawRect(ctx, bag, '#f59e0b', 'УУТ / ЦҮНХ');
  if (scene.draft) drawRect(ctx, scene.draft, '#ffffff', '', true);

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
      ctx.ellipse(c.cx * w, c.cy * h, c.r * w, c.r * h, 0, 0, Math.PI * 2);
      ctx.stroke();
    }
  }

  const lms = person.lms;
  if (lms) {
    ctx.strokeStyle = 'rgba(255,255,255,0.7)';
    for (const [a, b] of BONES) {
      const p = lms[a];
      const q = lms[b];
      if (!p || !q || (p.visibility ?? 1) < 0.5 || (q.visibility ?? 1) < 0.5) continue;
      ctx.beginPath();
      ctx.moveTo(p.x * w, p.y * h);
      ctx.lineTo(q.x * w, q.y * h);
      ctx.stroke();
    }
  }

  const top = lms ? [lms[11], lms[12]].filter((p) => p && (p.visibility ?? 1) >= 0.5) : [];
  if (person.label && top.length > 0) {
    ctx.fillStyle = '#ffffff';
    const x = top.reduce((s, p) => s + p.x, 0) / top.length;
    ctx.fillText(person.label, x * w, Math.min(...top.map((p) => p.y)) * h - w / 30);
  }

  for (const hand of person.hands) {
    if (!hand.point) continue;
    ctx.fillStyle = hand.isHolding ? '#facc15' : '#22c55e';
    ctx.beginPath();
    ctx.arc(hand.point.x * w, hand.point.y * h, w / 70, 0, Math.PI * 2);
    ctx.fill();
  }
}
