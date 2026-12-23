import type { Metadata } from "next";
import { auth, currentUser } from "@clerk/nextjs/server";
import Link from "next/link";
import { z } from "zod";
import { isShopFolder } from "./paths";
import ShopMedia from "./ShopMedia";

export const metadata: Metadata = { title: "Миний дэлгүүр | Смарт Камер" };

// What joinAction.ts saved; partial because older entries had other fields.
const SavedJoin = z
  .object({
    name: z.string(),
    phone: z.string(),
    shop: z.string(),
    address: z.string(),
    map: z.string(),
    sentAt: z.string(),
  })
  .partial();

export default async function MyShopPage() {
  const { userId, redirectToSignIn } = await auth();
  if (!userId) return redirectToSignIn();

  const user = await currentUser();
  const parsed = SavedJoin.safeParse(user?.privateMetadata?.join);
  const join = parsed.success ? parsed.data : null;
  // Set by the team in Clerk once the shop PC uploads: the folder name of supabase.txt line 3.
  const storageShop = user?.privateMetadata?.storageShop;

  return (
    <main className="wrap my-shop">
      <Link href="/" className="back-link">← Нүүр хуудас</Link>
      <h1 className="h-lg">Миний дэлгүүр</h1>
      {join?.shop ? (
        <>
          <dl className="shop-info">
            <dt>Дэлгүүр</dt><dd>{join.shop}</dd>
            <dt>Нэр</dt><dd>{join.name}</dd>
            <dt>Утас</dt><dd>{join.phone}</dd>
            {join.address && (<><dt>Хаяг</dt><dd>{join.address}</dd></>)}
            {join.map && (<><dt>Байршил</dt><dd><a href={join.map} target="_blank" rel="noreferrer">Газрын зураг дээр харах</a></dd></>)}
            {join.sentAt && (<><dt>Илгээсэн</dt><dd>{new Date(join.sentAt).toLocaleDateString("mn-MN")}</dd></>)}
          </dl>
          <p className="muted">Бид тантай холбогдож камерыг тохируулна. Мэдээллээ өөрчлөх бол маягтыг дахин илгээнэ үү.</p>
          <Link href="/#contact" className="btn sm">Мэдээлэл засах</Link>
          {isShopFolder(storageShop) && <ShopMedia shop={storageShop} />}
        </>
      ) : (
        <>
          <p className="muted">Та дэлгүүрийнхээ мэдээллийг хараахан илгээгээгүй байна.</p>
          <Link href="/#contact" className="btn solid sm">Дэлгүүрээ бүртгүүлэх →</Link>
        </>
      )}
    </main>
  );
}
