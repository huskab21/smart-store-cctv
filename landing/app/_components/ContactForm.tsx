"use client";

import { useActionState } from "react";
import { Show, SignUpButton, useUser } from "@clerk/nextjs";
import { saveJoinRequest, type JoinState } from "./joinAction";

const initialState: JoinState = { ok: false, message: "" };

function Select({ label, name, options }: { label: string; name: string; options: string[] }) {
  return (
    <label>
      {label}
      <select name={name}>
        {options.map((option) => (
          <option key={option}>{option}</option>
        ))}
      </select>
    </label>
  );
}

// Signed out: one button that opens Clerk's sign-up. Signed in: the join form, saved to the Clerk user.
export default function ContactForm() {
  const { user } = useUser();
  const [state, formAction, isPending] = useActionState(saveJoinRequest, initialState);

  if (state.ok) {
    return (
      <div className="form reveal">
        <p className="form-msg" role="status">
          {state.message}
        </p>
      </div>
    );
  }

  return (
    <div className="form reveal">
      <Show when="signed-out">
        <p className="body">Бүртгүүлээд дэлгүүрийнхээ мэдээллийг үлдээгээрэй. Бид холбогдоод очиж суурилуулна.</p>
        <SignUpButton mode="modal">
          <button type="button" className="btn gold big">
            Бидэнтэй нэгдэх →
          </button>
        </SignUpButton>
      </Show>
      <Show when="signed-in">
        <form className="form-fields" action={formAction}>
          <label>
            Нэр
            <input type="text" name="name" required maxLength={80} defaultValue={user?.fullName ?? ""} placeholder="Таны нэр" />
          </label>
          <label>
            Утас
            <input
              type="tel"
              name="phone"
              required
              defaultValue={user?.primaryPhoneNumber?.phoneNumber ?? ""}
              placeholder="9911 2233"
            />
          </label>
          <label>
            Дэлгүүрийн нэр
            <input type="text" name="shop" required maxLength={120} placeholder="жишээ: Нарны хүнс" />
          </label>
          <label>
            Байршил (дүүрэг / аймаг)
            <input type="text" name="place" maxLength={120} placeholder="жишээ: БЗД, 13-р хороо" />
          </label>
          <Select label="Дэлгүүрийн төрөл" name="type" options={["Хүнсний дэлгүүр", "Мини маркет", "Эмийн сан", "Бусад"]} />
          <label>
            Камерын тоо (мэдэхгүй бол хоосон үлдээнэ)
            <input type="number" name="cameras" min="0" max="200" placeholder="жишээ: 8" />
          </label>
          <Select label="DVR-ийн брэнд" name="dvr" options={["Мэдэхгүй", "Hikvision", "Dahua", "Бусад"]} />
          <Select label="Дэлгүүрт компьютер бий юу?" name="hasPc" options={["Мэдэхгүй", "Тийм", "Үгүй"]} />
          <Select label="Юу сонирхож байна" name="interest" options={["Хоёулаа", "Хоосон тавиур", "Хулгай"]} />
          <label>
            Нэмэлт тайлбар
            <textarea name="note" maxLength={1000} rows={3} placeholder="Асуух зүйл, тохиромжтой цаг..." />
          </label>
          <button type="submit" className="btn gold big" disabled={isPending}>
            {isPending ? "Илгээж байна..." : "Бидэнтэй нэгдэх →"}
          </button>
          <p className="form-msg" role="status">
            {state.message}
          </p>
        </form>
      </Show>
    </div>
  );
}
