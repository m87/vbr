import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from test_fit import decode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from desktop import ROOT, editor, isolated_environment, target


def unpack(work, desktop):
    archive = ROOT / "dist" / desktop.archive
    package = work / desktop.name
    if desktop.system == "macOS":
        subprocess.run(["ditto", "-x", "-k", archive, work], check=True)
        subprocess.run(["codesign", "--verify", "--strict", package / "vbr.app"], check=True)
        subprocess.run(["lipo", package / desktop.program, "-verify_arch", desktop.arch], check=True)
    elif desktop.system == "Linux":
        shutil.unpack_archive(archive, work, filter="data")
    else:
        shutil.unpack_archive(archive, work)
    for path in ["README.md", "licenses/Godot.txt", "licenses/Python.txt", desktop.resources / "vbr.pck"]:
        assert (package / path).stat().st_size > 0
    readme = (package / "README.md").read_text(encoding="utf-8")
    screenshots = set(re.findall(r"\((docs/screenshots/[^)]+)\)", readme))
    assert screenshots == {path.relative_to(package).as_posix() for path in (package / "docs/screenshots").glob("*.png")}
    for path in screenshots:
        assert (package / path).read_bytes() == (ROOT / path).read_bytes()
    for path in package.rglob("*"):
        assert path.suffix.lower() not in {".jsonl", ".fit", ".gpx", ".tcx", ".cred", ".log"}, path.name
        assert path.name not in {"settings.cfg", ".env", "export_credentials.cfg"}, path.name
    return package


def run(work):
    garmin = "--garmin" in sys.argv
    trainer = "--direto" in sys.argv or garmin
    desktop = target()
    package = unpack(work, desktop)
    program = package / desktop.program
    fit = work / "Save test.fit"
    env = isolated_environment(work)
    env.update(VBR_OUTPUT=fit.as_posix(), VBR_TEST_DIRETO="1" if trainer else "0",
               VBR_SHOTS="", VBR_TEST_GARMIN="1" if garmin else "0")
    game = work / "game"
    shutil.copytree(ROOT / "game", game, ignore=shutil.ignore_patterns(".godot"))
    (work / "tools").mkdir()
    shutil.copy(ROOT / "tools/classes.cfg", work / "tools")
    shutil.copy(ROOT / "tools/pack.gd", work / "tools")
    shutil.copy(ROOT / "tests/training.gd", game)
    scene = game / "main.tscn"
    scene.write_text(scene.read_text().replace("res://main.gd", "res://training.gd"))
    subprocess.run([program, "--headless", "--quit-after", "3", "--log-file", work / "startup.log"],
                   cwd=work, env=env, check=True, timeout=30)
    subprocess.run([editor(), "--headless", "--path", game, "--script", "../tools/pack.gd", "--",
                    package / desktop.resources / "vbr.pck"], cwd=work, env=env, check=True, timeout=30)
    if desktop.system == "macOS":
        subprocess.run(["codesign", "--force", "--sign", "-", "--timestamp=none", package / "vbr.app"], check=True)
    args = [program, "--audio-driver", "Dummy", "--log-file", work / "ride.log"]
    if "--window" in sys.argv:
        if not trainer:
            shots = ROOT / "build/shots"
            shots.mkdir(parents=True, exist_ok=True)
            env["VBR_SHOTS"] = str(shots)
    else:
        args.append("--headless")
    subprocess.run(args, cwd=work, env=env, check=True, timeout=190 if garmin else 85)
    records = decode(fit)
    assert [row["event_type"] for kind, row in records if kind=="event"] == ["start","stop_all","start","stop_all"]
    samples = [row for kind, row in records if kind=="record"]
    assert samples and all("heart_rate" not in row for _, row in records)
    assert not any("position" in key or "serial" in key for _, row in records for key in row)
    session = next(row for kind, row in records if kind=="session")
    assert session["total_elapsed_time"] >= session["total_timer_time"] + 1
    log = next((work / "data").rglob("*.jsonl"))
    journal = [json.loads(line) for line in log.read_text().splitlines()]
    end = journal[-1]
    assert abs(session["total_distance"]-end["distance"]) < 0.01
    assert abs(session["total_timer_time"]-end["active"]) < 0.002
    if garmin or not trainer:
        with_hr = decode(work / "hr.fit")
        observed = [s.get("heart_rate") for kind, s in with_hr if kind=="record"]
        rows = [s for s in journal if s["kind"]=="record"]
        assert len(observed)==len(samples)
        assert observed==[s["heart_rate_bpm"] if 1 <= s.get("heart_rate_bpm", 0) <= 254 else None for s in rows]
        assert any(s.get("heart_rate_source")=="HR" for s in rows)
        assert any(s.get("heart_rate_source")!="HR" for s in rows)
        assert not any("position" in key or "serial" in key for _, row in with_hr for key in row)
        print("Matching heart rate samples in FIT and log", sum(v is not None for v in observed))
    print("FIT without heart rate passed, sample count",len(samples))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="vbr test ") as folder:
        run(Path(folder))
