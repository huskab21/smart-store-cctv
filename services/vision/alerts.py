"""Tell the shop about an event: Telegram when it is set up, and a red popup with a sound on a PC with a screen."""

import importlib.util
import os
import subprocess
import sys
import threading
import uuid
import urllib.error
import urllib.parse
import urllib.request

# Runs in its own process so the popup never pauses the video loop.
POPUP = """
import sys, tkinter as tk
root = tk.Tk(); root.title("Анхааруулга"); root.attributes("-topmost", True); root.configure(bg="#dc2626")
tk.Label(root, text=sys.argv[1], font=("Arial", 22, "bold"), fg="white", bg="#dc2626", padx=40, pady=30).pack()
tk.Button(root, text="Ойлголоо", font=("Arial", 14), command=root.destroy).pack(pady=(0, 20))
for i in range(3): root.after(i * 400, root.bell)
root.mainloop()
"""


def has_screen() -> bool:
    """A cloud server (Linux, no X display) has nobody to see a popup."""
    return sys.platform != "linux" or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def photo_form(chat_id: str, caption: str, jpg: bytes) -> tuple[bytes, str]:
    """multipart/form-data body for Telegram sendPhoto, and its content type."""
    sep = uuid.uuid4().hex
    parts = [f'--{sep}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
             for k, v in (("chat_id", chat_id), ("caption", caption[:1024]))]  # Telegram caps captions at 1024
    parts.append(f'--{sep}\r\nContent-Disposition: form-data; name="photo"; filename="shelf.jpg"\r\n'
                 "Content-Type: image/jpeg\r\n\r\n".encode() + jpg + f"\r\n--{sep}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={sep}"


def send_telegram(token: str, chat_id: str, text: str, jpg: bytes = b"") -> None:
    if jpg:
        data, kind = photo_form(chat_id, text, jpg)
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendPhoto", data, {"Content-Type": kind})
    else:
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage",
                                     urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode())
    try:
        urllib.request.urlopen(req, timeout=30).close()
    except (urllib.error.URLError, TimeoutError) as err:
        # The event line is already in the log; only say the message did not go out (never print the token).
        print(f"Telegram: could not send the alert ({type(err).__name__})", file=sys.stderr)
        if jpg:  # a lost picture must not lose the alert itself
            send_telegram(token, chat_id, text)


def notify(text: str, jpg: bytes = b"", popup: bool = True) -> None:
    """jpg: a picture to send with the text (Telegram only; the popup shows the text)."""
    token, chat_id = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if token and chat_id:
        # Not a daemon thread: a short cloud clip run must not exit before the message is sent.
        threading.Thread(target=send_telegram, args=(token, chat_id, text, jpg)).start()
    if popup and has_screen() and importlib.util.find_spec("tkinter"):  # the installer's Python has no tkinter: Telegram only
        subprocess.Popen([sys.executable, "-c", POPUP, text])
