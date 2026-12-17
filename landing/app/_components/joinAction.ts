"use server";

import { auth, clerkClient } from "@clerk/nextjs/server";
import { z } from "zod";

export type JoinState = { ok: boolean; message: string };

const optional = (max: number) => z.string().trim().max(max).optional().default("");

const JoinSchema = z.object({
  name: z.string().trim().min(1).max(80),
  phone: z.string().trim().regex(/^[+\d][\d\s-]{6,19}$/),
  shop: z.string().trim().min(1).max(120),
  place: optional(120),
  type: z.enum(["Хүнсний дэлгүүр", "Мини маркет", "Эмийн сан", "Бусад"]),
  cameras: z.union([z.literal(""), z.coerce.number().int().min(0).max(200)]).optional().default(""),
  dvr: z.enum(["Hikvision", "Dahua", "Бусад", "Мэдэхгүй"]),
  hasPc: z.enum(["Тийм", "Үгүй", "Мэдэхгүй"]),
  interest: z.enum(["Хоосон тавиур", "Хулгай", "Хоёулаа"]),
  note: optional(1000),
});

// The answers go to the signed-in user's privateMetadata.join; the team reads them in the Clerk dashboard.
export async function saveJoinRequest(_prev: JoinState, formData: FormData): Promise<JoinState> {
  const { userId } = await auth();
  if (!userId) return { ok: false, message: "Эхлээд бүртгүүлж нэвтэрнэ үү." };

  const parsed = JoinSchema.safeParse(Object.fromEntries(formData));
  if (!parsed.success) return { ok: false, message: "Нэр, утас, дэлгүүрийн нэрээ зөв бөглөнө үү." };

  try {
    const client = await clerkClient();
    await client.users.updateUserMetadata(userId, {
      privateMetadata: { join: { ...parsed.data, sentAt: new Date().toISOString() } },
    });
  } catch {
    return { ok: false, message: "Илгээж чадсангүй. Дахин оролдоно уу, эсвэл пэйж рүү маань бичээрэй." };
  }
  return { ok: true, message: "Баярлалаа! Бид тантай удахгүй холбогдоно." };
}
