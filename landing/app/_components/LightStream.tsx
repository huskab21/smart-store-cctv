"use client";

import { useEffect, useRef } from "react";

// One gold stream of light that runs down the whole page like water. It lives in page space
// (scrollY + pixel y), so scrolling travels along it. One WebGL fragment shader on a full-screen
// triangle; with reduced motion it is redrawn only on scroll / resize. No WebGL: nothing is drawn.
const VERTEX = `attribute vec2 a; void main() { gl_Position = vec4(a, 0.0, 1.0); }`;

const FRAGMENT = `
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
uniform vec2 uRes;      // viewport in CSS px
uniform float uDpr;
uniform float uScroll;  // window.scrollY
uniform float uTime;    // seconds

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
             mix(hash(i + vec2(0.0, 1.0)), hash(i + 1.0), f.x), f.y);
}
float fbm(vec2 p) {
  float v = 0.0, a = 0.5;
  for (int i = 0; i < 3; i++) { v += a * noise(p); p = p * 2.03 + 17.0; a *= 0.5; }
  return v / 0.875;
}
// Centre line of the stream, as a share of the width, at s viewport heights down the page
// Low frequencies only, so the bends stay wide and soft.
float centre(float s) { return 0.5 + 0.26 * sin(s * 0.7 + 0.6) + 0.04 * sin(s * 1.5 + 2.0); }

void main() {
  vec2 px = gl_FragCoord.xy / uDpr;
  float s = (uScroll + uRes.y - px.y) / uRes.y;
  float slope = (centre(s + 0.01) - centre(s - 0.01)) / 0.02 * uRes.x / uRes.y;
  // signed distance across the stream, in viewport heights
  float d = (px.x - centre(s) * uRes.x) / uRes.y / sqrt(1.0 + slope * slope);
  float t = uTime;

  // domain-warped noise flowing downstream: the water's surface
  vec2 p = vec2(3.0 * s - 0.12 * t, 14.0 * d);
  vec2 q = vec2(fbm(0.6 * p + vec2(0.0, 0.05 * t)), fbm(0.6 * p + vec2(5.2, 1.3)));
  float n = fbm(p + 0.8 * q);

  float wid = 0.085 * (1.0 + 0.3 * sin(s * 1.1 + 1.0));
  float dw = d + 0.02 * (q.x - 0.5);
  float x = dw / wid;
  float body = exp(-x * x);
  float halo = exp(-x * x * 0.06);   // wide glow round the whole stream
  float caustic = pow(1.0 - abs(2.0 * n - 1.0), 8.0) * body;

  // Three strands braided round the centre like a twisted rope: the one in front is brighter.
  float strands = 0.0, fibres = 0.0;
  for (int k = 0; k < 3; k++) {
    float phase = s * 2.2 - t * 0.45 + float(k) * 2.094;
    float front = 0.35 + 0.65 * (0.5 + 0.5 * cos(phase));
    float xk = (dw - 0.55 * wid * sin(phase)) / (wid * 0.42);
    float g = exp(-xk * xk) * front;
    strands += g;
    fibres += pow(0.5 + 0.5 * sin(xk * 9.0 + n * 7.0), 10.0) * g;
  }

  vec3 col = vec3(0.44, 0.26, 0.08) * halo * 0.45
           + vec3(0.84, 0.64, 0.28) * (body * (0.18 + 0.25 * n) + strands * 0.45 + fibres * 0.35)
           + vec3(1.0, 0.94, 0.72) * (caustic * 0.7 + pow(strands, 3.0) * 0.18);
  gl_FragColor = vec4(col * 0.85, 1.0);
}`;

export default function LightStream() {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const gl = canvas?.getContext("webgl", { antialias: false, alpha: false });
    if (!canvas || !gl) return;

    const shader = (type: number, src: string) => {
      const sh = gl.createShader(type);
      if (!sh) return null;
      gl.shaderSource(sh, src);
      gl.compileShader(sh);
      return gl.getShaderParameter(sh, gl.COMPILE_STATUS) ? sh : null;
    };
    const vs = shader(gl.VERTEX_SHADER, VERTEX);
    const fs = shader(gl.FRAGMENT_SHADER, FRAGMENT);
    const prog = gl.createProgram();
    if (!vs || !fs || !prog) return; // decorative: no stream rather than an error
    gl.attachShader(prog, vs);
    gl.attachShader(prog, fs);
    gl.bindAttribLocation(prog, 0, "a");
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return;
    gl.useProgram(prog);

    // one triangle that covers the screen
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);

    const uRes = gl.getUniformLocation(prog, "uRes");
    const uDpr = gl.getUniformLocation(prog, "uDpr");
    const uScroll = gl.getUniformLocation(prog, "uScroll");
    const uTime = gl.getUniformLocation(prog, "uTime");
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let frame = 0;

    const resize = () => {
      const w = window.innerWidth;
      const h = window.innerHeight;
      const dpr = Math.min(window.devicePixelRatio || 1, w < 760 ? 1 : 1.5);
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.uniform2f(uRes, w, h);
      gl.uniform1f(uDpr, dpr);
    };

    const draw = (now: number) => {
      gl.uniform1f(uScroll, window.scrollY);
      gl.uniform1f(uTime, still ? 0 : now / 1000);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      if (!still) frame = requestAnimationFrame(draw);
    };

    const redrawStill = () => still && draw(0);
    const onResize = () => {
      resize();
      redrawStill();
    };
    resize();
    frame = requestAnimationFrame(draw);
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
