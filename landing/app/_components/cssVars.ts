import type { CSSProperties } from "react";

// Helper to pass CSS custom properties (--i, --t, ...) through style
export const cssVars = (vars: Record<`--${string}`, string | number>) =>
  vars as CSSProperties;
