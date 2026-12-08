"use client";

import { useEffect, useRef, useState } from "react";
import { cssVars } from "./cssVars";

const TARGET_PCT = 94;

// Dark card: flow from camera frame to alert. Plays in sequence when visible and keeps re-counting the confidence %.
export default function InkCard() {
  const ref = useRef<HTMLDivElement>(null);
  const [play, setPlay] = useState(false);
  const [pct, setPct] = useState(0);
  // ScrollReveal skips this card (React owns its className), so the reveal is handled here
  const [inView, setInView] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    let timer: ReturnType<typeof setTimeout>;
    let frame = 0;
    const observer = new IntersectionObserver(
      (entries) => {
        if (!entries[0].isIntersecting) return;
        setPlay(true);
        observer.disconnect();
        // The yellow bar re-reads forever: 0 → 94% (1.6 s), hold 2.4 s, start over
        const cycle = () => {
          const start = performance.now();
          const tick = (now: number) => {
            const p = Math.min((now - start) / 1600, 1);
            setPct(Math.round(TARGET_PCT * (1 - Math.pow(1 - p, 3))));
            if (p < 1) frame = requestAnimationFrame(tick);
            else
              timer = setTimeout(() => {
                setPct(0);
                timer = setTimeout(cycle, 350);
              }, 2400);
          };
          frame = requestAnimationFrame(tick);
        };
        timer = setTimeout(cycle, 1600);
      },
      { threshold: 0.4 }
    );
    const snapMode = matchMedia("(min-width: 761px) and (min-height: 620px)");
    const revealObserver = new IntersectionObserver(
      (entries) => {
        const visible = entries[0].isIntersecting;
        if (visible || snapMode.matches) setInView(visible);
      },
      { threshold: 0.15 }
    );
    revealObserver.observe(el);
    observer.observe(el);
    return () => {
      observer.disconnect();
      revealObserver.disconnect();
      clearTimeout(timer);
      cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <div
      ref={ref}
      className={`card card-ink reveal${inView ? " in" : ""}${play ? " play" : ""}`}
      data-own-reveal
      style={cssVars({ "--i": 2 })}
      aria-label="Камерын дүрсээс мэдэгдэл хүртэлх урсгал"
    >
      <div className="pipe">
        <div className="pipe-row st" style={cssVars({ "--t": ".3s" })}>
          <span>камер · тавиур #4</span>
          <small>live</small>
        </div>
        <span className="pipe-arrow st" style={cssVars({ "--t": ".6s" })}>↓ + AI шинжилгээ</span>
        <div className="chips">
          <i className="st" style={cssVars({ "--t": ".8s" })}>хүн илрэв</i>
          <i className="st" style={cssVars({ "--t": "1s" })}>бараа 18%</i>
          <i className="st" style={cssVars({ "--t": "1.2s" })}>касс</i>
        </div>
      </div>
      <div className="scan st" style={cssVars({ "--t": "1.5s" })}>
        <div className="pipe-row">
          <span>↓ шалгаж байна</span>
          <small>
            итгэл <b>{pct}</b>%
          </small>
        </div>
        <div className={`scan-bar${pct > 0 && pct < TARGET_PCT ? " reading" : ""}`}>
          <i style={{ width: `${pct}%` }}></i>
        </div>
      </div>
      <div className="pipe-row hot st" style={cssVars({ "--t": "3.2s" })}>
        <span>⚠ тавиур #4 хоосорч байна</span>
        <small>нөхөх</small>
      </div>
      <div className="manifest">
        <div className="pipe-row st" style={cssVars({ "--t": "3.6s" })}>
          <span>мэдэгдэл</span>
          <small className="gold">илгээгдсэн</small>
        </div>
        <ul>
          <li className="st" style={cssVars({ "--t": "3.8s" })}>
            Telegram · эзэн <b className="st" style={cssVars({ "--t": "4.1s" })}>✓</b>
          </li>
          <li className="st" style={cssVars({ "--t": "4s" })}>
            SMS · ээлжийн ажилтан <b className="st" style={cssVars({ "--t": "4.3s" })}>✓</b>
          </li>
          <li className="st" style={cssVars({ "--t": "4.2s" })}>
            бичлэгийн хэсэг хадгалсан <b className="st" style={cssVars({ "--t": "4.5s" })}>✓</b>
          </li>
          <li className="st" style={cssVars({ "--t": "4.4s" })}>
            ажилтны шийдвэр <b className="wip">хүлээгдэж буй</b>
          </li>
        </ul>
      </div>
    </div>
  );
}
