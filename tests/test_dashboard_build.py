import pytest

from communicore import launcher


def test_release_stamp_survives_extraction_but_not_source_changes(tmp_path, monkeypatch):
    ui = tmp_path / "frontend"
    web = ui / "dist/communicore/browser"
    web.mkdir(parents=True)
    source = ui / "package.json"
    source.write_text("{}")
    for name in ("index.html", "main-1.js", "styles-1.css"):
        (web / name).touch()
    monkeypatch.setattr(launcher, "ROOT", tmp_path)
    monkeypatch.setattr(launcher, "WEB", web)
    monkeypatch.setattr(launcher.shutil, "which", lambda _: None)
    launcher.build()
    source.touch()
    launcher.build()
    source.write_text('{"changed": true}')
    with pytest.raises(RuntimeError, match="Node"):
        launcher.build()


def test_npm_retries_are_bounded(tmp_path, monkeypatch):
    (tmp_path / "frontend").mkdir()
    monkeypatch.setattr(launcher, "ROOT", tmp_path)
    monkeypatch.setattr(launcher, "WEB", tmp_path / "missing")
    monkeypatch.setattr(launcher.shutil, "which", lambda cmd: cmd)
    monkeypatch.setattr(launcher.subprocess, "check_output", lambda *a, **kw: "v24.16.0")
    calls = []
    monkeypatch.setattr(launcher.subprocess, "call", lambda args, cwd: calls.append(args) or 1)
    monkeypatch.setattr(launcher.time, "sleep", lambda _: None)
    with pytest.raises(RuntimeError, match="ci failed after 3 attempts"):
        launcher.build()
    assert calls == [["npm.cmd", "ci"]] * 3
