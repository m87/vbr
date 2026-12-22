import argparse
import subprocess
import sys
import tempfile

from desktop import ROOT, isolated_environment


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        env = isolated_environment(folder)
        subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                       cwd=ROOT, env=env, check=True)
        if args.package:
            subprocess.run([sys.executable, "tests/packaged.py"], cwd=ROOT, env=env, check=True)


if __name__ == "__main__":
    main()
