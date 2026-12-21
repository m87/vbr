import subprocess
import sys
import tempfile

from desktop import ROOT, editor, isolated_environment


def main():
    with tempfile.TemporaryDirectory() as folder:
        env = isolated_environment(folder)
        commands = [[editor(), "--headless", "--path", "game", "--script", f"../tests/{name}.gd"]
                    for name in ("ride", "window", "gpx", "bluetooth", "ble_recovery", "strava", "workout", "session", "photo")]
        commands.extend([[sys.executable, f"tests/{name}.py"] for name in (
            "test_ble", "test_ftms", "test_fit", "test_strava", "test_release")])
        if "--package" in sys.argv:
            commands.append([sys.executable, "tests/packaged.py"])
        for command in commands:
            print(command[-1], flush=True)
            result = subprocess.run(command, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, encoding="utf-8", timeout=120)
            print(result.stdout.strip())
            if result.returncode or "ERROR:" in result.stdout:
                raise SystemExit(1)


if __name__ == "__main__":
    main()
