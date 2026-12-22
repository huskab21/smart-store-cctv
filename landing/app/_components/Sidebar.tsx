"use client";

import { useEffect, useRef, useState } from "react";

export type Screen = { id: string; label: string };

const pad = (n: number) => String(n).padStart(2, "0");

// Left sidebar: a link per section, highlights the current one.
// Swiping left / right (or the ‹ › button) hides / shows it.
// While hidden only the hero stays and the page does not scroll.
export default function Sidebar({ screens }: { screens: Screen[] }) {
  const [active, setActive] = useState(0);
  const [hidden, setHidden] = useState(false);
  const hiddenRef = useRef(false);

  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            setActive(screens.findIndex((s) => s.id === entry.target.id));
          }
        });
      },
      { rootMargin: "-45% 0px -50% 0px" }
    );
    screens.forEach(({ id }) => {
      const el = document.getElementById(id);
      if (el) observer.observe(el);
    });
    return () => observer.disconnect();
  }, [screens]);

  // When hidden: go back to the hero and lock the page (CSS: html.sidebar-hidden)
  useEffect(() => {
    hiddenRef.current = hidden;
    document.documentElement.classList.toggle("sidebar-hidden", hidden);
    if (hidden) window.scrollTo({ top: 0, behavior: "smooth" });
  }, [hidden]);

  // When hidden, clicking a link to another section (e.g. "Бидэнтэй нэгдэх") brings the sidebar back
  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      const link = (e.target as Element).closest('a[href^="#"]');
      if (link && link.getAttribute("href") !== "#home" && hiddenRef.current) setHidden(false);
    };
    document.addEventListener("click", onClick, true);
    return () => document.removeEventListener("click", onClick, true);
  }, []);

  // Mouse wheel / trackpad / Magic Mouse:
  //  - vertical: one swipe = one screen (in mandatory-snap mode, where every section fits the viewport)
  //  - horizontal: finger left = hide the sidebar, finger right = show it
  // Each gesture (one finger swipe) is detected separately and its axis is locked once at the start.
  useEffect(() => {
    const pageMode = matchMedia("(min-width: 761px) and (min-height: 701px)");
    const sideMode = matchMedia("(min-width: 901px)");
    const els = screens.map(({ id }) => document.getElementById(id)).filter((el) => el !== null);
    const root = document.documentElement;
    let frame = 0;
    let animating = false;
    let queued = 0; // next move requested while animating (+1 down / -1 up)

    // Gesture state. A move "token" is only granted when the finger swipes again:
    // a pause (150 ms+), or the inertia slowing down and then speeding up again.
    let lastStamp = 0;
    let token = true;
    let sawDecay = false;
    let tokenAt = 0;
    let axis: "x" | "y" | null = null;
    let sumX = 0;
    let sumY = 0;
    let speeds: number[] = [];
    let mags: number[] = [];

    // Stop points: the top of every screen + the very bottom (footer)
    const stops = () => {
      const topH = document.querySelector<HTMLElement>(".site-top")?.offsetHeight ?? 0;
      const tops = els.map((el) => el.offsetTop - topH);
      const max = root.scrollHeight - window.innerHeight;
      return max > tops[tops.length - 1] + 2 ? [...tops, max] : tops;
    };

    const move = (dir: number) => {
      if (hiddenRef.current) return;
      const list = stops();
      let current = 0;
      list.forEach((top, i) => {
        if (Math.abs(top - window.scrollY) < Math.abs(list[current] - window.scrollY)) current = i;
      });
      const target = list[current + dir];
      if (target !== undefined) animateTo(target);
    };

    // Own scroll animation. CSS snap is switched off meanwhile so the two don't fight.
    const animateTo = (target: number) => {
      cancelAnimationFrame(frame);
      animating = true;
      const from = window.scrollY;
      const start = performance.now();
      root.style.scrollSnapType = "none";
      const step = (now: number) => {
        const p = Math.min((now - start) / 600, 1);
        const ease = 1 - Math.pow(1 - p, 3);
        window.scrollTo({ top: from + (target - from) * ease, behavior: "instant" });
        if (p < 1) {
          frame = requestAnimationFrame(step);
          return;
        }
        root.style.scrollSnapType = "";
        animating = false;
        if (queued) {
          const dir = queued;
          queued = 0;
          move(dir);
        }
      };
      frame = requestAnimationFrame(step);
    };

    const avg = (a: number[]) => a.reduce((s, v) => s + v, 0) / a.length;

    const onWheel = (e: WheelEvent) => {
      if (e.ctrlKey) return;
      const scale = e.deltaMode === 1 ? 40 : 1;
      const dx = e.deltaX * scale;
      const dy = e.deltaY * scale;

      // Speed = distance / time. Under load Chrome coalesces several events into one, so compare
      // speeds rather than sizes (a coalesced event must not look like a new swipe).
      const gap = e.timeStamp - lastStamp;
      lastStamp = e.timeStamp;
      if (gap > 150) {
        tokenAt = e.timeStamp;
        speeds = [];
        mags = [];
        token = true;
        sawDecay = false;
        axis = null;
        sumX = 0;
        sumY = 0;
      }
      const mag = Math.abs(dx) + Math.abs(dy);
      speeds.push((mag / Math.max(gap > 150 ? 16 : gap, 8)) * 16);
      mags.push(mag);
      if (speeds.length > 30) {
        speeds.shift();
        mags.shift();
      }

      // Inertia slows down, then speeds up again = the finger swiped again = new token.
      // Both speed and size must rise: uneven event timing only inflates the speed and
      // Chrome's event coalescing only inflates the size, so neither alone fakes a new swipe.
      if (speeds.length >= 8) {
        const recent = avg(speeds.slice(-4));
        const before = avg(speeds.slice(0, -4));
        const magRising = avg(mags.slice(-4)) > avg(mags.slice(0, -4)) * 1.25;
        if (recent < before * 0.85) sawDecay = true;
        else if (sawDecay && recent > before * 1.25 && magRising && recent > 3 && e.timeStamp - tokenAt > 250) {
          token = true;
          tokenAt = e.timeStamp;
          sawDecay = false;
          axis = null;
          sumX = 0;
          sumY = 0;
        }
      }
      sumX += dx;
      sumY += dy;

      // Lock the axis after the first ~16 px; horizontal must dominate 2:1
      if (!axis) {
        if (Math.abs(sumX) + Math.abs(sumY) < 16) {
          if (hiddenRef.current || pageMode.matches || (sideMode.matches && Math.abs(dx) > Math.abs(dy))) e.preventDefault();
          return;
        }
        axis = sideMode.matches && Math.abs(sumX) > Math.abs(sumY) * 2 ? "x" : "y";
      }

      if (axis === "x") {
        e.preventDefault();
        if (!token || Math.abs(sumX) < 40) return;
        token = false;
        // With macOS "natural scrolling" on (the default), finger left = deltaX > 0.
        // Safari reports the setting; Chrome does not, so assume the default.
        const inverted =
          (e as WheelEvent & { webkitDirectionInvertedFromDevice?: boolean }).webkitDirectionInvertedFromDevice ?? true;
        const fingerLeft = inverted ? sumX > 0 : sumX < 0;
        if (fingerLeft !== hiddenRef.current) {
          // Cancel any running / queued move (nothing scrolls while hidden)
          queued = 0;
          cancelAnimationFrame(frame);
          animating = false;
          root.style.scrollSnapType = "";
          setHidden(fingerLeft);
        }
        return;
      }

      // While the sidebar is hidden the page does not scroll: the hero stays
      if (hiddenRef.current) {
        e.preventDefault();
        return;
      }
      if (!pageMode.matches) return;

      // If the first event of a gesture is not cancelled Chrome makes the rest uncancelable, so cancel them all
      e.preventDefault();
      if (!token || Math.abs(sumY) < 20) return;
      token = false;
      const dir = Math.sign(sumY);
      if (animating) queued = dir;
      else move(dir);
    };

    window.addEventListener("wheel", onWheel, { passive: false });
    return () => {
      window.removeEventListener("wheel", onWheel);
      cancelAnimationFrame(frame);
      root.style.scrollSnapType = "";
    };
  }, [screens]);

  return (
    <>
      <aside className="sidebar" inert={hidden}>
        <p className="sidebar-title">Агуулга</p>
        <nav aria-label="Хэсгүүд">
          <ol>
            {screens.map((s, i) => (
              <li key={s.id}>
                <a href={`#${s.id}`} className={`side-link${i === active ? " active" : ""}`}>
                  <span className="side-n">{pad(i + 1)}</span>
                  {s.label}
                </a>
              </li>
            ))}
          </ol>
        </nav>
        <div className="sidebar-foot">
          <span className="side-hint">← → гүйлгэж цэсийг нуух</span>
          <span className="side-count">
            {pad(active + 1)} / {pad(screens.length)}
          </span>
          <span className="side-progress" aria-hidden="true">
            <i style={{ width: `${((active + 1) / screens.length) * 100}%` }}></i>
          </span>
        </div>
      </aside>
      <button
        className="side-toggle"
        onClick={() => setHidden((h) => !h)}
        aria-label={hidden ? "Цэс гаргах" : "Цэс нуух"}
        aria-expanded={!hidden}
      >
        {hidden ? "›" : "‹"}
      </button>
    </>
  );
}
