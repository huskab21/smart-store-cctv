"use client";

import { useState, type FormEvent } from "react";

// Form: for now it only shows a confirmation on screen.
// TODO: to actually receive submissions, wire this to a Server Action or a service such as Google Forms / Formspree.
export default function ContactForm() {
  const [msg, setMsg] = useState("");

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setMsg("Баярлалаа! Бид тантай удахгүй холбогдоно. (Одоогоор туршилтын хувилбар)");
    e.currentTarget.reset();
  };

  return (
    <form className="form reveal" onSubmit={onSubmit}>
      <label>
        Нэр
        <input type="text" name="name" required placeholder="Таны нэр" />
      </label>
      <label>
        Утас
        <input type="tel" name="phone" required placeholder="9911 2233" />
      </label>
      <label>
        Дэлгүүрийн төрөл
        <select name="type">
          <option>Хүнсний дэлгүүр</option>
          <option>Мини маркет</option>
          <option>Эмийн сан</option>
          <option>Бусад</option>
        </select>
      </label>
      <label>
        Камерын тоо (мэдэхгүй бол хоосон үлдээнэ)
        <input type="number" name="cameras" min="0" placeholder="жишээ: 8" />
      </label>
      <button type="submit" className="btn gold big">
        Демо захиалах →
      </button>
      <p className="form-msg" role="status">
        {msg}
      </p>
    </form>
  );
}
