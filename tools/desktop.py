import os
import platform
import re
import sys
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from vbr import __version__


def app_version():
    if os.getenv("GITHUB_EVENT_NAME") != "push" or os.getenv("GITHUB_REF_TYPE") != "tag":
        return __version__
    tag = os.getenv("GITHUB_REF_NAME", "")
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        raise SystemExit("Expected a release tag in the form vMAJOR.MINOR.PATCH, e.g. v0.1.0.")
    version = tag[1:]
    for part in version.split("."):
        if len(part) > 5 or int(part) > 65535 or str(int(part)) != part:
            raise SystemExit("Each version component must be 0–65535 without leading zeros.")
    return version


def isolated_environment(folder):
    root = Path(folder).resolve()
    env = os.environ.copy()
    for variable, name in {
        "HOME": "home", "USERPROFILE": "home", "APPDATA": "roaming", "LOCALAPPDATA": "local",
        "XDG_DATA_HOME": "data", "XDG_CACHE_HOME": "cache", "XDG_CONFIG_HOME": "config",
        "XDG_STATE_HOME": "state", "VBR_DATA_DIR": "data",
    }.items():
        path = root / name
        path.mkdir(parents=True, exist_ok=True)
        env[variable] = str(path)
    env.update(QT_QPA_PLATFORM="offscreen", PYTHONUTF8="1")
    return env


@dataclass(frozen=True)
class Desktop:
    system: str
    arch: str

    @property
    def name(self):
        return f"vbr-{self.system}-{self.arch}"

    @property
    def archive(self):
        return self.name + (".tar.gz" if self.system == "Linux" else ".zip")

    @property
    def program(self):
        if self.system == "macOS":
            return Path("vbr.app/Contents/MacOS/vbr")
        return Path("vbr.exe" if self.system == "Windows" else "vbr")


def target(system=sys.platform, machine=platform.machine()):
    arch = machine.lower()
    if system == "linux" and arch == "x86_64":
        return Desktop("Linux", arch)
    if system == "win32" and arch in ("amd64", "x86_64"):
        return Desktop("Windows", "x86_64")
    if system == "darwin" and arch in ("arm64", "x86_64"):
        return Desktop("macOS", arch)
    raise SystemExit(f"Unsupported build host {system} {machine}")
