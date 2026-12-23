// Pure helpers for the storage paths the shop PC writes (services/vision/clips.py, cloud_upload.py).

export type ClipKind = "theft" | "suspicious" | "normal";

export type ClipInfo = { path: string; camera: string; date: string; time: string; kind: ClipKind };

const SHOP_FOLDER = /^[A-Za-z0-9_-]+$/;
const DAY = /^\d{4}-\d{2}-\d{2}$/;
const CLIP_FILE = /^(\d{2})(\d{2})(\d{2})-(theft|suspicious|normal)\.mp4$/;

/** The shop's folder name as cloud_upload.safe() writes it; anything else is refused. */
export function isShopFolder(name: unknown): name is string {
  return typeof name === "string" && SHOP_FOLDER.test(name);
}

/** Day folders (YYYY-MM-DD), newest first; skips `_test` and other folders. */
export function newestDays(names: string[], count: number): string[] {
  return names.filter((n) => DAY.test(n)).sort().reverse().slice(0, count);
}

/** theft-clips/<shop>/ch<N>/<day>/<HHMMSS>-<kind>.mp4 -> its parts, or null for any other file. */
export function parseClip(shop: string, camera: string, day: string, file: string): ClipInfo | null {
  const m = CLIP_FILE.exec(file);
  if (!m) return null;
  return {
    path: `${shop}/${camera}/${day}/${file}`,
    camera: camera.replace(/^ch/, ""),
    date: day,
    time: `${m[1]}:${m[2]}:${m[3]}`,
    kind: m[4] as ClipKind,
  };
}
