"""The user's settings, and where the app keeps its files."""
import json
import logging
import os
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path

log = logging.getLogger(__name__)
DATA_DIR = Path(os.environ["APPDATA"], "CursorTeleport")
CONFIG_FILE = DATA_DIR / "config.json"
# PyInstaller puts bundled files in sys._MEIPASS; from source they're in the project folder.
FRAMES_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).parents[2]), "assets", "frames")


@dataclass
class Config:
    """config.default.json lists the same defaults, for people who edit the file by hand."""

    enabled: bool = True
    min_speed_px_s: float = 700
    cooldown_ms: float = 600
    skip_while_mouse_button_down: bool = True
    skip_when_foreground_fullscreen: bool = True
    speed_lines: bool = True
    effect_scale: float = 1.0
    slow_mo: bool = False
    hotkey_toggle: str = "Ctrl+Alt+T"
    start_with_windows: bool = False


_LIMITS = {"effect_scale": (0.5, 2)}  # bigger ink would need a lot of memory


def load(path: Path) -> Config:
    """Never fails: a damaged file is set aside, and a wrong value falls back to its default."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError("not a list of settings")
    except FileNotFoundError:
        return Config()
    except (ValueError, OSError) as e:
        log.warning("can't read %s, using defaults: %s", path, e)
        try:
            path.replace(path.with_name(path.name + ".bad"))
        except OSError as e:
            log.warning("can't set it aside: %s", e)
        return Config()
    good = {}
    for f in fields(Config):
        if f.name in data:
            if _valid(f.name, f.type, data[f.name]):
                good[f.name] = data[f.name]
            else:
                log.warning("ignoring %s = %r", f.name, data[f.name])
    return Config(**good)


def _valid(name, kind, value) -> bool:
    if kind is float:
        low, high = _LIMITS.get(name, (0, float("inf")))
        return type(value) in (int, float) and low <= value <= high  # also refuses NaN
    return type(value) is kind


def save(path: Path, cfg: Config) -> None:
    """Write a second file and swap it in, so a crash can't leave half a file."""
    new = path.with_name(path.name + ".new")
    new.write_text(json.dumps(asdict(cfg), indent=2), encoding="utf-8")
    new.replace(path)
