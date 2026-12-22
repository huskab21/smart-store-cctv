import CameraLens from "./_components/CameraLens";
import ContactForm from "./_components/ContactForm";
import LightStream from "./_components/LightStream";
import BackgroundVideo from "./_components/BackgroundVideo";
import InkCard from "./_components/InkCard";
import ScrollReveal from "./_components/ScrollReveal";
import Sidebar, { type Screen } from "./_components/Sidebar";
import SiteHeader from "./_components/SiteHeader";
import WheelDebug from "./_components/WheelDebug";
import { cssVars } from "./_components/cssVars";

// One entry per screen (scroll-snap section); the left sidebar is built from this
const SCREENS: Screen[] = [
  { id: "home", label: "Нүүр" },
  { id: "problem", label: "Асуудал" },
  { id: "features", label: "Боломж" },
  { id: "how", label: "Яаж ажилладаг" },
  { id: "try", label: "Туршиж үзэх" },
  { id: "pricing", label: "Үнэ" },
  { id: "faq", label: "Асуулт" },
  { id: "contact", label: "Нэгдэх" },
];

const PROBLEMS = [
  ["Хулгай", "тооллого хийхэд л илэрдэг"],
  ["Дууссан бараа", "худалдан авагч өөр дэлгүүр явна"],
  ["Бичлэг", "хэрэг болсны дараа л үздэг"],
];

const STAGES = [
  ["Камерт холбоно", "Дэлгүүрийн бичлэгийн төхөөрөмжид (DVR) жижиг компьютер холбоно. Шинэ камер хэрэггүй, бичлэг дэлгүүртээ үлдэнэ."],
  ["Тавиураа тэмдэглэнэ", "Хянах тавиур, мэдэгдэл авах хүмүүсээ сонгоно."],
  ["Мэдэгдэл авна", "Юм болмогц Telegram-аар зурагтай мэдэгдэл ирнэ."],
];

const DEMOS = [
  {
    href: "/demo/",
    title: "Сэжигтэй үйлдэл",
    tag: "тавиур → халаас · өвөр · уут",
    text: "Тавиураас авсан барааг халаас, өвөр, уутанд хийхийг биеийн хөдөлгөөнөөр таньж, оноо өгнө.",
  },
  {
    href: "/shelf/",
    title: "Хоосон тавиур",
    tag: "дүүрэн зураг ↔ одоо",
    text: "Тавиурыг дүүрэн үеийн зурагтай нь харьцуулж, хоосорсон хэсгийг тэмдэглэнэ.",
  },
];

const PLANS = [
  { title: "Хүнсний дэлгүүр, мини маркет", text: "Хурдан дуусдаг барааны тавиурыг хянаж, хоосрохоос өмнө мэдэгдэнэ.", cta: "Үнийн санал авах" },
  { title: "Эмийн сан", text: "Үнэтэй, жижиг бараа, касс орчмын сэжигтэй үйлдлийг мэдэгдэнэ.", cta: "Үнийн санал авах" },
  { title: "Сүлжээ дэлгүүр", text: "Салбар бүрийн мэдэгдэл нэг Telegram бүлэгт ирнэ.", cta: "Холбогдох" },
];

const FAQ = [
  ["Шинэ камер авах шаардлагатай юу?", "Үгүй. Одоо байгаа камер, бичлэгийн төхөөрөмжид (DVR) холбогдоно. Загвараа хэлбэл тохирох эсэхийг шалгана."],
  ["Бичлэг хаана хадгалагдах вэ?", "Дэлгүүр дээрх компьютерт. Мэдэгдэл үүссэн богино бичлэгийг л 30 хоног хадгална."],
  ["Мэдэгдлийг хэн авах вэ?", "Зөвхөн эзний сонгосон хүмүүс. Хүн бүртгэх, устгахыг эрх бүхий ажилтан л хийнэ."],
  ["Систем алдаж болох уу?", "Болно. Тиймээс систем зөвхөн дохио өгч, шийдвэрийг үргэлж ажилтан гаргана."],
  ["Интернет тасарвал яах вэ?", "Тасарсан үеийн мэдэгдэл дараа нь ирэхгүй. Холболт сэргэмэгц дахин ажиллана."],
  ["Суурилуулахад хэр удах вэ?", "Дэлгүүрийн хэмжээнээс хамаарна. Холбогдохдоо тодорхой хугацааг хэлнэ."],
];

const pad = (n: number) => String(n).padStart(2, "0");

function Rings({ className = "rings" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 1000 1000" aria-hidden="true">
      <circle cx="500" cy="500" r="330" />
      <circle cx="500" cy="500" r="395" />
      <circle cx="500" cy="500" r="470" />
    </svg>
  );
}

function Kicker({ children, dark = false }: { children: React.ReactNode; dark?: boolean }) {
  return (
    <span className={`kicker pill${dark ? " dark" : ""}`}>
      <span className="dot"></span>
      {children}
    </span>
  );
}

function Logo() {
  return (
    <a href="#home" className="logo">
      <span className="logo-dot"></span>Смарт<em>Камер</em>
    </a>
  );
}

export default function Home() {
  return (
    <>
      <SiteHeader />
      <Sidebar screens={SCREENS} />
      <BackgroundVideo />
      <LightStream />

      <main>
        {/* ===== 001 HERO ===== */}
        <section id="home" className="hero screen">
          <CameraLens />
          <div className="wrap hero-in">
            <Kicker>Дэлгүүрээ харж, тавиураа мэддэг камер</Kicker>
            <h1 className="h-xl">
              Дэлгүүрээ
              <br />
              <em>ухаалаг</em> хамгаал.
            </h1>
            <p className="lede">
              Сэжигтэй үйлдэл, ажилтны бүртгэсэн хүн, дуусч буй барааг одоо байгаа камер тань таньж,
              Telegram-аар шууд мэдэгдэнэ. Камер дохио өгнө, шийдвэрийг та гаргана.
            </p>
            <div className="cta">
              <a href="#contact" className="btn solid big">Бидэнтэй нэгдэх</a>
              <a href="#how" className="btn line big">Яаж ажилладаг →</a>
            </div>
          </div>
        </section>

        {/* ===== 003 PROBLEM ===== */}
        <section id="problem" className="section screen">
          <div className="wrap split">
            <div className="reveal">
              <Kicker>Яагаад Смарт Камер</Kicker>
              <h2 className="h-lg">
                Энгийн камер бичдэг. <em className="mute">Харж чаддаггүй.</em>
              </h2>
              <p className="body">
                Ажилтан бүх тавиурыг зэрэг харж чадахгүй. Алдагдал тооллогоор л илэрдэг, хоосон тавиурыг хэн ч
                анзаардаггүй, бичлэгийг үзэх үед аль хэдийн оройтсон байдаг.
              </p>
              <div className="rows">
                {PROBLEMS.map(([title, note]) => (
                  <div className="row" key={title}>
                    <span>{title}</span>
                    <small>{note}</small>
                  </div>
                ))}
                <div className="row own">
                  <span>Смарт Камер</span>
                  <small>тэр дороо мэдэгдэнэ</small>
                </div>
              </div>
            </div>
            <div className="problem-visual reveal" aria-hidden="true">
              <CameraLens small />
            </div>
          </div>
        </section>

        {/* ===== 004 FEATURES ===== */}
        <section id="features" className="section tint screen">
          <div className="wrap">
            <div className="head reveal">
              <Kicker>Гол боломжууд</Kicker>
              <h2 className="h-lg">
                Хүнийг <em>таньж</em>, тавиурыг <em>мэднэ.</em>
              </h2>
              <p className="body">Хоёр гол чадвар, нэг систем. Мэдэгдэл Telegram-аар утсанд тань ирнэ.</p>
            </div>
            <div className="cards">
              <article className="card reveal" style={cssVars({ "--i": 0 })}>
                <span className="mono dim">01 — Хамгаалалт</span>
                <h3>Сэжигтэй үйлдлийг анзаарна.</h3>
                <p>
                  Тавиураас авсан барааг халаас, өвөр, уутанд хийвэл мэдэгдэнэ. Ажилтны бүртгэсэн хүн орж ирэхэд ч
                  мэдэгдэнэ.
                </p>
                <span className="chips">
                  <i>Орц</i>
                  <i>Касс</i>
                  <i>Сэжигтэй үйлдэл</i>
                </span>
                <a href="#how" className="blk-link">Яаж ажилладгийг үзэх →</a>
              </article>
              <article className="card reveal" style={cssVars({ "--i": 1 })}>
                <span className="mono dim">02 — Тавиур</span>
                <h3>Тавиураа хоосруулахгүй.</h3>
                <p>
                  Тавиурын зургийг дүүрэн үеийнхтэй нь харьцуулж, бараа дуусч байвал зурагтай нь мэдэгдэнэ.
                </p>
                <span className="chips">
                  <i>Үлдэгдэл</i>
                  <i>Нөхөлт</i>
                </span>
                <a href="#pricing" className="blk-link">Үнийн санал авах →</a>
              </article>
              <InkCard />
            </div>
          </div>
        </section>

        {/* ===== 005 HOW IT WORKS ===== */}
        <section id="how" className="section screen">
          <div className="wrap split">
            <div className="reveal">
              <Kicker>Яаж ажилладаг</Kicker>
              <h2 className="h-lg">
                Суурилуулалтаас <em>эхний мэдэгдэл</em> хүртэл.
              </h2>
            </div>
            <ol className="stages">
              {STAGES.map(([title, text], i) => (
                <li className="stage reveal" style={cssVars({ "--i": i })} key={title}>
                  <span className="stage-n">{pad(i + 1)}</span>
                  <div>
                    <h3>{title}</h3>
                    <p>{text}</p>
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* ===== 006 TRY IT: links to the in-browser demos served from public/demo and public/shelf ===== */}
        <section id="try" className="section tint screen">
          <div className="wrap">
            <div className="head reveal">
              <Kicker>Туршиж үзэх</Kicker>
              <h2 className="h-lg">
                Утсаараа <em>туршиж</em> үзээрэй.
              </h2>
              <p className="body">Хоёр туршилт хөтөч дээр шууд ажиллана. Бичлэг утаснаас тань гарахгүй.</p>
            </div>
            <div className="cards cards-2">
              {DEMOS.map((demo, i) => (
                <article className="card reveal" style={cssVars({ "--i": i })} key={demo.href}>
                  <span className="mono dim">{pad(i + 1)} — Туршилт</span>
                  <h3>{demo.title}</h3>
                  <code className="tag">{demo.tag}</code>
                  <p>{demo.text}</p>
                  <a href={demo.href} className="btn solid">
                    Туршилт нээх →
                  </a>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* ===== 009 PRICING ===== */}
        <section id="pricing" className="section screen">
          <div className="wrap">
            <div className="head reveal">
              <Kicker>Үнэ</Kicker>
              <h2 className="h-lg">
                Дэлгүүртээ <em>тааруулсан</em> үнэ.
              </h2>
              <p className="body">
                Дэлгүүрийн хэмжээ, камерын тооноос хамаарна. Мэдээллээ үлдээвэл санал илгээнэ.
              </p>
            </div>
            <div className="cards cards-3">
              {PLANS.map((plan, i) => (
                <article className="card reveal" style={cssVars({ "--i": i })} key={plan.title}>
                  <span className="mono dim">{pad(i + 1)}</span>
                  <h3>{plan.title}</h3>
                  <p>{plan.text}</p>
                  <a href="#contact" className="btn line">
                    {plan.cta}
                  </a>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* ===== 010 FAQ ===== */}
        <section id="faq" className="section tint screen">
          <div className="wrap split">
            <div className="reveal">
              <Kicker>Асуулт</Kicker>
              <h2 className="h-lg">
                Асуух зүйл <em>байна уу?</em>
              </h2>
            </div>
            <div className="faq reveal">
              {FAQ.map(([q, a]) => (
                <details key={q}>
                  <summary>{q}</summary>
                  <p>{a}</p>
                </details>
              ))}
            </div>
          </div>
        </section>

        {/* ===== 011 BOOK A DEMO (closing CTA) ===== */}
        <section id="contact" className="closing screen">
          <Rings />
          <div className="wrap split">
            <div className="reveal">
              <Kicker dark>Нэгдэх</Kicker>
              <h2 className="h-lg">
                Дэлгүүрээ <em>харж</em> эхэл.
              </h2>
              <p className="body">
                Мэдээллээ үлдээвэл бид холбогдож, дэлгүүрт тань очиж суурилуулна.
              </p>
            </div>
            <ContactForm />
          </div>
        </section>
      </main>

      {/* ===== FOOTER ===== */}
      <div className="site-end">
        <footer className="footer">
          <div className="wrap footer-grid">
            <div>
              <Logo />
              <p className="muted">Дэлгүүрийн ухаалаг камер.</p>
            </div>
            <div>
              <h4>Бүтээгдэхүүн</h4>
              <a href="#features">Боломж</a>
              <a href="#how">Яаж ажилладаг</a>
              <a href="#pricing">Үнэ</a>
              <a href="#faq">Асуулт</a>
            </div>
            <div>
              <h4>Холбоо барих</h4>
              <a href="tel:+97677010099">+976 7701 0099</a>
              <a href="mailto:info@smartaicctv.mn">info@smartaicctv.mn</a>
              <a href="https://smartcctv.online">smartcctv.online</a>
              <p>Чингисийн өргөн чөлөө 17, Гурван Гол оффис, 3 давхар, Улаанбаатар 14240</p>
            </div>
          </div>
          <div className="wrap copyright">
            © {new Date().getFullYear()} Смарт Камер. Бүх эрх хуулиар хамгаалагдсан.
          </div>
        </footer>
      </div>

      <ScrollReveal />
      <WheelDebug />
    </>
  );
}
