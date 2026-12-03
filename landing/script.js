// Footer-ийн он
document.getElementById("year").textContent = new Date().getFullYear();

// Гар утасны sidebar нээх/хаах
const sidebar = document.getElementById("sidebar");
const menuBtn = document.getElementById("menuBtn");
menuBtn.addEventListener("click", () => sidebar.classList.toggle("open"));
document.querySelectorAll(".side-link").forEach((link) =>
  link.addEventListener("click", () => sidebar.classList.remove("open"))
);

// Sidebar дээр одоо харагдаж буй хэсгийг тодруулах
const links = document.querySelectorAll(".side-link");
const sections = [...links].map((l) => document.querySelector(l.getAttribute("href")));
const observer = new IntersectionObserver(
  (entries) => {
    entries.forEach((entry) => {
      if (entry.isIntersecting) {
        links.forEach((l) =>
          l.classList.toggle("active", l.getAttribute("href") === "#" + entry.target.id)
        );
      }
    });
  },
  { rootMargin: "-40% 0px -55% 0px" }
);
sections.forEach((s) => s && observer.observe(s));

// Форм: одоогоор зөвхөн дэлгэц дээр баталгаа харуулна.
// ТАЙЛБАР: Өгөгдлийг бодитоор хүлээн авахын тулд backend эсвэл Google Forms, Formspree зэрэг үйлчилгээнд холбоно.
document.getElementById("contactForm").addEventListener("submit", (e) => {
  e.preventDefault();
  document.getElementById("formMsg").textContent =
    "Баярлалаа! Бид тантай удахгүй холбогдоно. (Одоогоор туршилтын хувилбар)";
  e.target.reset();
});
