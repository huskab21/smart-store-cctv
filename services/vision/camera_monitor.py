"""Хяналтын дэлгэц: what the theft watch sees on every camera, on one screen.

Each tile is the camera's last analysed picture from multi_cam.py (live/ch<N>.jpg): people boxed green «Хэвийн»
or red «Сэжигтэй» with their score, and the shelf zone in red. A theft (10+ points) turns the tile's frame red for
a minute and goes to the list on the right with the camera and time; sub-10 hiding signs are listed in orange.
Click a tile to enlarge it, click again (or Esc) for all cameras. F11 full screen, Q quits.

It reads files only: no stream is opened and no model runs, so it adds no load to the detectors.
"""

import ctypes
import json
import time
import tkinter as tk
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageTk

from multi_cam import APP, LIVE, LOGS, alerts_off, read_channels

STALE_S = 20  # no new picture this long: the camera is not being watched (stream down, detector restarting)
THEFT_HOLD_S = 60  # a tile stays red this long after a theft
MAX_EVENTS = 40
BG, PANEL, RED, ORANGE, GREY = "#0b0b0b", "#161616", "#dc2626", "#f59e0b", "#9ca3af"
FONT = next((f for f in ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf") if Path(f).exists()), None)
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


def font(size: int):
    return ImageFont.truetype(FONT, size) if FONT else ImageFont.load_default()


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
        self.cache: dict[int, tuple[float, Image.Image]] = {}  # channel -> (mtime, picture)

        self.root = tk.Tk()
        self.root.title("Хяналтын дэлгэц")
        self.root.configure(bg=BG)
        mons = monitors()
        x, y, w, h, _ = next((m for m in mons if not m[4]), mons[0])  # a second monitor first
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.full = True
        self.root.attributes("-fullscreen", True)

        side = tk.Frame(self.root, bg=PANEL, width=330)
        side.pack(side="right", fill="y")
        side.pack_propagate(False)
        tk.Label(side, text="Үйл явдал", font=("Segoe UI", 16, "bold"), fg="white", bg=PANEL).pack(anchor="w", padx=12, pady=(12, 4))
        self.events = tk.Text(side, bg=PANEL, fg="white", font=("Segoe UI", 11), bd=0, wrap="word", state="disabled")
        self.events.tag_configure("theft", foreground=RED, font=("Segoe UI", 12, "bold"))
        self.events.tag_configure("sign", foreground=ORANGE)
        self.events.tag_configure("info", foreground=GREY)
        self.events.pack(fill="both", expand=True, padx=12)
        tk.Button(side, text="✕ Гарах", font=("Segoe UI", 13, "bold"), bg="#2b2b2b", fg="white", relief="flat",
                  command=self.root.destroy).pack(fill="x", padx=12, pady=12)
        self.add_line(f"{time.strftime('%H:%M')} Хяналт эхэллээ: камер {', '.join(map(str, self.channels))}", "info")

        self.canvas = tk.Label(self.root, bg=BG, bd=0, highlightthickness=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Button-1>", self.click)
        self.root.bind("<Escape>", lambda e: self.set_big(None))
        self.root.bind("<F11>", lambda e: self.toggle_full())
        self.root.bind("q", lambda e: self.root.destroy())
        self.photo = None
        self.layout = (1, 1, 1, 1)
        self.tick()

    def toggle_full(self):
        self.full = not self.full
        self.root.attributes("-fullscreen", self.full)

    def set_big(self, ch):
        self.big = ch

    def click(self, e):
        if self.big is not None:
            self.big = None
            return
        cols, rows, cw, chh = self.layout
        i = (e.y // chh) * cols + e.x // cw
        if 0 <= i < len(self.channels):
            self.big = self.channels[i]

    def add_line(self, text: str, tag: str):
        self.events.configure(state="normal")
        self.events.insert("1.0", text + "\n", tag)
        lines = int(self.events.index("end-1c").split(".")[0])
        if lines > MAX_EVENTS:
            self.events.delete(f"{MAX_EVENTS + 1}.0", "end")
        self.events.configure(state="disabled")

    def read_events(self):
        for ch, tail in self.tails.items():
            for ev in tail.new_events():
                at = str(ev.get("at", ""))[-8:-3]
                name = ev.get("event", "")
                if name == "theft":
                    self.theft_until[ch] = time.time() + THEFT_HOLD_S
                    self.add_line(f"{at} Камер {ch}: ХУЛГАЙ · оноо {ev.get('score')} (#{ev.get('track')})", "theft")
                    if not alerts_off():
                        self.root.bell()
                elif name.startswith(("suspicious:", "model:")):
                    self.add_line(f"{at} Камер {ch}: {SIGN_TEXT[name.split(':')[0]]} · оноо хүрээгүй (#{ev.get('track')})", "sign")

    def picture(self, ch: int) -> tuple[Image.Image | None, float]:
        path = LIVE / f"ch{ch}.jpg"
        try:
            mtime = path.stat().st_mtime
        except OSError:
            return None, 1e9
        cached = self.cache.get(ch)
        if not cached or cached[0] != mtime:
            try:
                with Image.open(path) as im:
                    cached = (mtime, im.convert("RGB"))
                self.cache[ch] = cached
            except OSError:
                pass  # being replaced this instant
        return (cached[1] if cached else None), time.time() - mtime

    def tile(self, ch: int, w: int, h: int) -> Image.Image:
        img, age = self.picture(ch)
        out = Image.new("RGB", (w, h), (0, 0, 0))
        if img is not None:
            s = min(w / img.width, h / img.height)
            shown = img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))))
            out.paste(shown, ((w - shown.width) // 2, (h - shown.height) // 2))
        d = ImageDraw.Draw(out)
        theft = self.theft_until.get(ch, 0) > time.time()
        stale = img is None or age > STALE_S
        caption = f"Камер {ch}" + (" · ХУЛГАЙ" if theft else " · хянагдахгүй байна" if stale else "")
        f = font(max(14, h // 16))
        box = d.textbbox((0, 0), caption, font=f)
        d.rectangle((0, 0, box[2] + 16, box[3] + 10), fill=(220, 38, 38) if theft else (60, 60, 60) if stale else (0, 0, 0))
        d.text((8, 3), caption, font=f, fill="white")
        if theft:
            d.rectangle((0, 0, w - 1, h - 1), outline=(220, 38, 38), width=max(4, w // 80))
        else:
            d.rectangle((0, 0, w - 1, h - 1), outline=(40, 40, 40), width=1)
        return out

    def tick(self):
        self.read_events()
        # From the window, not the label: a label sized by its own picture would grow every tick.
        w = max(self.root.winfo_width() - 330, 100)
        h = max(self.root.winfo_height(), 100)
        if self.big is not None:
            frame = self.tile(self.big, w, h)
            self.layout = (1, 1, w, h)
        else:
            n = len(self.channels)
            cols = 1 if n == 1 else 2 if n <= 4 else 3 if n <= 9 else 4
            rows = (n + cols - 1) // cols
            cw, chh = w // cols, h // rows
            self.layout = (cols, rows, cw, chh)
            frame = Image.new("RGB", (w, h), (11, 11, 11))
            for i, ch in enumerate(self.channels):
                r, c = divmod(i, cols)
                frame.paste(self.tile(ch, cw, chh), (c * cw, r * chh))
        self.photo = ImageTk.PhotoImage(frame)
        self.canvas.configure(image=self.photo)
        self.root.after(100, self.tick)  # detect.py writes a camera's picture about 10 times a second


if __name__ == "__main__":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    Monitor().root.mainloop()
