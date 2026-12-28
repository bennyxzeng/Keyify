import json

import pytest

import config


@pytest.fixture(autouse=True)
def temp_config(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "APPDATA_DIR", str(tmp_path))
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.json"))
    return tmp_path / "config.json"


def test_first_run_creates_a_file_with_defaults(temp_config):
    assert config.load_config() == config.DEFAULT_CONFIG
    assert temp_config.exists()


def test_saved_settings_survive_and_missing_ones_are_filled_in(temp_config):
    temp_config.write_text(json.dumps({"client_id": "abc", "keybinds": {"next_track": "f9"}}))
    loaded = config.load_config()
    assert loaded["client_id"] == "abc"
    assert loaded["keybinds"]["next_track"] == "f9"
    assert loaded["keybinds"]["play_pause"] == "control+alt+space"


def test_corrupted_file_falls_back_to_defaults(temp_config):
    temp_config.write_text("{not json")
    assert config.load_config() == config.DEFAULT_CONFIG
    assert json.loads(temp_config.read_text()) == config.DEFAULT_CONFIG


def test_resetting_keybinds_keeps_other_settings():
    settings = config.load_config()
    settings["client_id"] = "abc"
    settings["keybinds"]["next_track"] = "f9"
    config.reset_keybinds_to_default(settings)
    assert settings["client_id"] == "abc"
    assert settings["keybinds"] == config.DEFAULT_CONFIG["keybinds"]


def test_old_client_secret_is_removed_from_disk(temp_config):
    temp_config.write_text(json.dumps({"client_id": "abc", "client_secret": "hunter2"}))
    loaded = config.load_config()
    assert loaded["client_id"] == "abc"
    assert "client_secret" not in loaded
    assert "hunter2" not in temp_config.read_text()


def test_unwritable_old_file_does_not_stop_keyify_from_starting(temp_config, monkeypatch):
    temp_config.write_text(json.dumps({"client_id": "abc", "client_secret": "hunter2"}))

    def locked(settings):
        raise PermissionError()

    monkeypatch.setattr(config, "save_config", locked)
    assert config.load_config()["client_id"] == "abc"
