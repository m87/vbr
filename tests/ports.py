import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def children(parent):
    found = {parent}
    todo = [parent]
    while todo:
        pid = todo.pop()
        for path in Path(f"/proc/{pid}/task").glob("*/children"):
            try:
                new = set(map(int, path.read_text().split())) - found
            except FileNotFoundError:
                continue
            todo.extend(new)
            found.update(new)
    return found


def check_ports(pid, stage):
    procs = children(pid)
    ports = subprocess.check_output(["ss", "-lntup"], text=True)
    assert all(f"pid={p}," not in ports for p in procs), stage
    print(stage, len(procs), "processes with no listening ports")
    return procs


def smoke(exe, mode, folder):
    env = dict(os.environ, XDG_DATA_HOME=folder, XDG_CONFIG_HOME=folder, XDG_CACHE_HOME=folder)
    args = [exe, "--audio-driver", "Dummy", "--max-fps", "60", "--quit-after", "330"]
    with subprocess.Popen(args, env=env) as process:
        time.sleep(1.3)
        seen = check_ports(process.pid, "Start")
        windows = subprocess.check_output(["xdotool", "search", "--onlyvisible", "--pid", str(process.pid)], text=True)
        target = windows.strip().splitlines()[-1]
        keys = ["Tab"] * {"Scanning": 5, "Ride": 6, "Strava settings": 4}[mode] + ["Return"]
        if mode == "Ride":
            keys += ["space", "v"]
        subprocess.run(["xdotool", "key", "--window", target, "--delay", "100", *keys], check=True)
        time.sleep(1)
        running = check_ports(process.pid, mode)
        seen.update(running)
        if mode != "Ride":
            expected = "ble" if mode == "Scanning" else "export_fit"
            assert expected in {Path(f"/proc/{pid}/comm").read_text().strip() for pid in running}, expected
        assert process.wait(timeout=12) == 0
    time.sleep(0.6)
    assert not any(Path(f"/proc/{pid}").exists() for pid in seen)
    print("All processes exited")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as test_folder:
        smoke(sys.argv[1], "Ride", test_folder)
        if "--scan" in sys.argv:
            smoke(sys.argv[1], "Scanning", test_folder)
        if "--strava" in sys.argv:
            smoke(sys.argv[1], "Strava settings", test_folder)
