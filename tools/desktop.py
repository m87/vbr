import os
import platform
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
GODOT_VERSION = "4.7.2"
GODOT_RELEASE = f"{GODOT_VERSION}-stable"


def app_version():
    project = (ROOT / "game/project.godot").read_text(encoding="utf-8")
    match = re.search(r'^config/version="(\d+\.\d+(?:\.\d+)?)"$', project, re.MULTILINE)
    if not match:
        raise ValueError("Expected a numeric version in game/project.godot")
    return match[1]


def editor():
    return os.getenv("GODOT") or shutil.which("godot") or Path.home() / ".local/bin/godot"


def isolated_environment(folder):
    root = Path(folder)
    data = root / "data"
    data.mkdir(exist_ok=True)
    env = dict(os.environ, GODOT=str(editor()), VBR_PYTHON=sys.executable, PYTHONUTF8="1")
    if sys.platform == "win32":
        env.update(APPDATA=str(data), LOCALAPPDATA=str(root / "local"))
    elif sys.platform == "darwin":
        env["HOME"] = str(data)
    else:
        env.update(XDG_DATA_HOME=str(data), XDG_CACHE_HOME=str(root / "cache"), XDG_CONFIG_HOME=str(root / "config"))
    return env


@dataclass(frozen=True)
class Desktop:
    system: str
    arch: str
    editor_suffix: str
    template: str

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

    @property
    def resources(self):
        return Path("vbr.app/Contents/Resources" if self.system == "macOS" else ".")

    @property
    def helpers(self):
        return self.resources / "helpers" if self.system == "macOS" else Path(".")

    def template_path(self):
        if os.getenv("GODOT_TEMPLATE"):
            return Path(os.environ["GODOT_TEMPLATE"])
        if self.system == "macOS":
            data = Path.home() / "Library/Application Support"
        elif self.system == "Windows":
            data = Path(os.environ["APPDATA"])
        else:
            data = Path(os.getenv("XDG_DATA_HOME", Path.home() / ".local/share"))
        return data / "godot/export_templates" / f"{GODOT_VERSION}.stable" / self.template


def target(system=sys.platform, machine=platform.machine()):
    arch = machine.lower()
    if system == "linux" and arch == "x86_64":
        return Desktop("Linux", arch, "linux.x86_64.zip", "linux_release.x86_64")
    if system == "win32" and arch in ("amd64", "x86_64"):
        return Desktop("Windows", "x86_64", "win64.exe.zip", "windows_release_x86_64.exe")
    if system == "darwin" and arch in ("arm64", "x86_64"):
        return Desktop("macOS", arch, "macos.universal.zip", "macos.zip")
    raise SystemExit(f"Unsupported build host {system} {machine}")
