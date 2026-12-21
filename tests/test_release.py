import os
import plistlib
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import build
import setup_godot
from desktop import GODOT_RELEASE, ROOT, app_version, target


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name)

    def test_release_tag(self):
        version = "v" + app_version()
        with patch.dict(os.environ, GITHUB_EVENT_NAME="push", GITHUB_REF_TYPE="tag", GITHUB_REF_NAME=version):
            setup_godot.check_tag()
            os.environ["GITHUB_REF_NAME"] = version + "-wrong"
            with self.assertRaises(SystemExit):
                setup_godot.check_tag()

    def test_workflow_assets(self):
        desktops = [target("linux", "x86_64"), target("win32", "AMD64"),
                    target("darwin", "arm64"), target("darwin", "x86_64")]
        workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
        files = {desktop.archive for desktop in desktops}
        self.assertEqual(len(files), 4)
        self.assertEqual(set(re.findall(r"archive: (vbr-\S+)", workflow)), files)
        self.assertEqual(set(re.search(r"packages=\(([^)]+)\)", workflow)[1].split()), files)
        sums = (ROOT / "tools/godot.sha512").read_text(encoding="ascii")
        suffixes = {desktop.editor_suffix for desktop in desktops} | {"export_templates.tpz"}
        for suffix in suffixes:
            name = f"Godot_v{GODOT_RELEASE}_{suffix}"
            self.assertIn(name, sums)
            path = self.work / name
            path.write_bytes(b"corrupt download")
            with self.assertRaises(ValueError):
                setup_godot.verify(path)

    def test_windows_package(self):
        desktop = target("win32", "AMD64")
        stage = self.work / desktop.name
        stage.mkdir()
        (stage / desktop.program).write_bytes(b"application")
        (stage / desktop.resources / "vbr.pck").write_bytes(b"pack")
        (self.work / "settings.cfg").write_bytes(b"private")
        archive = self.work / desktop.archive
        build.archive_package(desktop, stage, archive)
        with zipfile.ZipFile(archive) as package:
            self.assertEqual({name for name in package.namelist() if not name.endswith("/")},
                             {f"{desktop.name}/vbr.exe", f"{desktop.name}/vbr.pck"})

    def test_mac_bundle(self):
        desktop = target("darwin", "arm64")
        contents = self.work / "vbr.app/Contents"
        (contents / "Resources").mkdir(parents=True)
        template = self.work / desktop.template
        with zipfile.ZipFile(template, "w") as archive:
            archive.writestr("macos_template.app/Contents/MacOS/godot_macos_release.universal", b"universal")

        def command(args, check):
            if args[0] == "lipo":
                self.assertEqual(args[2:4], ["-thin", "arm64"])
                args[-1].write_bytes(args[1].read_bytes())

        with patch.object(build.subprocess, "run", side_effect=command), patch.object(build, "mac_icon", return_value=b"icon"):
            build.install_program(desktop, template, self.work, self.work)
        info = plistlib.loads((contents / "Info.plist").read_bytes())
        self.assertEqual(info["CFBundleShortVersionString"], app_version())
        self.assertTrue(info["NSBluetoothAlwaysUsageDescription"])
        self.assertEqual(info["CFBundleExecutable"], desktop.program.name)
        self.assertTrue((self.work / desktop.program).is_file())
        self.assertTrue((self.work / desktop.resources / info["CFBundleIconFile"]).is_file())


if __name__ == "__main__":
    unittest.main()
