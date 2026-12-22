"use client";

import { useEffect, useRef } from "react";

// A ribbon of thin gold light strands behind the page: it flows slowly, fans out to the right,
// and slides / tilts as the page scrolls. Drawn on one canvas; one still frame with reduced motion.
const STEPS = 90; // points per strand

type Spark = { s: number; u: number; v: number; size: number };

export default function LightStream() {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let w = 0;
    let h = 0;
    let strands = 0;
    let frame = 0;
    let sparks: Spark[] = [];

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      w = window.innerWidth;
      h = window.innerHeight;
      canvas.width = w * dpr;
      canvas.height = h * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      strands = w < 760 ? 26 : 54;
      sparks = Array.from({ length: w < 760 ? 30 : 70 }, () => ({
        s: Math.random(),
        u: Math.random(),
        v: 0.0006 + Math.random() * 0.0016,
        size: 0.6 + Math.random() * 1.6,
      }));
    };

    // Point of strand s (0..1 across the ribbon) at u (0..1 along it), time t, scroll progress p
    const point = (s: number, u: number, t: number, p: number) => {
      const x = -0.1 * w + u * 1.2 * w;
      const tilt = 0.55 - 0.35 * p; // the ribbon flattens as the page goes down
      const base = h * (0.95 - 0.55 * p) - u * h * tilt;
      const wave = Math.sin(u * 4.2 + t * 0.35) * h * 0.06 + Math.sin(u * 9 - t * 0.5) * h * 0.015;
      const spread = h * (0.03 + 0.42 * Math.pow(u, 1.5)); // narrow on the left, fanned out on the right
      // each strand has its own frequency, so strands cross like loose fibres
      const wobble = Math.sin(u * (5 + s * 6) + s * 11 + t * 0.6) * h * 0.03 * u;
      return [x, base + wave + (s - 0.5) * spread + wobble];
    };

    const draw = (now: number) => {
      const t = now / 1000;
      const max = document.documentElement.scrollHeight - h;
      const p = max > 0 ? Math.min(window.scrollY / max, 1) : 0;
      ctx.clearRect(0, 0, w, h);
      ctx.globalCompositeOperation = "lighter";

      // Soft glow under the ribbon
      ctx.filter = "blur(28px)";
      ctx.lineWidth = h * 0.09;
      ctx.strokeStyle = "rgba(245, 170, 20, 0.22)";
      ctx.beginPath();
      for (let i = 0; i <= STEPS; i++) {
        const [x, y] = point(0.5, i / STEPS, t, p);
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.stroke();
      ctx.filter = "none";

      // The strands: brighter in the middle of the ribbon, fading at both ends
      ctx.lineWidth = 1;
      for (let k = 0; k < strands; k++) {
        const s = k / (strands - 1);
        const edge = 1 - Math.abs(s - 0.5) * 2;
        const grad = ctx.createLinearGradient(0, 0, w, 0);
        const a = 0.08 + 0.32 * edge;
        const warm = k % 3 === 0 ? "255, 150, 20" : k % 3 === 1 ? "255, 200, 60" : "255, 232, 150";
        grad.addColorStop(0, `rgba(${warm}, 0)`);
        grad.addColorStop(0.35, `rgba(${warm}, ${a})`);
        grad.addColorStop(0.8, `rgba(${warm}, ${a * 0.8})`);
        grad.addColorStop(1, `rgba(${warm}, 0)`);
        ctx.strokeStyle = grad;
        ctx.beginPath();
        for (let i = 0; i <= STEPS; i++) {
          const [x, y] = point(s, i / STEPS, t, p);
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.stroke();
      }

      // Sparks drifting along the strands
      for (const sp of sparks) {
        if (!still) sp.u = (sp.u + sp.v) % 1;
        const [x, y] = point(sp.s, sp.u, t, p);
        const fade = Math.sin(sp.u * Math.PI);
        ctx.fillStyle = `rgba(255, 220, 120, ${0.7 * fade})`;
        ctx.beginPath();
        ctx.arc(x, y, sp.size, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalCompositeOperation = "source-over";
      if (!still) frame = requestAnimationFrame(draw);
    };

    const redrawStill = () => still && draw(0);
    resize();
    frame = requestAnimationFrame(draw);
    const onResize = () => {
      resize();
      redrawStill();
    };
    window.addEventListener("resize", onResize);
    window.addEventListener("scroll", redrawStill, { passive: true });
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", onResize);
      window.removeEventListener("scroll", redrawStill);
    };
  }, []);

  return <canvas ref={canvasRef} className="light-stream" aria-hidden="true" />;
}
