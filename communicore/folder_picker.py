"""Small, local native folder picker used by the dashboard."""
from __future__ import annotations

import json
import os
import subprocess
import sys

_TIMEOUT_SECONDS = 120
_PICKER_SCRIPT = """
import json
import tkinter as tk
from tkinter import filedialog

root = tk.Tk()
root.withdraw()
root.attributes("-topmost", True)
root.update_idletasks()
selected = filedialog.askdirectory(parent=root, title="Choose a project folder", mustexist=True)
root.destroy()
print(json.dumps(selected or ""))
"""


def choose_folder() -> str | None:
    """Show a native folder dialog and return its absolute path, or None."""
    options: dict[str, object] = {
        "capture_output": True,
        "check": False,
        "text": True,
        "timeout": _TIMEOUT_SECONDS,
    }
    if os.name == "nt":
        # Suppress the helper's console window. The Tk dialog remains visible.
        options["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-c", _PICKER_SCRIPT],
            **options,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError("The folder picker could not be opened.") from None
    if result.returncode != 0:
        raise RuntimeError("The folder picker could not be opened.")
    try:
        selected = json.loads(result.stdout)
    except (TypeError, json.JSONDecodeError):
        raise RuntimeError("The folder picker returned an invalid selection.") from None
    if not isinstance(selected, str):
        raise RuntimeError("The folder picker returned an invalid selection.")
    return selected or None
