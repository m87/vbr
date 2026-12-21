import hashlib
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from desktop import GODOT_RELEASE, ROOT, app_version, target


def verify(path):
    checksums = (ROOT / "tools/godot.sha512").read_text(encoding="ascii").splitlines()
    expected = {name: checksum for checksum, name in (line.split() for line in checksums)}
    with path.open("rb") as source:
        actual = hashlib.file_digest(source, "sha512").hexdigest()
    if actual != expected.get(path.name):
        raise ValueError(f"Unexpected SHA-512 for {path.name}")


def download(folder, suffix):
    path = folder / f"Godot_v{GODOT_RELEASE}_{suffix}"
    url = f"https://github.com/godotengine/godot-builds/releases/download/{GODOT_RELEASE}/{path.name}"
    subprocess.run(["curl", "--fail", "--location", "--silent", "--show-error", "--retry", "3",
                    "--output", path, url], check=True)
    verify(path)
    return path


def extract(archive, member, destination):
    with zipfile.ZipFile(archive) as source, source.open(member) as file, destination.open("wb") as out:
        shutil.copyfileobj(file, out, length=1024 * 1024)


def install(folder, desktop):
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        editor_zip = download(Path(temp), desktop.editor_suffix)
        if desktop.system == "macOS":
            subprocess.run(["ditto", "-x", "-k", editor_zip, folder], check=True)
            editor = folder / "Godot.app/Contents/MacOS/Godot"
        else:
            editor = folder / ("godot.exe" if desktop.system == "Windows" else "godot")
            extract(editor_zip, editor_zip.stem, editor)
            editor.chmod(0o755)
        if not editor.is_file():
            raise FileNotFoundError(editor)
        archive = download(Path(temp), "export_templates.tpz")
        template = folder / desktop.template
        extract(archive, "templates/" + desktop.template, template)
    return editor, template


def check_tag():
    if os.getenv("GITHUB_EVENT_NAME") == "push" and os.getenv("GITHUB_REF_TYPE") == "tag":
        expected = "v" + app_version()
        if os.getenv("GITHUB_REF_NAME") != expected:
            raise SystemExit(f"The tag must match game/project.godot ({expected}).")


def main():
    check_tag()
    desktop = target()
    folder = Path(tempfile.mkdtemp(dir=os.environ["RUNNER_TEMP"]))
    editor, template = install(folder, desktop)
    with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as env:
        print(f"GODOT={editor}", file=env)
        print(f"GODOT_TEMPLATE={template}", file=env)


if __name__ == "__main__":
    main()
