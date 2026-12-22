import os
import plistlib
import re
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import build
from desktop import ROOT, app_version, isolated_environment, target


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name)

    def test_pushed_tag_is_the_build_version(self):
        source = (ROOT / "vbr/VERSION").read_bytes()
        with patch.dict(os.environ, GITHUB_EVENT_NAME="push", GITHUB_REF_TYPE="tag"):
            for version in ("0.1.0", "1.2.3", "12.100.10"):
                os.environ["GITHUB_REF_NAME"] = "v" + version
                self.assertEqual(app_version(), version)
        self.assertEqual((ROOT / "vbr/VERSION").read_bytes(), source)

    def test_other_events_use_development_version(self):
        source = (ROOT / "vbr/VERSION").read_text(encoding="ascii").strip()
        for event, kind in (("push", "branch"), ("pull_request", "branch"), ("workflow_dispatch", "tag")):
            with patch.dict(os.environ, GITHUB_EVENT_NAME=event, GITHUB_REF_TYPE=kind, GITHUB_REF_NAME="v9.8.7"):
                self.assertEqual(app_version(), source)

    def test_invalid_release_tags_fail_before_packaging(self):
        with patch.dict(os.environ, GITHUB_EVENT_NAME="push", GITHUB_REF_TYPE="tag"):
            for tag in ("", "0.1.0", "v0.1", "v01.2.3", "v0.1.0-rc.1", "v1.2.3.4", "v1.2.3/path", "v1.0.65536"):
                with self.subTest(tag=tag), self.assertRaises(SystemExit):
                    os.environ["GITHUB_REF_NAME"] = tag
                    app_version()

    def test_workflow_assets(self):
        desktops = [target("linux", "x86_64"), target("win32", "AMD64"),
                    target("darwin", "arm64"), target("darwin", "x86_64")]
        workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
        self.assertIn("tags: ['v[0-9]+.[0-9]+.[0-9]+']", workflow)
        self.assertIn("github.event_name == 'push' && github.ref_type == 'tag' && !github.event.deleted", workflow)
        files = {desktop.archive for desktop in desktops}
        self.assertEqual(len(files), 4)
        self.assertEqual(set(re.findall(r"archive: (vbr-\S+)", workflow)), files)
        self.assertEqual(set(re.search(r"packages=\(([^)]+)\)", workflow)[1].split()), files)

    def test_linux_freeze_layout(self):
        desktop = target("linux", "x86_64")
        stage = self.work / desktop.name

        def freeze_command(args, **kwargs):
            self.assertIn("--onedir", args)
            self.assertIn("bleak.backends.bluezdbus", args)
            self.assertIn("fit_tool.profile", args)
            self.assertIn("PySide6.QtWidgets", args)
            self.assertIn(f"{self.work / 'VERSION'}:vbr", args)
            self.assertEqual((self.work / "VERSION").read_text(encoding="ascii").strip(), "0.1.0")
            self.assertEqual(args[-1], ROOT / "main.py")
            output = args[args.index("--distpath") + 1] / "vbr"
            output.mkdir(parents=True)
            (output / "vbr").touch()

        with patch.dict(os.environ, GITHUB_EVENT_NAME="push", GITHUB_REF_TYPE="tag", GITHUB_REF_NAME="v0.1.0"), \
                patch.object(build.subprocess, "run", side_effect=freeze_command):
            build.freeze(desktop, stage, self.work, {})
        self.assertTrue((stage / desktop.program).is_file())

    def check_icon_image(self, png, size):
        from PySide6.QtGui import QImage

        image = QImage.fromData(png)
        self.assertEqual((image.width(), image.height()), (size, size))
        self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
        self.assertEqual(image.pixelColor(size // 2, size // 4).alpha(), 255)

    def test_windows_icon(self):
        data = build.native_icon("Windows", self.work).read_bytes()
        self.assertEqual(struct.unpack_from("<HHH", data), (0, 1, 6))
        for index, size in enumerate((16, 32, 48, 64, 128, 256)):
            width, height, _, _, planes, depth, length, offset = struct.unpack_from("<BBBBHHII", data, 6 + index * 16)
            self.assertEqual((width, height, planes, depth), (size % 256, size % 256, 1, 32))
            self.check_icon_image(data[offset:offset + length], size)

    def test_mac_icon(self):
        data = build.native_icon("macOS", self.work).read_bytes()
        self.assertEqual(struct.unpack_from(">4sI", data), (b"icns", len(data)))
        offset = 8
        for size, code in zip((16, 32, 64, 128, 256, 512, 1024),
                              (b"icp4", b"icp5", b"icp6", b"ic07", b"ic08", b"ic09", b"ic10"), strict=True):
            kind, length = struct.unpack_from(">4sI", data, offset)
            self.assertEqual(kind, code)
            self.check_icon_image(data[offset + 8:offset + length], size)
            offset += length
        self.assertEqual(offset, len(data))

    def test_windows_version(self):
        for version, quad in (("0.1.0", (0, 1, 0, 0)), ("2.0", (2, 0, 0, 0))):
            data = build.windows_version(version, self.work).read_text(encoding="ascii")
            self.assertIn(f"filevers={quad}, prodvers={quad}", data)
            self.assertIn(f"StringStruct('FileVersion', '{version}')", data)
            self.assertIn(f"StringStruct('ProductVersion', '{version}')", data)

    def test_windows_package(self):
        desktop = target("win32", "AMD64")
        stage = self.work / desktop.name
        stage.mkdir()
        (stage / desktop.program).write_bytes(b"application")
        (stage / "_internal").mkdir()
        (stage / "_internal/runtime.dll").write_bytes(b"runtime")
        (self.work / "settings.cfg").write_bytes(b"private")
        archive = self.work / desktop.archive
        build.archive_package(desktop, stage, archive)
        with zipfile.ZipFile(archive) as package:
            self.assertEqual({name for name in package.namelist() if not name.endswith("/")},
                             {f"{desktop.name}/vbr.exe", f"{desktop.name}/_internal/runtime.dll"})

    def test_mac_bundle(self):
        bundle = self.work / "vbr.app"
        contents = bundle / "Contents"
        contents.mkdir(parents=True)
        path = contents / "Info.plist"
        path.write_bytes(plistlib.dumps({"CFBundleExecutable": "vbr"}))
        with patch.object(build.subprocess, "run") as command:
            build.sign_bundle(bundle, "0.1.0")
        info = plistlib.loads(path.read_bytes())
        self.assertEqual(info["CFBundleShortVersionString"], "0.1.0")
        self.assertEqual(info["CFBundleVersion"], "0.1.0")
        self.assertTrue(info["NSBluetoothAlwaysUsageDescription"])
        self.assertTrue(info["NSBluetoothPeripheralUsageDescription"])
        self.assertEqual(info["CFBundleExecutable"], "vbr")
        self.assertEqual(command.call_args_list[0].args[0][0:4], ["codesign", "--force", "--sign", "-"])
        self.assertIn("--verify", command.call_args.args[0])

    def test_offscreen_environment(self):
        env = isolated_environment(self.work)
        self.assertEqual(env["QT_QPA_PLATFORM"], "offscreen")
        for variable in ("HOME", "APPDATA", "LOCALAPPDATA", "XDG_DATA_HOME", "XDG_CONFIG_HOME"):
            self.assertTrue(Path(env[variable]).is_relative_to(self.work))


if __name__ == "__main__":
    unittest.main()
