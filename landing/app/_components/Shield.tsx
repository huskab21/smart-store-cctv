import { cssVars } from "./cssVars";

const SHIELD = "M200 30 L350 85 V205 C350 300 285 370 200 410 C115 370 50 300 50 205 V85 Z";

// "Threat" dots that approach and get blocked by the shield: start offset (from centre) and delay
const THREATS = [
  { x: -190, y: -120, delay: "0s" },
  { x: 200, y: -60, delay: "1.1s" },
  { x: -170, y: 150, delay: "2.2s" },
  { x: 185, y: 170, delay: "3.3s" },
];

// Animated protection shield ("Зарчим" section). CSS-only animation, so it stays a server component.
export default function Shield() {
  return (
    <div className="shield-stage" aria-hidden="true">
      <svg viewBox="-40 -20 480 470" className="shield-svg">
        <defs>
          <linearGradient id="sh-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#1f232b" />
            <stop offset="100%" stopColor="#0b0c0f" />
          </linearGradient>
          <linearGradient id="sh-scan" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#f5b301" stopOpacity="0" />
            <stop offset="85%" stopColor="#f5b301" stopOpacity="0.18" />
            <stop offset="100%" stopColor="#f5b301" stopOpacity="0.7" />
          </linearGradient>
          <clipPath id="sh-clip">
            <path d={SHIELD} />
          </clipPath>
        </defs>

        {/* Protection waves spreading outwards */}
        {[0, 1, 2].map((i) => (
          <path key={i} d={SHIELD} className="sh-pulse" style={cssVars({ "--d": `${i * 1.2}s` })} />
        ))}

        {/* Approaching threats get blocked when they reach the shield */}
        {THREATS.map((t, i) => (
          <g key={i} className="sh-threat" style={cssVars({ "--x": `${t.x}px`, "--y": `${t.y}px`, "--d": t.delay })}>
            <circle cx="200" cy="215" r="7" />
            <circle cx="200" cy="215" r="14" className="sh-threat-ring" />
          </g>
        ))}

        {/* Shield */}
        <path d={SHIELD} fill="url(#sh-fill)" className="sh-body" />
        <g clipPath="url(#sh-clip)">
          <rect x="40" y="-90" width="320" height="90" fill="url(#sh-scan)" className="sh-scanline" />
          <g className="sh-grid">
            {[110, 160, 210, 260, 310, 360].map((y) => (
              <line key={y} x1="40" x2="360" y1={y} y2={y} />
            ))}
          </g>
        </g>
        <path d={SHIELD} className="sh-edge" />
        <path d={SHIELD} className="sh-inner" transform="translate(200 215) scale(0.8) translate(-200 -215)" />

        {/* Camera eye in the centre */}
        <circle cx="200" cy="215" r="46" className="sh-eye-ring" />
        <circle cx="200" cy="215" r="30" className="sh-eye" />
        <circle cx="200" cy="215" r="13" className="sh-pupil" />
        <path d="M178 216 l15 15 l30 -32" className="sh-check" />
      </svg>
      <div className="shield-status">
        <b></b>ХАМГААЛАЛТ ИДЭВХТЭЙ
      </div>
    </div>
  );
}
