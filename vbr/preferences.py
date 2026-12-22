import configparser
import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile

from .limits import MAX_VALUE, Limit


@dataclass
class Settings:
    folder: Path
    layout: str = "card"
    corner: str = "Top right"
    position: list = field(default_factory=list)
    opacity: int = 100
    scale: int = 100
    mass: int = 85
    ftp: int = 0
    ceiling: int = 250
    intensity: int = 100
    minutes: int = 0
    open_metres: int = 0
    freeride_kind: str = "lap"
    freeride_value: int = 0
    workout_id: str = "tempo"
    custom: list = field(default_factory=lambda: [[180, 55], [120, 90], [60, 55], [120, 90], [120, 50]])

    @classmethod
    def load(cls, folder):
        settings = cls(Path(folder))
        try:
            prefs = json.loads((settings.folder / "widget.json").read_text(encoding="utf-8"))
            if not isinstance(prefs, dict):
                return settings
        except FileNotFoundError:
            prefs = legacy(settings.folder)
        except (OSError, ValueError):
            return settings
        for key, (low, high) in {"ftp": (0, 1000), "ceiling": (50, 800), "intensity": (50, 120),
                                 "mass": (35, 250), "minutes": (0, MAX_VALUE // 60),
                                 "open_metres": (0, MAX_VALUE), "opacity": (50, 100),
                                 "scale": (80, 160)}.items():
            value = prefs.get(key)
            if type(value) is int and low <= value <= high:
                setattr(settings, key, value)
        if prefs.get("layout") in ("card", "strip"):
            settings.layout = prefs["layout"]
        if prefs.get("corner") in ("Top left", "Top right", "Bottom left", "Bottom right"):
            settings.corner = prefs["corner"]
        position = prefs.get("position")
        if isinstance(position, list) and len(position) == 2 and all(type(n) is int and abs(n) < 100000 for n in position):
            settings.position = position
        if valid_intervals(prefs.get("custom")):
            settings.custom = prefs["custom"]
        if isinstance(prefs.get("workout_id"), str) and prefs["workout_id"]:
            settings.workout_id = prefs["workout_id"]
        try:
            if "freeride_kind" in prefs:
                goal = Limit(prefs["freeride_kind"], prefs.get("freeride_value", 0))
            else:
                minutes = prefs.get("freeride_minutes", prefs.get("minutes"))
                if type(minutes) is int and minutes > 0:
                    goal = Limit("time", minutes * 60)
                elif minutes == -1:
                    goal = Limit("open")
                else:
                    goal = Limit("lap")
            if goal.kind in ("lap", "open", "time", "distance"):
                settings.freeride_kind = goal.kind
                settings.freeride_value = goal.value
        except (ValueError, TypeError):
            pass
        return settings

    def open_limit(self):
        if self.open_metres:
            return Limit("distance", self.open_metres)
        return Limit("time", self.minutes * 60) if self.minutes else Limit("open")

    def freeride_limit(self):
        return Limit(self.freeride_kind, self.freeride_value)

    def save(self):
        path = self.folder / "widget.json"
        data = asdict(self)
        del data["folder"]
        temp = None
        try:
            self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            with NamedTemporaryFile("w", dir=self.folder, delete=False, encoding="utf-8") as file:
                temp = Path(file.name)
                json.dump(data, file)
            os.replace(temp, path)
        except OSError:
            return False
        finally:
            if temp and temp.exists():
                temp.unlink(missing_ok=True)
        return True


def valid_intervals(blocks):
    return isinstance(blocks, list) and 1 <= len(blocks) <= 40 and all(
        isinstance(block, list) and len(block) == 2 and all(type(n) is int for n in block)
        and 15 <= block[0] <= 3600 and 20 <= block[1] <= 180 for block in blocks
    )


def legacy(folder):
    config = configparser.ConfigParser(interpolation=None)
    try:
        found = config.read(folder / "settings.cfg", encoding="utf-8")
        if not found and folder.name == "vbr":
            found = config.read(folder.parent / "mountain-pass/settings.cfg", encoding="utf-8")
            if not found:
                config.read(folder.parent / "przelecz/ustawienia.cfg", encoding="utf-8")
                return {"mass": config.getint("jazda", "masa", fallback=85)}
    except (OSError, configparser.Error, ValueError):
        return {}
    result = {}
    for key in ("mass", "ftp", "ceiling", "intensity", "freeride_minutes", "custom",
                "freeride_kind", "freeride_value", "workout_id"):
        try:
            raw = config.get("ride" if key == "mass" else "power", key, fallback=None)
            if raw is not None:
                result[key] = json.loads(raw)
        except ValueError:
            pass
    return result
