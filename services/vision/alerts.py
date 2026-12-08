"""Tell the shop staff about an event: a popup with a sound on this PC, and a Viber message when configured.

Viber needs VIBER_TOKEN (the bot's auth token) and VIBER_RECEIVER (the owner's Viber user id, who must have
subscribed to the bot) in the environment or in .env.local at the repo root. Only text is sent, never images.
"""

import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

ENV_FILE = Path(__file__).resolve().parents[2] / ".env.local"
VIBER_URL = "https://chatapi.viber.com/pa/send_message"

# Runs in its own process so the popup never pauses the video loop.
POPUP = """
import sys, tkinter as tk
root = tk.Tk(); root.title("Анхааруулга"); root.attributes("-topmost", True); root.configure(bg="#dc2626")
tk.Label(root, text=sys.argv[1], font=("Arial", 22, "bold"), fg="white", bg="#dc2626", padx=40, pady=30).pack()
tk.Button(root, text="Ойлголоо", font=("Arial", 14), command=root.destroy).pack(pady=(0, 20))
for i in range(3): root.after(i * 400, root.bell)
root.mainloop()
"""


def read_env(path: Path = ENV_FILE) -> dict[str, str]:
    """KEY=value lines; the real environment wins."""
    values = {}
    if path.exists():
        for line in path.read_text().splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.strip().startswith("#"):
                values[key.strip()] = value.strip().strip('"')
    return {**values, **os.environ}


def viber_body(receiver: str, text: str) -> bytes:
    return json.dumps({"receiver": receiver, "type": "text", "text": text,
                       "sender": {"name": "Smart Store"}}).encode()


def send_viber(text: str, env: dict[str, str]) -> None:
    token, receiver = env.get("VIBER_TOKEN"), env.get("VIBER_RECEIVER")
    if not token or not receiver:
        return
    request = Request(VIBER_URL, viber_body(receiver, text), {"X-Viber-Auth-Token": token,
                                                              "Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=5) as response:
            status = json.load(response).get("status")
        if status != 0:
            print(f"Viber did not send the alert (status {status})", file=sys.stderr)
    except (URLError, TimeoutError, ValueError):
        print("Viber is unreachable; the alert was shown only on this PC", file=sys.stderr)


def notify(text: str) -> None:
    subprocess.Popen([sys.executable, "-c", POPUP, text])
    threading.Thread(target=send_viber, args=(text, read_env()), daemon=True).start()  # never stall the video
