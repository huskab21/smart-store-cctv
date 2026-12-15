# Landing page: Next.js rebuild (2026-12-08)

The static `landing/index.html` was rebuilt as a Next.js (TSX) app in `landing/app/`, with an animated CCTV look and
screen-by-screen scrolling. The in-browser demos (`landing/demo/`, `landing/shelf/`) are unchanged.

## What changed

- **Stack:** Next.js 16 App Router, TypeScript, plain CSS (`app/globals.css`, no Tailwind). Fonts via `next/font`.
- **Look:** dark CCTV palette (black `#0e0f12`, lens yellow `#f5b301`, AI purple `#6c5ce7`, REC red). The idea of
  animated visuals and screen-by-screen scrolling was taken from [algodel.com](https://algodel.com/); no logo, copy
  or code was copied. All copy is ours and stays in Mongolian.
- **11 screens:** Нүүр, Зарчим, Асуудал, Боломж, Яаж ажилладаг, Туршиж үзэх (links to `/demo/` and `/shelf/`),
  Хэнд, Нууцлал, Үнэ, Асуулт, Демо (form).
- **Animations (CSS only):** camera lens with rotating rings, radar sweep, REC badge and detection boxes (`CameraLens`);
  a shield that blocks approaching "threats" (`Shield`); a camera-to-alert flow card whose confidence bar keeps
  re-reading (`InkCard`).
- **Background video:** a dimmed, muted, looping YouTube clip behind every section (`BackgroundVideo`). See the
  open question below.

## Scrolling and the sidebar (`app/_components/Sidebar.tsx`)

On screens at least 761 px wide and 701 px tall:

- **Vertical:** one swipe / wheel gesture moves exactly one screen. The scroll animation is done in JS and CSS
  scroll-snap is switched off while it runs, so the two don't fight.
- **Magic Mouse / trackpad inertia:** events keep arriving for 1-2 s after the finger lifts. A new gesture is detected
  by a 150 ms pause, or by the inertia slowing down and then speeding up again (speed and event size must both rise,
  so Chrome's event coalescing can't fake it). One gesture = one move; a move asked for during an animation is queued.
- **Horizontal:** finger left hides the left sidebar, finger right shows it (also `Shift` + wheel, or the ‹ › button).
  The axis is locked at the start of a gesture and horizontal must dominate 2:1, so a slightly diagonal vertical
  swipe never hides the sidebar. Chrome's two-finger back-swipe is disabled on this page (`overscroll-behavior-x`).
- **Sidebar hidden:** the page returns to the hero and stays there. Links to other sections bring the sidebar back.

Phones and tablets (≤ 900 px) have no sidebar and scroll normally. Short screens (≤ 700 px) use soft snap.

`/?wheel` shows the raw wheel events in a corner, to debug a mouse that doesn't respond.

## Demos keep working

Next.js only serves static files from `public/`, so `landing/scripts/sync-demos.mjs` copies `demo/` and `shelf/` into
`public/` on `npm run dev` and `npm run build` (test files excluded, `public/demo` and `public/shelf` are git-ignored).
`next.config.ts` sets `trailingSlash: true` and rewrites `/demo/` and `/shelf/` to their `index.html`, so their
relative asset paths still resolve. Edits to `demo/` or `shelf/` need a dev-server restart to be picked up.

## Install as an app (2026-12-14)

`/demo/` and `/shelf/` can be installed from Chrome or Edge (Windows, Android): the «Апп болгож суулгах» button
on `/demo/`, or the install icon in the address bar. Parts: `demo/manifest.webmanifest` (name, icons, start page
`/demo/`), `demo/sw.js` (service worker) and `demo/install.js` (registers it, shows the button).

- The worker is served as `/sw.js` (a rewrite in `next.config.ts` to `/demo/sw.js`) so one worker covers both
  pages. It only answers requests for `/demo/`, `/shelf/` and the pinned model files on the CDNs; the landing page
  is left alone.
- The pages' own files are fetched from the network first (a deploy shows up at the next load) and from the cache
  when offline; the MediaPipe runtime and models are versioned, so they come from the cache once seen.
- `sync-demos.mjs` leaves tests, test helpers and `*-fixture.json` out of `public/`.

## Checked

- `npm run lint`, `npm run build`, and the existing `node --test` suite (78 tests) pass.
- Headless Chrome: all 11 screens fit at 1920×1080, 1440×900 and 1366×768; no horizontal overflow on a 390 px phone;
  no JS errors or 404s on `/`, `/demo/` and `/shelf/`; the try-it buttons open the demos.
- Simulated Magic Mouse gestures (long inertia, quick overlapping swipes, diagonal swipes, hide / show).
- **Not checked on a real Magic Mouse in this PR.** Synthetic events can't fully reproduce the device.

## Open questions for review

1. **Background clip.** It is a third-party YouTube video of a real theft in a named store; people's faces are
   visible. Nothing is committed (only the video id), but it conflicts with the spirit of our "no footage, no faces"
   rule. Before the site is shared publicly it should be replaced with our own staged or licensed footage (an `.mp4`
   kept outside git, e.g. on a CDN, also loads faster than YouTube).
2. **Vercel settings.** The project must use Root Directory `landing` and the Next.js framework preset
   (`landing/vercel.json` sets the framework). Please check the preview deployment of this PR.
3. **Form** only shows a thank-you message; it needs a Server Action or a form service.
4. Footer phone and e-mail are placeholders. The privacy section needs a check against the personal data law.
