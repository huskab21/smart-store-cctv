"use client";

import { useEffect } from "react";

// Fade .reveal elements in as they scroll into view.
// In screen-by-screen mode the animation replays every time a section is entered.
export default function ScrollReveal() {
  useEffect(() => {
    const snapMode = matchMedia("(min-width: 761px) and (min-height: 620px)");
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("in");
            if (!snapMode.matches) observer.unobserve(entry.target);
          } else if (snapMode.matches) {
            entry.target.classList.remove("in");
          }
        });
      },
      { threshold: 0.15 }
    );
    document.querySelectorAll(".reveal:not([data-own-reveal])").forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, []);

  return null;
}
