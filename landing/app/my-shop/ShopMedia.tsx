import { loadShopMedia, type ShopMedia as Media } from "./storage";

const KIND_TEXT = { theft: "Хулгай", suspicious: "Сэжигтэй", normal: "Хэвийн" } as const;
const STATUS_TEXT: Record<string, string> = { ok: "Хангалттай", low: "Дуусч байна", maybe_empty: "Хоосон байж магадгүй", unknown: "Харагдахгүй" };

export default async function ShopMedia({ shop }: { shop: string }) {
  let media: Media | null;
  try {
    media = await loadShopMedia(shop);
  } catch {
    return <p className="muted">Бичлэгүүдийг ачаалж чадсангүй. Хэсэг хугацааны дараа дахин оролдоно уу.</p>;
  }
  if (!media) return <p className="muted">Камерын бичлэг харах хэсэг удахгүй нээгдэнэ.</p>;

  return (
    <>
      <section className="shop-media">
        <h2 className="shop-media-title">Сэжигтэй үйлдлүүд</h2>
        {media.clips.length === 0 ? (
          <p className="muted">Сүүлийн 3 хоногт сэжигтэй үйлдэл бүртгэгдээгүй.</p>
        ) : (
          <ul className="clip-grid">
            {media.clips.map((c) => (
              <li key={c.path} className="clip-card">
                <video src={c.url} controls preload="metadata" playsInline />
                <p>
                  <span className={`clip-kind ${c.kind}`}>{KIND_TEXT[c.kind]}</span> {c.date} {c.time} · камер {c.camera}
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>

      {media.shelf && (
        <section className="shop-media">
          <h2 className="shop-media-title">Тавиурууд</h2>
          {/* Signed Supabase URL that expires in an hour; next/image would need the host in the config. */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={media.shelf.url} alt={`Тавиурын зураг, ${media.shelf.takenAt}`} className="shelf-photo" />
          <p className="muted">Сүүлд шалгасан: {media.shelf.takenAt}</p>
          {media.shelf.shelves.length > 0 && (
            <dl className="shop-info">
              {media.shelf.shelves.map((s, i) => (
                <div key={i} className="shelf-row">
                  <dt>{s.name}</dt>
                  <dd>{STATUS_TEXT[s.status] ?? s.status} · ~{Math.round(s.fill * 100)}%</dd>
                </div>
              ))}
            </dl>
          )}
        </section>
      )}
    </>
  );
}
