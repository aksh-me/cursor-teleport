import json
from dataclasses import asdict
from pathlib import Path

import pytest

from cursor_teleport.config import Config, load, save


@pytest.fixture
def path(tmp_path):
    return tmp_path / "config.json"


def test_defaults_match_the_default_file():
    shipped = json.loads((Path(__file__).parents[1] / "config.default.json").read_text())
    assert shipped == asdict(Config())


def test_no_file_means_defaults(path):
    assert load(path) == Config()
    assert not path.exists()


def test_saved_settings_come_back(path):
    changed = Config(enabled=False, effect_scale=1.35, start_with_windows=True)
    save(path, changed)
    assert load(path) == changed
    assert [p.name for p in path.parent.iterdir()] == ["config.json"]


@pytest.mark.parametrize("content", [b"{oops", b"", b"[1, 2]", b"\xff\xfe\x00"])
def test_damaged_config_falls_back_and_is_kept(path, content):
    path.write_bytes(content)
    assert load(path) == Config()
    assert path.with_name("config.json.bad").read_bytes() == content
    assert not path.exists()


@pytest.mark.parametrize("name,bad", [
    ("enabled", "yes"), ("enabled", 1), ("min_speed_px_s", "fast"), ("min_speed_px_s", True),
    ("min_speed_px_s", -5), ("cooldown_ms", None), ("effect_scale", 50), ("effect_scale", 0),
    ("effect_scale", float("nan")), ("hotkey_toggle", 7),
])
def test_wrong_value_falls_back_for_that_value_only(path, name, bad):
    path.write_text(json.dumps({name: bad, "speed_lines": False}))
    assert load(path) == Config(speed_lines=False)


def test_unknown_keys_are_ignored(path):
    path.write_text('{"colour": "red", "cooldown_ms": 900}')
    assert load(path) == Config(cooldown_ms=900)


def test_file_saved_by_notepad_with_a_bom_works(path):
    path.write_text('{"cooldown_ms": 900}', encoding="utf-8-sig")
    assert load(path).cooldown_ms == 900
