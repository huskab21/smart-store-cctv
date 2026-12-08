"use client";

import { useEffect, useState } from "react";

// Debug aid: open /?wheel to see the raw wheel events coming from the mouse / trackpad.
// Renders nothing otherwise.
export default function WheelDebug() {
  const [on, setOn] = useState(false);
  const [info, setInfo] = useState("хулгана дээр хуруугаа гулсуулна уу");

  useEffect(() => {
    if (!new URLSearchParams(location.search).has("wheel")) return;
    // Turned on once from the URL
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setOn(true);
    let sumX = 0;
    let sumY = 0;
    let timer: ReturnType<typeof setTimeout>;
    const onWheel = (e: WheelEvent) => {
      sumX += e.deltaX;
      sumY += e.deltaY;
      const inv = (e as WheelEvent & { webkitDirectionInvertedFromDevice?: boolean }).webkitDirectionInvertedFromDevice;
      setInfo(
        `deltaX ${e.deltaX.toFixed(1)} · deltaY ${e.deltaY.toFixed(1)} · mode ${e.deltaMode}\n` +
          `нийт X ${Math.round(sumX)} · нийт Y ${Math.round(sumY)} · cancelable ${e.cancelable} · inverted ${inv ?? "?"}`
      );
      clearTimeout(timer);
      timer = setTimeout(() => {
        sumX = 0;
        sumY = 0;
      }, 400);
    };
    window.addEventListener("wheel", onWheel, { passive: true, capture: true });
    return () => window.removeEventListener("wheel", onWheel, { capture: true });
  }, []);

  if (!on) return null;
  return <pre className="wheel-debug">{info}</pre>;
}
