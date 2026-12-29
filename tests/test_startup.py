import pytest

from communicore import cli, config
from communicore.api import ROOT


@pytest.mark.parametrize(
    ("choice", "filename"),
    [("classic", "agents.roster.json"), ("pavilion", "agents.pavilion.roster.json"), ("basil", "agents.basil.roster.json")],
)
def test_builtin_rosters_are_available_outside_checkout(tmp_path, choice, filename):
    roster_path = config.builtin_roster(choice, ROOT)
    assert roster_path == ROOT / filename
    assert roster_path.is_file()


@pytest.mark.parametrize(
    ("choice", "filename"),
    [("classic", "agents.roster.json"), ("pavilion", "agents.pavilion.roster.json"), ("basil", "agents.basil.roster.json")],
)
def test_wizard_resolves_builtin_rosters_and_assets_for_custom_config_dir(
    tmp_path, monkeypatch, choice, filename
):
    answers = iter(["", "", str(tmp_path), "127.0.0.1", "4751", "90", "40",
                    "true", "true"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))
    config_path = tmp_path / "nested" / "config.toml"
    config_path.parent.mkdir()
    config_path.write_text(f"[paths]\nroster = '{ROOT / filename}'\n", encoding="utf8")
    loaded = config.init(config_path)
    assert loaded.roster == ROOT / filename
    assert loaded.avatars == ROOT / "assets" / "avatars"
    assert loaded.workspaces == [tmp_path.resolve()]
    assert loaded.port == 4751


def test_wizard_keeps_custom_relative_roster_relative_to_config(tmp_path, monkeypatch):
    answers = iter(["", "", str(tmp_path), "127.0.0.1", "4747", "120", "100",
                    "true", "true"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))
    source = tmp_path / "settings" / "config.toml"
    source.parent.mkdir()
    source.write_text("[paths]\nroster = 'custom.json'\navatars = 'assets'\n", encoding="utf8")
    loaded = config.init(source)
    assert loaded.roster == tmp_path / "settings" / "custom.json"
    assert loaded.avatars == tmp_path / "settings" / "assets"


@pytest.mark.parametrize(
    ("choice", "filename"),
    [("classic", "agents.roster.json"), ("pavilion", "agents.pavilion.roster.json"), ("basil", "agents.basil.roster.json")],
)
def test_cli_roster_override_is_runtime_only(tmp_path, monkeypatch, choice, filename):
    base = config.load(ROOT / "config.example.toml")
    seen = {}
    monkeypatch.setattr("sys.argv", ["communicore", "serve", "--config", str(ROOT / "config.example.toml"),
                                    "--roster", choice])
    monkeypatch.setattr(cli.config, "load", lambda _path: base)
    def load_roster(settings):
        seen["roster"] = settings.roster
        return [{"id": "01"}]

    monkeypatch.setattr(cli.roster, "load", load_roster)
    monkeypatch.setattr(cli.doctor, "check", lambda _settings: [])
    monkeypatch.setattr(cli, "serve", lambda settings, *_args: seen.setdefault("runtime", settings.roster))
    monkeypatch.setattr(cli, "build", lambda: None)
    assert cli.main() == 0
    assert seen["roster"] == ROOT / filename
    assert seen["runtime"] == ROOT / filename
    assert base.roster == ROOT / "agents.roster.json"


def test_cli_rejects_unknown_builtin_without_overwriting_config(tmp_path, monkeypatch):
    config_file = tmp_path / "config.toml"
    config_file.write_text("sentinel", encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["communicore", "serve", "--config", str(config_file), "--roster", "missing"])
    with pytest.raises(SystemExit) as error:
        cli.main()
    assert error.value.code == 2
    assert config_file.read_text(encoding="utf-8") == "sentinel"
