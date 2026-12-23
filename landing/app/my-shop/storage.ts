import { z } from "zod";
import { newestDays, parseClip, type ClipInfo } from "./paths";

// Supabase Storage REST with the server's secret key: the page lists only the signed-in owner's folder.
const CLIP_BUCKET = "theft-clips";
const SHELF_BUCKET = "shelf-snapshots";
const CLIP_DAYS = 3;
const MAX_CLIPS = 24;
const LINK_SECONDS = 60 * 60;

const Listed = z.array(z.object({ name: z.string() }));
const Signed = z.array(z.object({ path: z.string().nullable(), signedURL: z.string().nullable() }));
const ShelfMeta = z.object({
  taken_at: z.string().optional(),
  shelves: z.array(z.object({ name: z.string(), status: z.string(), fill: z.number() })).default([]),
});

export type Clip = ClipInfo & { url: string };
export type ShelfReading = z.infer<typeof ShelfMeta>["shelves"][number];
export type ShelfSnapshot = { url: string; takenAt: string; shelves: ShelfReading[] };
export type ShopMedia = { clips: Clip[]; shelf: ShelfSnapshot | null };

function config() {
  const url = process.env.SUPABASE_URL?.replace(/\/$/, "");
  const key = process.env.SUPABASE_SECRET_KEY;
  return url && key ? { url, key } : null;
}

type Config = NonNullable<ReturnType<typeof config>>;

async function call(cfg: Config, path: string, body?: object): Promise<unknown> {
  const res = await fetch(`${cfg.url}/storage/v1${path}`, {
    method: body ? "POST" : "GET",
    headers: { apikey: cfg.key, Authorization: `Bearer ${cfg.key}`, "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
    cache: "no-store",
  });
  if (res.status === 400 || res.status === 404) return null; // bucket or file not there yet
  if (!res.ok) throw new Error(`storage ${path}: ${res.status}`);
  return res.json();
}

async function list(cfg: Config, bucket: string, prefix: string): Promise<string[]> {
  const data = await call(cfg, `/object/list/${bucket}`, { prefix, limit: 1000, sortBy: { column: "name", order: "desc" } });
  const parsed = Listed.safeParse(data);
  return parsed.success ? parsed.data.map((o) => o.name) : [];
}

async function sign(cfg: Config, bucket: string, paths: string[]): Promise<Map<string, string>> {
  if (paths.length === 0) return new Map();
  const parsed = Signed.safeParse(await call(cfg, `/object/sign/${bucket}`, { expiresIn: LINK_SECONDS, paths }));
  if (!parsed.success) return new Map();
  return new Map(parsed.data.flatMap((s) => (s.path && s.signedURL ? [[s.path, `${cfg.url}/storage/v1${s.signedURL}`]] : [])));
}

async function loadClips(cfg: Config, shop: string): Promise<Clip[]> {
  const cameras = (await list(cfg, CLIP_BUCKET, `${shop}/`)).filter((n) => /^ch\w+$/.test(n));
  const perDay = await Promise.all(
    cameras.map(async (cam) => {
      const days = newestDays(await list(cfg, CLIP_BUCKET, `${shop}/${cam}/`), CLIP_DAYS);
      const files = await Promise.all(days.map(async (day) =>
        (await list(cfg, CLIP_BUCKET, `${shop}/${cam}/${day}/`)).map((f) => parseClip(shop, cam, day, f))));
      return files.flat();
    }),
  );
  const clips = perDay.flat()
    .filter((c): c is ClipInfo => c !== null && c.kind !== "normal") // "normal" clips are for training only
    .sort((a, b) => `${b.date} ${b.time}`.localeCompare(`${a.date} ${a.time}`))
    .slice(0, MAX_CLIPS);
  const urls = await sign(cfg, CLIP_BUCKET, clips.map((c) => c.path));
  return clips.flatMap((c) => (urls.has(c.path) ? [{ ...c, url: urls.get(c.path)! }] : []));
}

async function loadShelf(cfg: Config, shop: string): Promise<ShelfSnapshot | null> {
  const [day] = newestDays(await list(cfg, SHELF_BUCKET, `${shop}/`), 1);
  if (!day) return null;
  const jpg = (await list(cfg, SHELF_BUCKET, `${shop}/${day}/`)).find((n) => n.endsWith(".jpg"));
  if (!jpg) return null;
  const base = `${shop}/${day}/${jpg.slice(0, -4)}`;
  const meta = ShelfMeta.safeParse(await call(cfg, `/object/authenticated/${SHELF_BUCKET}/${base}.json`));
  const urls = await sign(cfg, SHELF_BUCKET, [`${base}.jpg`]);
  const url = urls.get(`${base}.jpg`);
  if (!url) return null;
  const time = jpg.replace(/^(\d{2})(\d{2})(\d{2}).*/, "$1:$2:$3");
  return { url, takenAt: `${day} ${time}`, shelves: meta.success ? meta.data.shelves : [] };
}

/** null when the site has no Supabase key yet; throws when Supabase answers with an error. */
export async function loadShopMedia(shop: string): Promise<ShopMedia | null> {
  const cfg = config();
  if (!cfg) return null;
  const [clips, shelf] = await Promise.all([loadClips(cfg, shop), loadShelf(cfg, shop)]);
  return { clips, shelf };
}
