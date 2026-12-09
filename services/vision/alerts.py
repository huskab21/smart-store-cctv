"""Tell the shop about an event: Telegram when it is set up, and a red popup with a sound on a PC with a screen."""

import os
import subprocess
import sys
import threading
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


def send_telegram(token: str, chat_id: str, text: str) -> None:
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode()
    try:
        urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data, timeout=10).close()
    except (urllib.error.URLError, TimeoutError) as err:
        # The event line is already in the log; only say the message did not go out (never print the token).
        print(f"Telegram: could not send the alert ({type(err).__name__})", file=sys.stderr)


def notify(text: str) -> None:
    token, chat_id = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if token and chat_id:
        # Not a daemon thread: a short cloud clip run must not exit before the message is sent.
        threading.Thread(target=send_telegram, args=(token, chat_id, text)).start()
    if has_screen():
        subprocess.Popen([sys.executable, "-c", POPUP, text])
