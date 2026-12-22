"use client";

import { startTransition, useActionState, useEffect, useState, type FormEvent } from "react";
import { useClerk, useUser } from "@clerk/nextjs";
import LocationPicker, { type LatLng } from "./LocationPicker";
import { saveJoinRequest, type JoinState } from "./joinAction";

const initialState: JoinState = { ok: false, message: "" };
const DRAFT_KEY = "join-draft";

type Draft = Record<string, string>;

const toFormData = (draft: Draft) => {
  const data = new FormData();
  Object.entries(draft).forEach(([key, value]) => data.set(key, value));
  return data;
};

// Fill the form first; a visitor who is not signed in is sent to Clerk's sign-up and the form is sent right after.
export default function ContactForm() {
  const { isSignedIn } = useUser();
  const clerk = useClerk();
  const [state, formAction, isPending] = useActionState(saveJoinRequest, initialState);
  const [location, setLocation] = useState<LatLng | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!isSignedIn) return;
    const saved = sessionStorage.getItem(DRAFT_KEY);
    if (!saved) return;
    sessionStorage.removeItem(DRAFT_KEY);
    startTransition(() => formAction(toFormData(JSON.parse(saved) as Draft)));
  }, [isSignedIn, formAction]);

  // Pull the new firstName into the header right away; Lead feeds the Meta audience of people who sent the form.
  useEffect(() => {
    if (!state.ok) return;
    clerk.user?.reload().catch(() => {});
    window.fbq?.("track", "Lead");
  }, [state.ok, clerk]);

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const draft = Object.fromEntries(new FormData(e.currentTarget)) as Draft;
    if (!location && !draft.address?.trim()) {
      setError("Хаягаа бичих эсвэл газрын зураг дээр байршлаа тэмдэглэнэ үү.");
      return;
    }
    setError("");
    if (location) Object.assign(draft, { lat: String(location.lat), lng: String(location.lng) });
    if (isSignedIn) {
      startTransition(() => formAction(toFormData(draft)));
      return;
    }
    sessionStorage.setItem(DRAFT_KEY, JSON.stringify(draft));
    clerk.openSignUp();
  };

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
    <form className="form reveal" onSubmit={onSubmit}>
      <label>
        Нэр
        <input type="text" name="name" required maxLength={80} placeholder="Таны нэр" />
      </label>
      <label>
        Утас
        <input type="tel" name="phone" required placeholder="9911 2233" />
      </label>
      <label>
        Дэлгүүрийн нэр
        <input type="text" name="shop" required maxLength={120} placeholder="жишээ: Нарны хүнс" />
      </label>
      <label>
        Хаяг (байршлаа тэмдэглэсэн бол заавал биш)
        <input type="text" name="address" maxLength={200} placeholder="жишээ: БЗД, 13-р хороо, 5-р байрны 1 давхар" />
      </label>
      <div className="form-label">
        Байршил
        <LocationPicker value={location} onChange={setLocation} />
      </div>
      <button type="submit" className="btn gold big" disabled={isPending}>
        {isPending ? "Илгээж байна..." : "Бидэнтэй нэгдэх →"}
      </button>
      <p className="form-msg" role="status">
        {error || state.message}
        {!isSignedIn && !error && !state.message && "Илгээхэд бүртгүүлэх цонх нээгдэнэ."}
      </p>
    </form>
  );
}
