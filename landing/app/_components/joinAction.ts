"use server";

import { auth, clerkClient } from "@clerk/nextjs/server";
import { z } from "zod";

export type JoinState = { ok: boolean; message: string };

const JoinSchema = z.object({
  name: z.string().trim().min(1).max(80),
  phone: z.string().trim().regex(/^[+\d][\d\s-]{6,19}$/),
  shop: z.string().trim().min(1).max(120),
  address: z.string().trim().max(200).optional().default(""),
  lat: z.coerce.number().min(-90).max(90).optional(),
  lng: z.coerce.number().min(-180).max(180).optional(),
}).refine((d) => d.address !== "" || (d.lat !== undefined && d.lng !== undefined));

// The answers go to the signed-in user's privateMetadata.join; the team reads them in the Clerk dashboard.
export async function saveJoinRequest(_prev: JoinState, formData: FormData): Promise<JoinState> {
  const { userId } = await auth();
  if (!userId) return { ok: false, message: "Эхлээд бүртгүүлж нэвтэрнэ үү." };

  const parsed = JoinSchema.safeParse(Object.fromEntries(formData));
  if (!parsed.success) return { ok: false, message: "Нэр, утас, дэлгүүрийн нэрээ бөглөж, хаяг эсвэл байршлаа бөглөнө үү." };

  try {
    const client = await clerkClient();
    // firstName is what the header's user menu shows; sign-up only asks for an email.
    await client.users.updateUser(userId, { firstName: parsed.data.name });
    await client.users.updateUserMetadata(userId, {
      privateMetadata: {
        join: {
          ...parsed.data,
          map: parsed.data.lat === undefined ? "" : `https://www.google.com/maps?q=${parsed.data.lat},${parsed.data.lng}`,
          sentAt: new Date().toISOString(),
        },
      },
    });
  } catch {
    return { ok: false, message: "Илгээж чадсангүй. Дахин оролдоно уу, эсвэл пэйж рүү маань бичээрэй." };
  }
  return { ok: true, message: "Баярлалаа! Бид тантай удахгүй холбогдоно." };
}
