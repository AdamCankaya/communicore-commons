import json
import os
import subprocess
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from communicore import folder_picker


def test_returns_selected_folder_and_uses_bounded_python_helper():
    with patch.object(folder_picker.subprocess, "run",
                      return_value=SimpleNamespace(returncode=0, stdout=json.dumps(r"C:\work"))) as run:
        assert folder_picker.choose_folder() == r"C:\work"

    command = run.call_args.args[0]
    options = run.call_args.kwargs
    assert command[:3] == [folder_picker.sys.executable, "-I", "-c"]
    assert "askdirectory" in command[3]
    assert "mustexist=True" in command[3]
    assert "topmost" in command[3]
    assert options["timeout"] == folder_picker._TIMEOUT_SECONDS
    assert options["capture_output"] is True
    if os.name == "nt":
        assert options["creationflags"] == subprocess.CREATE_NO_WINDOW


def test_cancel_returns_none():
    with patch.object(folder_picker.subprocess, "run",
                      return_value=SimpleNamespace(returncode=0, stdout='""')):
        assert folder_picker.choose_folder() is None


@pytest.mark.parametrize("failure,pattern", [
    (OSError("private system details"), "could not be opened"),
    (subprocess.TimeoutExpired("picker", 120), "timed out"),
])
def test_launch_failures_hide_details(failure, pattern):
    with patch.object(folder_picker.subprocess, "run", side_effect=failure):
        with pytest.raises(RuntimeError, match=pattern) as error:
            folder_picker.choose_folder()
    assert "private system details" not in str(error.value)


def test_child_error_is_generic():
    with patch.object(folder_picker.subprocess, "run",
                      return_value=SimpleNamespace(returncode=1, stdout="secret traceback")):
        with pytest.raises(RuntimeError, match="could not be opened") as error:
            folder_picker.choose_folder()
    assert "secret traceback" not in str(error.value)


@pytest.mark.parametrize("stdout", ["bad json", "null", "[]", "42"])
def test_malformed_output_is_rejected(stdout):
    with patch.object(folder_picker.subprocess, "run",
                      return_value=SimpleNamespace(returncode=0, stdout=stdout)):
        with pytest.raises(folder_picker.FolderPickerError, match="invalid selection") as error:
            folder_picker.choose_folder()
    assert error.value.code == "invalid-output"


@pytest.mark.parametrize("returncode,code,text", [
    (folder_picker._EXIT_TK_MISSING, "tk-missing", "Tk support is unavailable"),
    (folder_picker._EXIT_NO_DISPLAY, "no-display", "No desktop display"),
])
def test_structured_picker_error_codes(returncode, code, text):
    with patch.object(folder_picker.subprocess, "run",
                      return_value=SimpleNamespace(returncode=returncode, stdout="")):
        with pytest.raises(folder_picker.FolderPickerError, match=text) as error:
            folder_picker.choose_folder()
    assert error.value.code == code


def test_timeout_error_code():
    with patch.object(folder_picker.subprocess, "run", side_effect=subprocess.TimeoutExpired("picker", 120)):
        with pytest.raises(folder_picker.FolderPickerError, match="timed out") as error:
            folder_picker.choose_folder()
    assert error.value.code == "timeout"
