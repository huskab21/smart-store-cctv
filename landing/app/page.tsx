import CameraLens from "./_components/CameraLens";
import ContactForm from "./_components/ContactForm";
import BackgroundVideo from "./_components/BackgroundVideo";
import InkCard from "./_components/InkCard";
import ScrollReveal from "./_components/ScrollReveal";
import Sidebar, { type Screen } from "./_components/Sidebar";
import Shield from "./_components/Shield";
import SiteHeader from "./_components/SiteHeader";
import WheelDebug from "./_components/WheelDebug";
import { cssVars } from "./_components/cssVars";

// One entry per screen (scroll-snap section); the left sidebar is built from this
const SCREENS: Screen[] = [
  { id: "home", label: "Нүүр" },
  { id: "say", label: "Зарчим" },
  { id: "problem", label: "Асуудал" },
  { id: "features", label: "Боломж" },
  { id: "how", label: "Яаж ажилладаг" },
  { id: "try", label: "Туршиж үзэх" },
  { id: "who", label: "Хэнд" },
  { id: "privacy", label: "Нууцлал" },
  { id: "pricing", label: "Үнэ" },
  { id: "faq", label: "Асуулт" },
  { id: "contact", label: "Нэгдэх" },
];

const PROBLEMS = [
  ["Хулгай", "тооллогын үед л илэрдэг"],
  ["Дууссан бараа", "худалдан авагч өөр дэлгүүр рүү"],
  ["Хоцорсон мэдээлэл", "бичлэгийг дараа нь үздэг"],
];

const STAGES = [
  ["Камер суурилуулна", "Орц, касс, гол тавиурууд дээр камер байрлуулна. Одоо байгаа камертай холбож болно*."],
  ["Дэлгүүрт тохируулна", "Тавиур, бүс нутгийг тэмдэглэж, мэдэгдэл хүлээн авах хүмүүсийг сонгоно."],
  ["Мэдэгдэл авна", "Юм болоход утсандаа мэдэгдэл аваад хяналтын самбараас шалгана."],
  ["Хүн шийднэ", "Систем зөвхөн дохио өгнө. Арга хэмжээ авах шийдвэрийг үргэлж ажилтан гаргана."],
];

const AUDIENCES = [
  ["Хүнсний дэлгүүр, мини маркет", "тавиур #4 → үлдэгдэл 18%", "Хурдан эргэлттэй барааны тавиурыг хянаж, дуусахаас өмнө нөхнө."],
  ["Эмийн сан", "касс · тэмдэглэсэн хүн", "Үнэтэй, жижиг барааг хамгаалж, касс орчмын сэжигтэй үйлдлийг мэдэгдэнэ."],
  ["Сүлжээ дэлгүүр", "5 салбар → 1 самбар", "Олон салбарын мэдэгдэл, тайланг нэг хяналтын самбараас харна."],
];

const DEMOS = [
  {
    href: "/demo/",
    title: "Сэжигтэй үйлдэл",
    tag: "тавиур → халаас · өвөр · уут",
    text: "Бараа аваад халаас, өвөр эсвэл уутанд хийхийг биеийн цэгээр таньж, оноо өгнө.",
  },
  {
    href: "/shelf/",
    title: "Хоосон тавиур",
    tag: "дүүрэн зураг ↔ одоо",
    text: "Тавиурыг дүүрэн үеийн зурагтай нь харьцуулж, хоосорсон давхрыг тэмдэглэнэ.",
  },
];

const PRIVACY = [
  ["Тодорхой тэмдэг", "Дэлгүүрт \"камераар хяналт хийдэг\" тэмдэг заавал байрлуулна."],
  ["Эрхийн хяналт", "Өгөгдлийг хэн харах эрхтэйг эзэн тогтооно. Тэмдэглэгээг зөвхөн эрх бүхий хүн нэмж, устгана."],
  ["Хадгалах хугацаа", "Бүх бичлэгийг биш, зөвхөн мэдэгдэл үүссэн хэсгийг тохируулсан хугацаагаар хадгална."],
  ["Алдааг засна", "Буруу таниулсан тохиолдолд засах боломжтой. Шийдвэрийг үргэлж хүн гаргана."],
];

const PLANS = [
  { tag: "Жижиг", title: "Жижиг дэлгүүр", text: "1 цэгийн дэлгүүр, цөөн камер.", cta: "Үнийн санал авах" },
  { tag: "Дунд · Түгээмэл", title: "Дунд дэлгүүр", text: "Олон тавиур, касс, орцын хяналт.", cta: "Үнийн санал авах", featured: true },
  { tag: "Сүлжээ", title: "Сүлжээ дэлгүүр", text: "Олон салбарын нэгдсэн хяналт.", cta: "Холбогдох" },
];

const FAQ = [
  ["Суурилуулахад хэр хугацаа орох вэ?", "Дэлгүүрийн хэмжээнээс хамаарна. Холбогдохдоо тодорхой хугацааг хэлнэ."],
  ["Интернет тасарвал яах вэ?", "Холболт сэргээгдэхэд мэдэгдэл дамжина. Нарийн тохиргоог демо дээр тайлбарлана."],
  ["Одоо байгаа камертай нийцэх үү?", "Камерын төрлөөс хамаарна. Загвараа хэлбэл шалгаж хариулна."],
  ["Систем алдаж болох уу?", "Болно. Тиймээс систем зөвхөн дохио өгч, шийдвэрийг үргэлж ажилтан гаргадаг."],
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
              Сэжигтэй үйлдэл, өмнө тэмдэглэсэн хүн дэлгүүрт орсон, тавиур дээрх бараа дуусч байгааг
              камер таньж, ажилтан болон эзэнд шууд мэдэгдэнэ.
            </p>
            <div className="cta">
              <a href="#contact" className="btn solid big">Бидэнтэй нэгдэх</a>
              <a href="#how" className="btn line big">Яаж ажилладаг →</a>
            </div>
          </div>
        </section>

        {/* ===== 002 DARK BAND ===== */}
        <section id="say" className="say screen">
          <div className="say-glow" aria-hidden="true"></div>
          <div className="wrap reveal">
            <h2 className="h-lg">
              Камер дохио өгнө.
              <br />
              <em>Шийдвэрийг та гаргана.</em>
            </h2>
            <p className="say-sub">Telegram / SMS мэдэгдэл, тавиурын төлөв, хэрэгтэй бичлэг — бүгд нэг дор.</p>
          </div>
          <Shield />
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
                Ажилтан бүх тавиурыг нэг дор харж чаддаггүй. Алдагдлыг тооллого хийх үед л мэддэг, тавиур
                хоосорсныг хэн ч анзаардаггүй, бичлэгийг эргэж үзэхэд хэтэрхий оройтсон байдаг.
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
                  <small>секундын дотор мэдэгдэнэ</small>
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
              <p className="body">Хоёр гол чадвар, нэг систем. Аль аль нь мэдэгдлээр таны утсанд ирнэ.</p>
            </div>
            <div className="cards">
              <article className="card reveal" style={cssVars({ "--i": 0 })}>
                <span className="mono dim">01 — Хамгаалалт</span>
                <h3>Тэмдэглэсэн хүнийг таних.</h3>
                <p>
                  Өмнө хулгай хийсэн гэж ажилтны баталсан хүн дэлгүүрт орвол ажилтанд &quot;анхаарах&quot; дохио
                  очно. Систем хэнийг ч автоматаар буруутгахгүй.
                </p>
                <span className="chips">
                  <i>Орц</i>
                  <i>Касс</i>
                  <i>Сэжигтэй үйлдэл</i>
                  <i>Хүн баталгаажуулна</i>
                </span>
                <a href="#how" className="blk-link">Яаж ажилладгийг үзэх →</a>
              </article>
              <article className="card reveal" style={cssVars({ "--i": 1 })}>
                <span className="mono dim">02 — Тавиур</span>
                <h3>Тавиураа хоосруулахгүй.</h3>
                <p>
                  Тавиур хоосорч, бараа дуусч байгааг илрүүлээд нөхөх хэрэгтэйг мэдэгдэнэ. Өдөр бүрийн тайлан,
                  мэдэгдлийн түүхийг хяналтын самбараас харна.
                </p>
                <span className="chips">
                  <i>Үлдэгдэл</i>
                  <i>Нөхөлт</i>
                  <i>Тайлан</i>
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
              <p className="body">Хоёр туршилт хөтөч дээр шууд ажиллана. Зураг, бичлэг утаснаас гарахгүй.</p>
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

        {/* ===== 007 WHO IT IS FOR ===== */}
        <section id="who" className="section screen">
          <div className="wrap">
            <div className="head reveal">
              <Kicker>Хэнд тохиромжтой</Kicker>
              <h2 className="h-lg">
                Тавиур бүр <em>тоологддог</em> газар.
              </h2>
            </div>
            <div className="cards cards-3">
              {AUDIENCES.map(([title, tag, text], i) => (
                <article className="card reveal" style={cssVars({ "--i": i })} key={title}>
                  <span className="mono dim">{pad(i + 1)}</span>
                  <h3>{title}</h3>
                  <code className="tag">{tag}</code>
                  <p>{text}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* ===== 008 PRIVACY ===== */}
        <section id="privacy" className="section tint screen">
          <div className="wrap">
            <div className="head reveal">
              <Kicker>Нууцлал</Kicker>
              <h2 className="h-lg">
                Ил тод. <em>Хариуцлагатай.</em>
              </h2>
              <p className="body">Систем хэнийг ч буруутгахгүй — зөвхөн анхааруулна.</p>
            </div>
            <div className="grid-4">
              {PRIVACY.map(([title, text], i) => (
                <div className="mini reveal" style={cssVars({ "--i": i })} key={title}>
                  <h3>{title}</h3>
                  <p>{text}</p>
                </div>
              ))}
            </div>
            {/* TODO: check personal data protection law requirements with a lawyer and spell them out here. */}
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
                Дэлгүүрийн хэмжээ, камерын тооноос хамаарна. Та мэдээллээ үлдээвэл санал илгээнэ.
              </p>
            </div>
            <div className="cards cards-3">
              {PLANS.map((plan, i) => (
                <article
                  className={`card reveal${plan.featured ? " featured" : ""}`}
                  style={cssVars({ "--i": i })}
                  key={plan.title}
                >
                  <span className={`mono ${plan.featured ? "gold" : "dim"}`}>{plan.tag}</span>
                  <h3>{plan.title}</h3>
                  <p>{plan.text}</p>
                  <a href="#contact" className={`btn ${plan.featured ? "solid" : "line"}`}>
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
              <Kicker>Түгээмэл асуулт</Kicker>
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
              <Kicker dark>Энгийн камер хангалтгүй</Kicker>
              <h2 className="h-lg">
                Дэлгүүрээ <em>харж</em> эхэл.
              </h2>
              <p className="body">
                Бүртгүүлээд дэлгүүрийнхээ мэдээллийг үлдээвэл бид тантай холбогдож, очиж суурилуулна.
              </p>
            </div>
            <ContactForm />
          </div>
        </section>
      </main>

      {/* ===== FOOTER ===== */}
      <div className="site-end">
        <div className="banner">
          <div className="wrap banner-in">
            <p>
              Дэлгүүрийн ухаалаг камер — <em>харж, мэдэж, мэдэгдэнэ.</em>
            </p>
            <a href="#contact" className="btn solid">Бидэнтэй нэгдэх →</a>
          </div>
        </div>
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
            </div>
            <div>
              <h4>Холбоо барих</h4>
              <a href="tel:+97677010099">+976 7701 0099</a>
              <a href="mailto:info@smartaicctv.mn">info@smartaicctv.mn</a>
              <a href="https://smartcctv.online">smartcctv.online</a>
              <p>Чингисийн өргөн чөлөө 17, Гурван Гол оффис, 3 давхар, Улаанбаатар 14240</p>
            </div>
            <div>
              <h4>Хууль эрх зүй</h4>
              <a href="#privacy">Нууцлалын бодлого</a>
              <a href="#">Үйлчилгээний нөхцөл</a>
              <a href="#faq">Түгээмэл асуулт</a>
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
