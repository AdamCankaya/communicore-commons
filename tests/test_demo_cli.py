import pytest

from communicore import cli


@pytest.mark.parametrize("command", ["demo", "replay"])
def test_demo_ignores_live_config(command, monkeypatch, capsys):
    calls = []
    monkeypatch.setattr("sys.argv", ["communicore", command, "--open", "--roster", "basil"])
    monkeypatch.setattr(cli, "build", lambda: calls.append("build"))
    monkeypatch.setattr(cli, "serve", lambda *args: calls.append(args))
    monkeypatch.setattr(cli.doctor, "check", lambda _: pytest.fail("live checks in demo"))
    assert cli.main() == 0
    build, (settings, directory, demo, open_browser) = calls
    assert build == "build" and demo and open_browser
    assert settings.source == cli.ROOT / "config.example.toml"
    assert settings.roster.name == "agents.basil.roster.json"
    assert "Demo Mode - simulated activity" in capsys.readouterr().out
