import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtGui import QImage

from test_fit import decode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from desktop import ROOT, app_version, isolated_environment, target


def unpack(work, desktop):
    archive = ROOT / "dist" / desktop.archive
    package = work / desktop.name
    if desktop.system == "macOS":
        subprocess.run(["ditto", "-x", "-k", archive, work], check=True)
        info = plistlib.loads((package / "vbr.app/Contents/Info.plist").read_bytes())
        assert info["CFBundleShortVersionString"] == info["CFBundleVersion"] == app_version()
        subprocess.run(["codesign", "--verify", "--deep", "--strict", package / "vbr.app"], check=True)
        subprocess.run(["lipo", package / desktop.program, "-verify_arch", desktop.arch], check=True)
    elif desktop.system == "Linux":
        shutil.unpack_archive(archive, work, filter="data")
    else:
        shutil.unpack_archive(archive, work)
        from PyInstaller.utils.win32.versioninfo import read_version_info_from_executable

        info = read_version_info_from_executable(str(package / desktop.program))
        strings = {item.name: item.val for item in info.kids[0].kids[0].kids}
        assert strings["FileVersion"] == strings["ProductVersion"] == app_version()
    for path in ["README.md", "licenses/MIT.txt", "licenses/Lato.txt", "licenses/Python.txt",
                 "licenses/GPL-3.txt", "licenses/LGPL-3.txt", desktop.program]:
        assert (package / path).stat().st_size > 0
    readme = (package / "README.md").read_text(encoding="utf-8")
    screenshots = set(re.findall(r"\((docs/screenshots/[^)]+)\)", readme))
    assert screenshots <= {path.relative_to(package).as_posix() for path in (package / "docs/screenshots").glob("*.png")}
    for path in screenshots:
        assert (package / path).read_bytes() == (ROOT / path).read_bytes()
    for path in package.rglob("*"):
        assert path.suffix.lower() not in {".jsonl", ".fit", ".gpx", ".tcx", ".cred", ".log"}, path.name
        assert path.name not in {"settings.cfg", ".env", "export_credentials.cfg"}, path.name
    return package


def run(work):
    desktop = target()
    package = unpack(work, desktop)
    output = work / "self test"
    output.mkdir()
    env = isolated_environment(work)
    for key in ("GITHUB_EVENT_NAME", "GITHUB_REF_TYPE", "GITHUB_REF_NAME"):
        env.pop(key, None)
    subprocess.run([package / desktop.program, "--self-test", output], cwd=output, env=env, check=True, timeout=90)
    actual = (output / "version.txt").read_text(encoding="ascii")
    assert actual == app_version(), f"Packaged vbr version {actual!r} does not match {app_version()!r}"
    image = QImage(str(output / "widget.png"))
    assert not image.isNull(), "Expected a readable widget screenshot"
    [summary] = (output / "summaries").glob("*.jpg")
    assert not QImage(str(summary)).isNull(), "Expected a readable ride summary"
    records = decode(output / "test.fit")
    assert records[0][0] == "file_id" and records[0][1]["type"] == "activity"
    assert [kind for kind, _ in records[-3:]] == ["lap", "session", "activity"]
    events = [row["event_type"] for kind, row in records if kind == "event"]
    assert events == ["start", "stop_all", "start", "stop_all"]
    samples = [row for kind, row in records if kind == "record"]
    assert any(row.get("power", 0) > 0 for row in samples)
    assert not any("heart_rate" in key or "position" in key for _, row in records for key in row)
    session = records[-2][1]
    assert session["sport"] == "cycling" and session["sub_sport"] == "virtual_activity"
    assert session["total_elapsed_time"] > session["total_timer_time"] > 0


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="vbr test ") as folder:
        run(Path(folder))
