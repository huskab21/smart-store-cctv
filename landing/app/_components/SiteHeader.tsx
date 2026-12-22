"use client";

import { useEffect, useRef, useState } from "react";
import { Show, SignInButton, SignOutButton, UserButton, useUser } from "@clerk/nextjs";

const NAV = [
  { id: "problem", label: "Асуудал" },
  { id: "features", label: "Боломж" },
  { id: "how", label: "Яаж ажилладаг" },
  { id: "try", label: "Туршиж үзэх" },
  { id: "who", label: "Хэнд" },
  { id: "privacy", label: "Нууцлал" },
  { id: "pricing", label: "Үнэ" },
  { id: "faq", label: "Асуулт" },
];

export default function SiteHeader() {
  const topRef = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState<string | null>(null);
  const { user } = useUser();

  // Expose the real header height to CSS (snap points depend on it)
  useEffect(() => {
    const el = topRef.current;
    if (!el) return;
    const setTopH = () =>
      document.documentElement.style.setProperty("--top-h", el.offsetHeight + "px");
    setTopH();
    const ro = new ResizeObserver(setTopH);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // Highlight the section currently in view in the menu
  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) setActive(entry.target.id);
        });
      },
      { rootMargin: "-40% 0px -55% 0px" }
    );
    NAV.forEach(({ id }) => {
      const el = document.getElementById(id);
      if (el) observer.observe(el);
    });
    return () => observer.disconnect();
  }, []);

  return (
    <div className="site-top" ref={topRef}>
      <div className="topbar">
        Хүнсний дэлгүүрт зориулсан <b>AI камер</b> · Туршилтын хувилбар
      </div>
      <header className="header">
        <div className="wrap header-in">
          <div className="header-left">
            <a href="#home" className="logo">
              <span className="logo-dot"></span>Смарт<em>Камер</em>
            </a>
            <Show when="signed-in">
              <UserButton>
                <UserButton.MenuItems>
                  <UserButton.Link label="Миний дэлгүүр" labelIcon={<span aria-hidden="true">🏪</span>} href="/my-shop/" />
                </UserButton.MenuItems>
              </UserButton>
            </Show>
            <Show when="signed-out">
              <SignInButton mode="modal">
                <button className="signin-btn">Нэвтрэх</button>
              </SignInButton>
            </Show>
          </div>
          <nav className={`top-nav${open ? " open" : ""}`}>
            {NAV.map(({ id, label }) => (
              <a
                key={id}
                href={`#${id}`}
                className={active === id ? "active" : undefined}
                onClick={() => setOpen(false)}
              >
                {label}
              </a>
            ))}
          </nav>
          {user ? (
            // Signed in: the gold button shows who is signed in and opens «Миний дэлгүүр».
            <div className="header-right">
              <a href="/my-shop/" className="btn solid sm account-btn">
                {user.primaryEmailAddress?.emailAddress ?? user.firstName}
              </a>
              <SignOutButton>
                <button className="btn line sm">Гарах</button>
              </SignOutButton>
            </div>
          ) : (
            <a href="#contact" className="btn solid sm">
              Бидэнтэй нэгдэх <span aria-hidden="true">→</span>
            </a>
          )}
          <button
            className="menu-btn"
            aria-label="Цэс нээх"
            aria-expanded={open}
            onClick={() => setOpen((o) => !o)}
          >
            ☰
          </button>
        </div>
      </header>
    </div>
  );
}
