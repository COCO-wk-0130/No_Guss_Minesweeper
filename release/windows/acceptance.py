"""Offline, per-user acceptance for the frozen Windows launcher."""

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

from minesweeper.version import APP_EXECUTABLE, APP_NAME


AGREEMENT_NAME = "LICENSE_AGREEMENT.txt"
DIALOG_TITLE = f"{APP_NAME} — License Agreement"
RECORD_NAME = "license-acceptance.json"


def record_path():
    location = Path(os.environ.get("LOCALAPPDATA", ""))
    if not location.is_absolute():
        raise OSError("Windows did not provide a per-user local application data directory.")
    return location / APP_EXECUTABLE / RECORD_NAME


def has_accepted(path, digest):
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(record, dict) or record.keys() != {"agreement_sha256", "accepted", "accepted_at"}:
            return False
        timestamp = datetime.fromisoformat(record["accepted_at"])
        return (record["accepted"] is True and record["agreement_sha256"] == digest
                and timestamp.utcoffset() == timezone.utc.utcoffset(None))
    except (OSError, TypeError, ValueError, RecursionError):
        return False


def save_acceptance(path, digest):
    payload = {"agreement_sha256": digest, "accepted": True,
               "accepted_at": datetime.now(timezone.utc).isoformat()}
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as file:
            temporary = Path(file.name)
            json.dump(payload, file, indent=2)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def show_agreement(text, path, digest):
    import tkinter as tk
    from tkinter import messagebox, ttk

    from minesweeper.desktop.settings import ThemeName
    from minesweeper.desktop.theme import apply_theme

    root = tk.Tk()
    root.title(DIALOG_TITLE)
    icon = Path(__file__).parents[2] / "minesweeper" / "desktop" / "app.ico"
    if icon.is_file():
        root.iconbitmap(str(icon))
    root.geometry("760x540")
    root.minsize(510, 350)
    colors = apply_theme(ttk.Style(root), ThemeName.LIGHT)
    root.configure(background=colors.background)

    panel = ttk.Frame(root, padding=18)
    panel.pack(fill="both", expand=True)
    panel.columnconfigure(0, weight=1)
    panel.rowconfigure(2, weight=1)
    ttk.Label(panel, text=APP_NAME, font=("Segoe UI", 18, "bold")).grid(sticky="w")
    ttk.Label(panel, text="Review the Windows binary agreement and bundled licenses before playing.",
              style="Muted.TLabel", wraplength=460).grid(row=1, sticky="w", pady=(4, 12))
    reading = ttk.Frame(panel)
    reading.grid(row=2, sticky="nsew")
    reading.columnconfigure(0, weight=1)
    reading.rowconfigure(0, weight=1)
    content = tk.Text(reading, wrap="word", font=("Segoe UI", 10), padx=12, pady=10,
                      background=colors.surface, foreground=colors.text, relief="solid", borderwidth=1)
    scroll = ttk.Scrollbar(reading, orient="vertical", command=content.yview)
    content.configure(yscrollcommand=scroll.set)
    content.insert("1.0", text)
    content.configure(state="disabled")
    content.grid(row=0, column=0, sticky="nsew")
    scroll.grid(row=0, column=1, sticky="ns")
    actions = ttk.Frame(panel)
    actions.grid(row=3, sticky="e", pady=(12, 0))
    accepted = False

    def accept():
        nonlocal accepted
        try:
            save_acceptance(path, digest)
        except OSError:
            messagebox.showerror("Could not save acceptance",
                                 "The game needs a writable local application data folder to save your choice. "
                                 "Try again or select Decline to exit.", parent=root)
            return
        accepted = True
        root.destroy()

    ttk.Button(actions, text="Decline", command=root.destroy).pack(side="left", padx=(0, 8))
    ttk.Button(actions, text="Accept", command=accept, style="Accent.TButton").pack(side="left")
    root.protocol("WM_DELETE_WINDOW", root.destroy)
    content.focus_set()
    root.mainloop()
    return accepted


def require_acceptance(agreement):
    from tkinter import messagebox

    try:
        payload = agreement.read_bytes()
        text = payload.decode("utf-8")
        if not text.strip():
            raise ValueError("Empty agreement")
        path = record_path()
    except (OSError, ValueError):
        messagebox.showerror(DIALOG_TITLE, "The agreement or local application data could not be read. "
                             "Check that the ZIP was fully extracted and launch again.")
        return False
    digest = hashlib.sha256(payload).hexdigest()
    return has_accepted(path, digest) or show_agreement(text, path, digest)
