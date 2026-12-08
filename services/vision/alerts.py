"""Tell the shop staff about an event: a red popup with a sound on this PC."""

import subprocess
import sys

# Runs in its own process so the popup never pauses the video loop.
POPUP = """
import sys, tkinter as tk
root = tk.Tk(); root.title("Анхааруулга"); root.attributes("-topmost", True); root.configure(bg="#dc2626")
tk.Label(root, text=sys.argv[1], font=("Arial", 22, "bold"), fg="white", bg="#dc2626", padx=40, pady=30).pack()
tk.Button(root, text="Ойлголоо", font=("Arial", 14), command=root.destroy).pack(pady=(0, 20))
for i in range(3): root.after(i * 400, root.bell)
root.mainloop()
"""


def notify(text: str) -> None:
    subprocess.Popen([sys.executable, "-c", POPUP, text])
