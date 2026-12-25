"""Хяналтын дэлгэц: what the theft watch sees on every camera, on one screen.

Each tile is the camera's picture from multi_cam.py (live/ch<N>.raw, every camera frame): people boxed green «Хэвийн»
or red «Сэжигтэй» with their score; the painted shelf zone is not drawn. A theft (multi_cam.py's threshold.txt, default
10 points) names the tile «сэжигтэй» for a minute (owner, 2026-12-19: no red frame, not the word theft) and goes to the list on the right with the camera and time
and the camera's picture of that moment (owner, 2026-12-22: instead of the red popup; click it to enlarge); hiding
signs under that and shelf parts that changed (shelf_change.py) are listed in orange.
Under each theft the owner presses «Зөв» or «Буруу дохио» (verdicts.py); the top of the list shows how many were right.
A camera with no new picture for STOPPED_S gets a line in the list when it stops and when it is back.
Click a tile to enlarge it, click again (or Esc) for all cameras. F11 full screen, Q quits.
The bar under the picture rewinds recorder.py's buffer: «Зогсоох» (or Space) freezes the picture, the arrows step
back and forth; the bar shows the camera's clock of that moment, the time to give mark.py for a missed theft.

It reads those pictures and the logs only: no stream is opened and no model runs, so it adds little load.
"""

import ctypes
import json
import struct
import time
import tkinter as tk
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageTk

import faces
import mark
import verdicts
from box_log import BoxReader
from labels import draw_people
from live_picture import LiveReader
from multi_cam import APP, LIVE, LOGS, SUSPECTS, alerts_off, read_channels

STALE_S = 20  # no new picture this long: the camera is not being watched (stream down, detector restarting)
STOPPED_S = 60  # ... and this long gets a line in the list: a restart (10 s + loading the model) is no news
THEFT_HOLD_S = 60  # a tile stays «сэжигтэй» this long after a theft
MAX_EVENTS = 40
NO_FACE = "Тод царай олдсонгүй"
FACE_MAX_H = 260  # a suspect's picture in the list: a whole person is tall
SNAP_WAIT_MS = 500  # the log line is written just before the person's box turns red in the live picture
BAR_H = 54  # the rewind bar under the picture
BG, PANEL, RED, ORANGE, GREY = "#0b0b0b", "#161616", "#dc2626", "#f59e0b", "#9ca3af"
FONT = next((f for f in ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf") if Path(f).exists()), None)
VERDICTS = APP / "verdicts.csv"
SIGN_TEXT = {"suspicious": "нуусан", "model": "AI: нуух хөдөлгөөн"}


def monitors() -> list[tuple[int, int, int, int, bool]]:
    out = []
    proc = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_long * 4), ctypes.c_double)

    def cb(h, dc, r, d):
        x0, y0, x1, y1 = r.contents
        out.append((x0, y0, x1 - x0, y1 - y0, x0 == 0 and y0 == 0))
        return 1

    ctypes.windll.user32.EnumDisplayMonitors(None, None, proc(cb), 0)
    return out or [(0, 0, 1366, 768, True)]


def read_picture(path: Path) -> np.ndarray | None:
    """Not cv2.imread: it cannot open a path with Cyrillic in it on Windows."""
    try:
        return cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
    except (OSError, cv2.error):
        return None


@lru_cache
def font(size: int):
    return ImageFont.truetype(FONT, size) if FONT else ImageFont.load_default()


@lru_cache(maxsize=64)
def caption(text: str, fill: tuple, size: int) -> np.ndarray:
    """A tile's name tag as a BGR picture, drawn once (Pillow writes Cyrillic, OpenCV's text cannot)."""
    f = font(size)
    box = f.getbbox(text)
    tag = Image.new("RGB", (box[2] + 16, box[3] + 10), fill)
    ImageDraw.Draw(tag).text((8, 3), text, font=f, fill="white")
    return np.ascontiguousarray(np.asarray(tag)[:, :, ::-1])


def blit(hwnd: int, frame: np.ndarray) -> None:
    """A BGR picture straight onto a window. Through a Tk PhotoImage the whole screen took 30 ms: 17 pictures a second."""
    h, w = frame.shape[:2]
    pixels = cv2.cvtColor(frame, cv2.COLOR_BGR2BGRA)  # 4 bytes a pixel: rows need no padding
    head = struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)  # BITMAPINFOHEADER, top row first
    user32, void = ctypes.windll.user32, ctypes.c_void_p
    user32.GetDC.restype = void
    dc = void(user32.GetDC(void(hwnd)))
    ctypes.windll.gdi32.SetDIBitsToDevice(dc, 0, 0, w, h, 0, 0, 0, h, void(pixels.ctypes.data), head, 0)
    user32.ReleaseDC(void(hwnd), dc)


class LogTail:
    """New event lines of one camera's detect log since the last call (starts at the end: old events are history)."""

    def __init__(self, path: Path):
        self.path, self.pos = path, path.stat().st_size if path.exists() else 0

    def new_events(self) -> list[dict]:
        if not self.path.exists():
            return []
        size = self.path.stat().st_size
        if size < self.pos:
            self.pos = 0  # log rotated or cleared
        if size == self.pos:
            return []
        with open(self.path, encoding="utf-8", errors="replace") as f:
            f.seek(self.pos)
            text = f.read()
            self.pos = f.tell()
        events = []
        for line in text.splitlines():
            if line.startswith("{"):
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
        return events


class Monitor:
    def __init__(self):
        self.channels = read_channels(APP / "cameras.txt") or [1]
        self.tails = {ch: LogTail(LOGS / f"detect-ch{ch}.log") for ch in self.channels}
        self.theft_until: dict[int, float] = {}
        self.big: int | None = None
        self.snaps: dict[str, tuple] = {}  # picture's name in the list -> (its Tk picture, camera, line, full picture as jpg)
        self.snap: tuple | None = None  # the theft picture enlarged by a click: (camera, line, BGR picture)
        self.readers = {ch: LiveReader(LIVE / f"ch{ch}.raw") for ch in self.channels}
        self.cache: dict[int, tuple[float, object]] = {}  # channel -> (when it arrived, BGR picture)

        self.began, self.check_at = time.time(), 0.0
        self.stopped: set[int] = set()  # cameras already listed as stopped

        self.root = tk.Tk()
        self.root.title("Хяналтын дэлгэц")
        self.root.configure(bg=BG)
        mons = monitors()
        x, y, w, h, only = next((m for m in mons if not m[4]), mons[0])  # a second monitor first
        # Full screen on a second monitor (the watch screen). On the PC's only screen a window in the right half:
        # full screen there covered the terminal and browser the owner was working in. F11 switches.
        self.full = not only
        if only:
            x, y, w, h = x + w // 2, y + 40, w // 2, h - 240  # less the title bar and the taskbar
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.root.attributes("-fullscreen", self.full)

        side = tk.Frame(self.root, bg=PANEL, width=330)
        side.pack(side="right", fill="y")
        side.pack_propagate(False)
        tk.Label(side, text="Үйл явдал", font=("Segoe UI", 16, "bold"), fg="white", bg=PANEL).pack(anchor="w", padx=12, pady=(12, 4))
        self.right = tk.Label(side, font=("Segoe UI", 10), fg=GREY, bg=PANEL, wraplength=306, justify="left")
        self.right.pack(anchor="w", padx=12)
        self.show_tally()
        self.events = tk.Text(side, bg=PANEL, fg="white", font=("Segoe UI", 11), bd=0, wrap="word", state="disabled")
        self.events.tag_configure("theft", foreground=RED, font=("Segoe UI", 12, "bold"))
        self.events.tag_configure("sign", foreground=ORANGE)
        self.events.tag_configure("info", foreground=GREY)
        self.events.pack(fill="both", expand=True, padx=12)
        tk.Button(side, text="✕ Гарах", font=("Segoe UI", 13, "bold"), bg="#2b2b2b", fg="white", relief="flat",
                  command=self.root.destroy).pack(fill="x", padx=12, pady=12)
        self.add_line(f"{time.strftime('%H:%M')} Хяналт эхэллээ: камер {', '.join(map(str, self.channels))}", "info")

        # Rewind: still = the frozen or recorded picture shown instead of the live one (None = live).
        self.tape, self.still, self.playing, self.shown = mark.Tape(), None, False, ""
        self.boxes = BoxReader(APP / "boxes")  # detect.py --boxes: the tags of the moment rewound to
        bar = tk.Frame(self.root, bg=PANEL, height=BAR_H)
        bar.pack(side="bottom", fill="x")
        bar.pack_propagate(False)

        def button(text, command):
            b = tk.Button(bar, text=text, font=("Segoe UI", 10, "bold"), bg="#2b2b2b", fg="white", relief="flat",
                          takefocus=0, command=command)
            b.pack(side="left", padx=2, pady=8)
            return b

        self.status = tk.Label(bar, font=("Segoe UI", 12, "bold"), fg="white", bg=PANEL, width=8)  # first: never cut off
        self.status.pack(side="left", padx=6)
        self.live_button = button("⏸ Зогсоох", self.pause)
        for text, seconds in (("◀ 10с", -10), ("◀ 5с", -5), ("◀ 1с", -1), ("1с ▶", 1), ("5с ▶", 5), ("10с ▶", 10)):
            button(text, lambda s=seconds: self.jump(s))
        self.play_button = button("▶ Тоглуулах", self.play)
        self.watchlist, self.face_detector = APP / "watchlist", None
        button("👤 Сэжигтнийг таниулах", self.enroll).configure(bg="#7c2d12")
        button("📷 Сэжигтний царай", self.show_suspect).configure(bg="#7c2d12")
        self.root.bind("<space>", lambda e: self.pause())

        self.canvas = tk.Label(self.root, bg=BG, bd=0, highlightthickness=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Button-1>", self.click)
        self.root.bind("<Escape>", lambda e: self.set_big(None))
        self.root.bind("<F11>", lambda e: self.toggle_full())
        self.root.bind("q", lambda e: self.root.destroy())
        self.layout = (1, 1, 1, 1)
        self.tick()

    def toggle_full(self):
        self.full = not self.full
        self.root.attributes("-fullscreen", self.full)

    def set_big(self, ch):
        self.big, self.snap = ch, None

    def click(self, e):
        if self.snap is not None:
            self.snap = None
            return
        if self.big is not None:
            self.big = None
            return
        cols, rows, cw, chh = self.layout
        i = (e.y // chh) * cols + e.x // cw
        if 0 <= i < len(self.channels):
            self.big = self.channels[i]

    def pause(self):
        """Freezes the picture; pressed again, or with a theft's picture enlarged, back to the live one."""
        if self.snap is not None:
            self.snap = None
            return
        if self.still is not None:
            self.still, self.playing = None, False
            return
        self.tape.close()
        self.still, self.tape.t = self.cache.get(self.big or self.channels[0], (0, None))[1], time.time()

    def jump(self, seconds: float):
        if self.still is None:
            self.pause()
        picture = self.tape.seek(self.tape.t + seconds)
        if picture is None:
            self.add_line("Бичлэг алга: recorder.py ажиллаж байна уу?", "info")
        else:
            self.still = self.dressed(picture)

    def dressed(self, picture: np.ndarray) -> np.ndarray:
        """A buffer picture as the live one looked: its shape (the buffer's stream is narrower) and the people's tags."""
        live = self.cache.get(self.big or self.channels[0], (0, None))[1]
        view = cv2.resize(picture, live.shape[1::-1]) if live is not None else picture.copy()
        rows = self.boxes.at(self.tape.t)
        if rows:
            h, w = view.shape[:2]
            draw_people(view, np.array([r[:4] for r in rows]) * (w, h, w, h), [r[4] for r in rows], [r[5] for r in rows])
        return view

    def play(self):
        if self.tape.cap is None:  # from the live or the frozen picture: the recording starts 10 s back
            self.jump(-10)
        self.playing = not self.playing and self.still is not None

    def enroll(self):
        """One press: the face in the picture on screen (live, frozen, rewound or a theft's) goes to watchlist/,
        and detect.py --watchlist names that person from then on (faces.FaceWatch reads the folder again by itself).
        The saved face is shown enlarged: the owner sees who was added."""
        # shortcut: with several people in the picture the biggest clear face is taken, not the red-boxed person;
        # crop by the suspect's box when that picks the wrong one.
        ch = self.snap[0] if self.snap else self.big or self.channels[0]
        img = self.picture(ch)[0]
        if self.face_detector is None:
            self.face_detector = faces.load_models()[0]
        row = faces.find_face(self.face_detector, img) if img is not None else None
        jpg = None
        if row is not None:
            x, y, w, h = (int(v) for v in row[:4])
            jpg = cv2.imencode(".jpg", img[max(y - h, 0) : y + 2 * h, max(x - w, 0) : x + 2 * w])[1]  # the face with room round it
            if faces.find_face(self.face_detector, cv2.imdecode(jpg, cv2.IMREAD_COLOR)) is None:  # as detect.py will read it
                jpg = None
        if jpg is None:
            self.add_line("Царай тод харагдахгүй байна: «Зогсоох», сумаар царай нь камер руу харсан мөчийг олоод дахин дар", "sign")
            return
        name = time.strftime("sejigten-%m%d-%H%M%S")  # latin, no "_": OpenCV cannot read Cyrillic paths, "_" cuts the name
        self.watchlist.mkdir(exist_ok=True)
        first = not any(self.watchlist.glob("*.jpg"))
        (self.watchlist / f"{name}.tmp").write_bytes(jpg.tobytes())
        (self.watchlist / f"{name}.tmp").replace(self.watchlist / f"{name}.jpg")  # whole at once: detect.py never reads half
        text = f"{time.strftime('%H:%M')} Сэжигтэн жагсаалтад нэмэгдлээ: {name}"
        self.add_line(text + (" · анхны зураг: илрүүлэгчийг дахин асаана уу" if first else ""), "sign")
        self.snap = (ch, text, cv2.imdecode(jpg, cv2.IMREAD_COLOR))

    def clock(self, t: float | None) -> str:
        """A moment as the camera's own clock shows it in the picture."""
        return "—" if t is None else time.strftime("%H:%M:%S", time.localtime(t + mark.clock_ahead()))

    def bar_text(self):
        text = "Зураг" if self.snap is not None else "Шууд" if self.still is None else self.clock(self.tape.t)
        if text != self.shown:
            self.shown = text
            self.status.configure(text=text)
            live = self.snap is None and self.still is None
            # Red while away from the live picture: the owner did not find the way back from an enlarged picture.
            self.live_button.configure(text="⏸ Зогсоох" if live else "◀ Шууд дүрс рүү буцах", bg="#2b2b2b" if live else RED)
        self.play_button.configure(text="⏸ Түр зогсоох" if self.playing else "▶ Тоглуулах")

    def add_line(self, text: str, tag: str):
        self.events.configure(state="normal")
        self.events.insert("1.0", text + "\n", tag)
        lines = int(self.events.index("end-1c").split(".")[0])
        if lines > MAX_EVENTS:
            self.events.delete(f"{MAX_EVENTS + 1}.0", "end")
            for gone in set(self.snaps) - set(self.events.image_names()):
                del self.snaps[gone]
        self.events.configure(state="disabled")

    def show_tally(self):
        try:
            right, answered = verdicts.tally(VERDICTS)
        except (OSError, KeyError, ValueError):  # opened in Excel or edited by hand: the watch goes on
            return
        self.right.configure(text=f"Зөв дохио: {right} / {answered} ({right / answered:.0%})" if answered else "Дохио бүрийн доор зөв, бурууг нь дарна уу")

    def add_verdict(self, ch: int, event: dict):
        """The two answer buttons of one theft; the pressed one stays coloured and can be changed."""
        row = tk.Frame(self.events, bg=PANEL)
        buttons = {}

        def answer(verdict: str):
            try:
                verdicts.save(VERDICTS, ch, event, verdict)
            except OSError:  # Excel locks a file it has open
                self.add_line("Хариулт хадгалагдсангүй: verdicts.csv өөр програмд нээлттэй бол хаагаад дахин дарна уу", "sign")
                return
            for key, b in buttons.items():
                b.configure(bg="#2b2b2b" if key != verdict else "#15803d" if key == "theft" else "#b45309")
            self.show_tally()

        for key, text in verdicts.TEXT.items():
            buttons[key] = tk.Button(row, text=text, font=("Segoe UI", 10, "bold"), bg="#2b2b2b", fg="white", relief="flat",
                                     takefocus=0, command=lambda k=key: answer(k))
            buttons[key].pack(side="left", padx=(0, 6), pady=(2, 8))
        self.events.configure(state="normal")
        self.events.insert("1.0", "\n")
        self.events.window_create("1.0", window=row)
        self.events.configure(state="disabled")

    def note_stopped(self):
        """A line when a camera's pictures stop and when they are back: a dead camera looks like a quiet shop."""
        for ch in self.channels:
            self.fresh(ch)
            last = max(self.cache.get(ch, (0, None))[0], self.began)
            stopped = time.time() - last > STOPPED_S
            if stopped and ch not in self.stopped:
                self.stopped.add(ch)
                self.add_line(f"{time.strftime('%H:%M', time.localtime(last))} Камер {ch}: хяналт зогссон, зураг ирэхгүй байна", "sign")
                if not alerts_off():
                    self.root.bell()
            elif not stopped and ch in self.stopped:
                self.stopped.remove(ch)
                self.add_line(f"{time.strftime('%H:%M')} Камер {ch}: хяналт сэргэлээ", "info")

    def add_theft(self, ch: int, text: str, suspect: str = "", event: dict | None = None):
        """The theft's line with the camera's picture of that moment under it (the person boxed red: who did it).
        Between them the suspect's own clearest faces (detect.py --suspects). A click on a picture enlarges it."""
        if event:
            self.add_verdict(ch, event)
        img, age = self.fresh(ch)  # not picture(): an enlarged or frozen picture on screen is not this moment
        if img is not None and age <= STALE_S:
            self.add_picture(ch, text, img)
        face = read_picture(SUSPECTS / suspect) if suspect else None
        if face is not None:
            self.add_picture(ch, text, face, FACE_MAX_H)
            if suspect.endswith("-body.jpg"):
                self.add_line(NO_FACE, "info")
        self.add_line(text, "theft")

    def add_picture(self, ch: int, text: str, img: np.ndarray, max_h: int = 10_000):
        w = max(100, self.events.winfo_width() - 8)  # the list's own width: its margins grow with the screen's scaling
        scale = min(w / img.shape[1], max_h / img.shape[0])
        small = cv2.resize(img, (max(1, int(img.shape[1] * scale)), max(1, int(img.shape[0] * scale))), interpolation=cv2.INTER_AREA)
        photo = ImageTk.PhotoImage(Image.fromarray(np.ascontiguousarray(small[:, :, ::-1])))
        self.events.configure(state="normal")
        self.events.insert("1.0", "\n")
        name = self.events.image_create("1.0", image=photo)
        self.events.tag_add(name, "1.0")
        self.events.tag_bind(name, "<Button-1>", lambda e: self.show_snap(name))
        self.snaps[name] = (photo, ch, text, cv2.imencode(".jpg", img)[1])  # jpg: 40 full pictures would be 250 MB

    def show_suspect(self):
        """The newest suspect's picture enlarged, one from before a restart too."""
        newest = max(SUSPECTS.glob("ch*.jpg"), key=lambda p: p.name.split("-")[1:3], default=None)
        img = read_picture(newest) if newest else None
        if img is None:
            self.add_line("Сэжигтний зураг одоогоор алга", "info")
            return
        ch, day, at, track, kind = newest.stem.split("-")
        text = f"{day[4:6]}/{day[6:]} {at[:2]}:{at[2:4]} Камер {ch[2:]}: сэжигтэй хүн (#{track})"
        self.snap = (int(ch[2:]), text + (f" · {NO_FACE}" if kind == "body" else ""), img)

    def show_snap(self, name: str):
        if name in self.snaps:
            _, ch, text, jpg = self.snaps[name]
            self.snap = (ch, text, cv2.imdecode(jpg, cv2.IMREAD_COLOR))

    def read_events(self):
        for ch, tail in self.tails.items():
            for ev in tail.new_events():
                at = str(ev.get("at", ""))[-8:-3]
                name = ev.get("event", "")
                if name == "theft":
                    self.theft_until[ch] = time.time() + THEFT_HOLD_S
                    self.root.after(SNAP_WAIT_MS, self.add_theft, ch, f"{at} Камер {ch}: СЭЖИГТЭЙ · " + ("бараа шүүрч аваад гарсан" if "snatch" in ev.get("signals", [])
                                                                                         else f"оноо {ev.get('score')} (#{ev.get('track')})"),
                                    ev.get("photo", ""), ev)
                    if not alerts_off():
                        self.root.bell()
                elif name == "shelf_changed":
                    self.add_line(f"{at} Камер {ch}: тавиурын {ev.get('part')}-р хэсэг {ev.get('changed', 0):.0%} өөрчлөгдсөн", "sign")
                elif name == "shelf_visit" and ev.get("kind") == "taken":  # no hiding seen: a notice, not a theft
                    self.add_line(f"{at} Камер {ch}: тавиурын {ev.get('part')}-р хэсгээс бараа авсан (эсвэл тавьсан)", "info")
                elif name == "watchlist":  # detect.py --watchlist
                    self.add_line(f"{at} Камер {ch}: ЖАГСААЛТАД БАЙГАА ХҮН · {ev.get('name')} ({ev.get('score', 0):.0%} төстэй, #{ev.get('track')})", "sign")
                elif name == "theft_dropped":  # detect.py --verify-shelf
                    self.add_line(f"{at} Камер {ch}: тавиурын дэргэд сэжигтэй хөдөлгөөн, хулгай гэж батлагдаагүй (#{ev.get('track')})", "info")
                elif name.startswith(("suspicious:", "model:")):
                    self.add_line(f"{at} Камер {ch}: {SIGN_TEXT[name.split(':')[0]]} · оноо хүрээгүй (#{ev.get('track')})", "sign")

    def picture(self, ch: int):
        if self.snap is not None:
            return self.snap[2], 0.0
        if self.still is not None:
            return self.still, 0.0
        return self.fresh(ch)

    def fresh(self, ch: int):
        """The camera's newest picture and its age in seconds, whatever the screen shows."""
        new = self.readers[ch].read()
        if new is not None:
            self.cache[ch] = (time.time(), new)
        at, img = self.cache.get(ch, (0, None))
        return img, time.time() - at

    def tile(self, frame: np.ndarray, ch: int, x0: int, y0: int, w: int, h: int) -> None:
        """Draws one camera into its w x h corner of the screen picture (BGR)."""
        img, age = self.picture(ch)
        frame[y0:y0 + h, x0:x0 + w] = 0
        if img is not None:
            s = min(w / img.shape[1], h / img.shape[0])
            sw, sh = max(1, int(img.shape[1] * s)), max(1, int(img.shape[0] * s))
            x, y = x0 + (w - sw) // 2, y0 + (h - sh) // 2
            frame[y:y + sh, x:x + sw] = cv2.resize(img, (sw, sh))
        theft = self.theft_until.get(ch, 0) > time.time()
        stale = img is None or age > STALE_S
        replay = self.still is not None
        if self.snap is not None:
            tag = caption(self.snap[1], (220, 38, 38), max(14, h // 30))
        else:
            tag = caption(f"Камер {ch}" + (" · бичлэг" if replay else " · сэжигтэй" if theft else " · хянагдахгүй байна" if stale else ""),
                          (235, 99, 37) if replay else (245, 158, 11) if theft else (60, 60, 60) if stale else (0, 0, 0), max(14, h // 16))
        th, tw = min(tag.shape[0], h), min(tag.shape[1], w)
        frame[y0:y0 + th, x0:x0 + tw] = tag[:th, :tw]
        cv2.rectangle(frame, (x0, y0), (x0 + w - 1, y0 + h - 1), (40, 40, 40), 1)

    def tick(self):
        began = time.perf_counter()
        self.read_events()
        if time.time() >= self.check_at:
            self.check_at = time.time() + 1
            self.note_stopped()
        # From the window, not the label: a label sized by its own picture would grow every tick.
        w = max(self.root.winfo_width() - 330, 100)
        h = max(self.root.winfo_height() - BAR_H, 100)
        frame = np.full((h, w, 3), 11, np.uint8)
        if self.playing:
            picture = self.tape.step()  # None at the end of the recording: the last picture stays until more is recorded
            if picture is not None:
                self.still = self.dressed(picture)
        self.bar_text()
        if self.snap is not None or self.big is not None or self.still is not None:  # the buffer holds one camera: the recording fills the screen
            self.tile(frame, self.snap[0] if self.snap else self.big or self.channels[0], 0, 0, w, h)
            self.layout = (1, 1, w, h)
        else:
            n = len(self.channels)
            cols = 1 if n == 1 else 2 if n <= 4 else 3 if n <= 9 else 4
            rows = (n + cols - 1) // cols
            cw, chh = w // cols, h // rows
            self.layout = (cols, rows, cw, chh)
            for i, ch in enumerate(self.channels):
                r, c = divmod(i, cols)
                self.tile(frame, ch, c * cw, r * chh, cw, chh)
        blit(self.canvas.winfo_id(), frame)
        # detect.py writes every camera frame (15-25 a second). 30 ms less this tick's own work: Windows rounds the
        # wait up to its 16 ms timer, which makes it about 25 pictures a second.
        self.root.after(max(1, 30 - int((time.perf_counter() - began) * 1000)), self.tick)


if __name__ == "__main__":
    cv2.setNumThreads(1)  # OpenCV's idle worker threads kept 2-3 cores busy for 1 ms resizes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    Monitor().root.mainloop()
