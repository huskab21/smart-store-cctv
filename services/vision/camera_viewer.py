"""Камер үзэгч: the shop DVR's cameras full screen, with big buttons to switch camera.

Reads the DVR address from Smart Store Vision's camera.txt (one RTSP URL with channel=N and subtype=N).
Opens on a second monitor (e.g. the Samsung on HDMI) when there is one, else on this PC's screen.
Keys: Left/Right = previous/next camera, 1-9 = camera, G = all cameras, A = auto-cycle, F11 = full screen, Esc = quit.
"""

import os
import re
import sys
import threading
import time
import tkinter as tk
import ctypes

os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;tcp|stimeout;5000000"
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageTk  # noqa: E402

APP = os.path.join(os.environ["LOCALAPPDATA"], "SmartStore", "Vision")
CHANNELS = list(range(1, 17))
CYCLE_SECONDS = 15
BAR_H = 90
BG = "#111111"


class Stream:
    """Reads one RTSP stream in a thread and keeps only the newest frame; reconnects when the stream drops."""

    def __init__(self, url):
        self.url, self.frame, self.stamp = url, None, 0.0
        self.stop = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while not self.stop.is_set():
            cap = cv2.VideoCapture(self.url, cv2.CAP_FFMPEG)
            while not self.stop.is_set():
                ok, f = cap.read()
                if not ok:
                    break
                self.frame, self.stamp = f, time.time()
            cap.release()
            self.stop.wait(3)

    def close(self):
        self.stop.set()

    def live(self):
        return self.frame is not None and time.time() - self.stamp < 6


def monitors():
    """[(x, y, w, h, primary)] of every monitor, from Windows."""
    out = []
    user32 = ctypes.windll.user32
    proc = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_long * 4), ctypes.c_double)

    def cb(h, dc, r, d):
        x0, y0, x1, y1 = r.contents
        out.append((x0, y0, x1 - x0, y1 - y0, x0 == 0 and y0 == 0))
        return 1

    user32.EnumDisplayMonitors(None, None, proc(cb), 0)
    return out or [(0, 0, 1366, 768, True)]


class Viewer:
    def __init__(self, base_url):
        self.base = base_url
        self.cur = 0          # index into CHANNELS
        self.grid = False
        self.auto = False
        self.next_switch = 0.0
        self.streams = {}     # (channel, subtype) -> Stream

        ctypes.windll.shcore.SetProcessDpiAwareness(1) if hasattr(ctypes.windll, "shcore") else None
        self.root = tk.Tk()
        self.root.title("Камер үзэгч")
        self.root.configure(bg=BG)
        mons = monitors()
        x, y, w, h, _ = next((m for m in mons if not m[4]), mons[0])  # second monitor first
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.root.update_idletasks()
        self.full = True
        self.root.attributes("-fullscreen", True)

        # Bar first, so the picture can never push it off the screen.
        bar = tk.Frame(self.root, bg=BG, height=BAR_H)
        bar.pack(fill="x", side="bottom")
        self.bar = bar
        self.video = tk.Label(self.root, bg="black", bd=0, highlightthickness=0)
        self.video.pack(fill="both", expand=True)
        font = ("Segoe UI", 14, "bold")
        btn = dict(font=font, bg="#2b2b2b", fg="white", activebackground="#444", activeforeground="white",
                   relief="flat", bd=0, padx=6, pady=8, cursor="hand2")
        tk.Button(bar, text="◀", command=lambda: self.step(-1), **btn).pack(side="left", padx=3, pady=8)
        self.cam_btns = []
        for i, ch in enumerate(CHANNELS):
            b = tk.Button(bar, text=str(ch), width=2, command=lambda i=i: self.show(i), **btn)
            b.pack(side="left", padx=3, pady=8)
            self.cam_btns.append(b)
        tk.Button(bar, text="▶", command=lambda: self.step(1), **btn).pack(side="left", padx=3, pady=8)
        tk.Button(bar, text="✕ Гарах", command=self.quit, **btn).pack(side="right", padx=6, pady=8)
        self.auto_btn = tk.Button(bar, text="⟳ Ээлжлэх", command=self.toggle_auto, **btn)
        self.auto_btn.pack(side="right", padx=3, pady=8)
        self.grid_btn = tk.Button(bar, text="▦ Бүгд", command=self.toggle_grid, **btn)
        self.grid_btn.pack(side="right", padx=3, pady=8)

        r = self.root
        r.bind("<Right>", lambda e: self.step(1))
        r.bind("<Left>", lambda e: self.step(-1))
        r.bind("<Escape>", lambda e: self.quit())
        r.bind("<F11>", lambda e: self.toggle_full())
        r.bind("g", lambda e: self.toggle_grid())
        r.bind("a", lambda e: self.toggle_auto())
        for d in range(1, 10):
            r.bind(str(d), lambda e, d=d: self.show(d - 1))
        r.protocol("WM_DELETE_WINDOW", self.quit)

        self.photo = None
        self.show(0)
        self.tick()

    # --- streams ---
    def url(self, ch, sub):
        u = re.sub(r"channel=\d+", f"channel={ch}", self.base)
        return re.sub(r"subtype=\d+", f"subtype={sub}", u)

    def want(self, keys):
        """Keep exactly these streams open (single view: main stream; grid: substreams)."""
        for k in list(self.streams):
            if k not in keys:
                self.streams.pop(k).close()
        for k in keys:
            if k not in self.streams:
                self.streams[k] = Stream(self.url(*k))

    # --- controls ---
    def show(self, i):
        self.grid = False
        self.cur = i % len(CHANNELS)
        self.want({(CHANNELS[self.cur], 0)})
        self.next_switch = time.time() + CYCLE_SECONDS
        self.mark()

    def step(self, d):
        self.show(self.cur + d)

    def toggle_grid(self):
        self.grid = not self.grid
        if self.grid:
            self.want({(ch, 1) for ch in CHANNELS})
        else:
            self.show(self.cur)
        self.mark()

    def toggle_auto(self):
        self.auto = not self.auto
        self.next_switch = time.time() + CYCLE_SECONDS
        self.mark()

    def toggle_full(self):
        self.full = not self.full
        self.root.attributes("-fullscreen", self.full)

    def mark(self):
        for i, b in enumerate(self.cam_btns):
            b.configure(bg="#1e6fd9" if (i == self.cur and not self.grid) else "#2b2b2b")
        self.grid_btn.configure(bg="#1e6fd9" if self.grid else "#2b2b2b")
        self.auto_btn.configure(bg="#1e9d4a" if self.auto else "#2b2b2b")

    def quit(self):
        for s in self.streams.values():
            s.close()
        self.root.destroy()

    # --- drawing ---
    @staticmethod
    def fit(img, w, h):
        ih, iw = img.shape[:2]
        s = min(w / iw, h / ih)
        img = cv2.resize(img, (max(1, int(iw * s)), max(1, int(ih * s))), interpolation=cv2.INTER_AREA)
        canvas = np.zeros((h, w, 3), np.uint8)
        y, x = (h - img.shape[0]) // 2, (w - img.shape[1]) // 2
        canvas[y:y + img.shape[0], x:x + img.shape[1]] = img
        return canvas

    @staticmethod
    def label(img, text, live):
        cv2.rectangle(img, (0, 0), (len(text) * 15 + 20, 36), (0, 0, 0), -1)
        cv2.putText(img, text, (8, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255) if live else (80, 80, 255), 2)

    def cell(self, ch, sub, w, h):
        s = self.streams.get((ch, sub))
        if s and s.frame is not None:
            img = self.fit(s.frame, w, h)
            self.label(img, f"CAM {ch}" + ("" if s.live() else "  (no signal)"), s.live())
        else:
            img = np.zeros((h, w, 3), np.uint8)
            self.label(img, f"CAM {ch}  connecting...", False)
        return img

    def tick(self):
        if self.auto and not self.grid and time.time() >= self.next_switch:
            self.step(1)
        # From the window, not the label: a label sized by its own picture would grow every frame.
        w = max(self.root.winfo_width(), 64)
        h = max(self.root.winfo_height() - self.bar.winfo_height(), 64)
        if self.grid:
            cols = 4
            rows = (len(CHANNELS) + cols - 1) // cols
            cw, chh = w // cols, h // rows
            frame = np.zeros((h, w, 3), np.uint8)
            for i, ch in enumerate(CHANNELS):
                r, c = divmod(i, cols)
                frame[r * chh:(r + 1) * chh, c * cw:(c + 1) * cw] = self.cell(ch, 1, cw, chh)
            delay = 200
        else:
            frame = self.cell(CHANNELS[self.cur], 0, w, h)
            delay = 40
        self.photo = ImageTk.PhotoImage(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
        self.video.configure(image=self.photo)
        self.root.after(delay, self.tick)


def main():
    path = os.path.join(APP, "camera.txt")
    if not os.path.exists(path):
        tk.Tk().withdraw()
        import tkinter.messagebox as mb
        mb.showerror("Камер үзэгч", f"Камерын хаяг олдсонгүй: {path}")
        sys.exit(1)
    base = open(path, encoding="utf-8").read().strip()
    Viewer(base).root.mainloop()


if __name__ == "__main__":
    main()
