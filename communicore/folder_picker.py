"""Small, local native folder picker used by the dashboard."""
from __future__ import annotations

import json
import os
import subprocess
import sys

_TIMEOUT_SECONDS = 120
_EXIT_TK_MISSING = 10
_EXIT_NO_DISPLAY = 11

_ERROR_MESSAGES = {
    "tk-missing": "Python Tk support is unavailable. Enter the project folder path manually.",
    "no-display": "No desktop display is available for the folder picker. Enter the project folder path manually.",
    "timeout": "The folder picker timed out. Enter the project folder path manually.",
    "launch-failed": "The folder picker could not be opened. Enter the project folder path manually.",
    "invalid-output": "The folder picker returned an invalid selection.",
}

_PICKER_SCRIPT = f"""
import json
import sys
try:
    import tkinter as tk
    from tkinter import filedialog
except ModuleNotFoundError:
    sys.exit({_EXIT_TK_MISSING})

try:
    root = tk.Tk()
except tk.TclError:
    sys.exit({_EXIT_NO_DISPLAY})

root.withdraw()
root.attributes("-topmost", True)
root.update_idletasks()
selected = filedialog.askdirectory(parent=root, title="Choose a project folder", mustexist=True)
root.destroy()
print(json.dumps(selected or ""))
"""


class FolderPickerError(RuntimeError):
    """Structured error raised when the native folder picker cannot run."""

    def __init__(self, code: str, message: str | None = None) -> None:
        self.code = code
        super().__init__(message or _ERROR_MESSAGES.get(code, _ERROR_MESSAGES["launch-failed"]))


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
    except subprocess.TimeoutExpired:
        raise FolderPickerError("timeout") from None
    except OSError:
        raise FolderPickerError("launch-failed") from None
    if result.returncode == _EXIT_TK_MISSING:
        raise FolderPickerError("tk-missing")
    if result.returncode == _EXIT_NO_DISPLAY:
        raise FolderPickerError("no-display")
    if result.returncode != 0:
        raise FolderPickerError("launch-failed")
    try:
        selected = json.loads(result.stdout)
    except (TypeError, json.JSONDecodeError):
        raise FolderPickerError("invalid-output") from None
    if not isinstance(selected, str):
        raise FolderPickerError("invalid-output")
    return selected or None
