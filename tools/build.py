import plistlib
import re
import shutil
import struct
import subprocess
import sys
import sysconfig
import tarfile
import tempfile
from importlib.metadata import distributions
from pathlib import Path

from desktop import ROOT, app_version, isolated_environment, target


DIST = ROOT / "dist"
BUILD = ROOT / "build"


def release_metadata(member):
    return member.replace(uid=0, gid=0, uname="", gname="", mtime=0, deep=False)


def copy_readme(stage):
    readme = ROOT / "README.md"
    shutil.copyfile(readme, stage / readme.name)
    screenshots = ROOT / "docs/screenshots"
    destination = stage / "docs/screenshots"
    destination.mkdir(parents=True)
    for path in screenshots.glob("*.png"):
        shutil.copyfile(path, destination / path.name)
    for link in re.findall(r"\((docs/screenshots/[^)]+)\)", readme.read_text(encoding="utf-8")):
        if not (stage / link).is_file():
            raise FileNotFoundError(f"Missing README screenshot {link}")


def license_files(directory):
    shutil.copyfile(ROOT / "vbr/assets/OFL.txt", directory / "Lato.txt")
    shutil.copyfile(ROOT / "LICENSE", directory / "MIT.txt")
    for filename in ("GPL-3.txt", "LGPL-3.txt"):
        shutil.copyfile(ROOT / "licenses" / filename, directory / filename)
    prefix = Path(sys.base_prefix)
    for folder in (Path(sysconfig.get_path("stdlib")), prefix, prefix / "Resources", prefix / "lib"):
        if (folder / "LICENSE.txt").is_file():
            shutil.copyfile(folder / "LICENSE.txt", directory / "Python.txt")
            break
    else:
        raise FileNotFoundError("Cannot locate the Python license in this installation")
    if sys.platform == "linux":
        for package in ("libssl3t64", "libbz2-1.0", "libffi8", "libexpat1", "libuuid1", "liblzma5",
                        "libzstd1", "zlib1g", "python3.13"):
            copyright_path = Path("/usr/share/doc") / package / "copyright"
            if copyright_path.is_file():
                shutil.copyfile(copyright_path, directory / f"{package}-copyright.txt")
        apache = Path("/usr/share/common-licenses/Apache-2.0")
        if apache.is_file():
            shutil.copyfile(apache, directory / "Apache-2.0.txt")
    for package in distributions():
        name = package.name.lower().replace("_", "-")
        if name in ("pyside6-essentials", "shiboken6"):
            (directory / f"{name}-metadata.txt").write_text(package.read_text("METADATA"), encoding="utf-8")
        bundled = {"bleak", "dbus-fast", "fit-tool", "pyinstaller", "certifi", "pyside6-essentials", "shiboken6"}
        if name in bundled or name.startswith(("winrt-", "pyobjc-")):
            for file in package.files or ():
                if ".dist-info/" in file.as_posix() and file.name.lower().startswith(("license", "copying")):
                    shutil.copyfile(file.locate(), directory / f"{name}-{file.name}.txt")


def render_png(renderer, size):
    from PySide6.QtCore import QBuffer, QIODevice, Qt
    from PySide6.QtGui import QImage, QPainter

    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    with QPainter(image) as painter:
        renderer.render(painter)
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise RuntimeError(f"Could not encode the {size}-pixel icon")
    return bytes(buffer.data())


def windows_icon(renderer):
    sizes = [16, 32, 48, 64, 128, 256]
    header = struct.pack("<HHH", 0, 1, len(sizes))
    images = bytearray()
    for size in sizes:
        image = render_png(renderer, size)
        offset = 6 + 16 * len(sizes) + len(images)
        header += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(image), offset)
        images.extend(image)
    return header + images


def mac_icon(renderer):
    entries = bytearray()
    for size, code in [(16, b"icp4"), (32, b"icp5"), (64, b"icp6"), (128, b"ic07"),
                       (256, b"ic08"), (512, b"ic09"), (1024, b"ic10")]:
        image = render_png(renderer, size)
        entries.extend(struct.pack(">4sI", code, len(image) + 8) + image)
    return struct.pack(">4sI", b"icns", len(entries) + 8) + entries


def native_icon(system, work):
    from PySide6.QtSvg import QSvgRenderer

    renderer = QSvgRenderer(str(ROOT / "vbr/assets/icon.svg"))
    if not renderer.isValid():
        raise ValueError("Invalid vbr icon SVG")
    if system == "Windows":
        path = work / "vbr.ico"
        path.write_bytes(windows_icon(renderer))
    else:
        path = work / "vbr.icns"
        path.write_bytes(mac_icon(renderer))
    return path


def windows_version(version, work):
    numbers = tuple(map(int, version.split(".")))
    quad = numbers + (0,) * (4 - len(numbers))
    path = work / "version-info.txt"
    path.write_text(f"""VSVersionInfo(
    ffi=FixedFileInfo(filevers={quad}, prodvers={quad}),
    kids=[
        StringFileInfo([StringTable('040904B0', [
            StringStruct('FileDescription', 'vbr'),
            StringStruct('FileVersion', {version!r}),
            StringStruct('ProductName', 'vbr'),
            StringStruct('ProductVersion', {version!r})
        ])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])])
    ]
)""", encoding="ascii")
    return path


def freeze(desktop, stage, work, env):
    native = {
        "Linux": ["bleak.backends.bluezdbus", "dbus_fast"],
        "Windows": ["bleak.backends.winrt", "winrt"],
        "macOS": ["bleak.backends.corebluetooth", "objc", "CoreBluetooth", "Foundation", "libdispatch"],
    }
    output = work / "frozen"
    version = app_version()
    version_file = work / "VERSION"
    version_file.write_text(version + "\n", encoding="ascii")
    options = []
    if desktop.system == "Windows":
        options.extend(["--version-file", windows_version(version, work)])
    if desktop.system in ("Windows", "macOS"):
        options.extend(["--icon", native_icon(desktop.system, work)])
    for module in [*native[desktop.system], "fit_tool.profile"]:
        options.extend(["--collect-submodules", module])
    for module in ("QtWidgets", "QtSvg"):
        options.extend(["--hidden-import", f"PySide6.{module}"])
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--onedir", "--windowed", "--name", "vbr",
        "--distpath", output, "--workpath", work / "obj", "--specpath", work,
        "--add-data", f"{ROOT / 'vbr/assets'}:vbr/assets", "--add-data", f"{version_file}:vbr",
        *options, ROOT / "main.py",
    ], cwd=ROOT, env=env, check=True)
    if desktop.system == "macOS":
        stage.mkdir()
        bundle = stage / "vbr.app"
        (output / "vbr.app").rename(bundle)
        sign_bundle(bundle, version)
    else:
        (output / "vbr").rename(stage)


def sign_bundle(bundle, version):
    path = bundle / "Contents/Info.plist"
    info = plistlib.loads(path.read_bytes())
    usage = "vbr connects to your indoor trainer and heart rate sensor during rides."
    info.update(CFBundleIdentifier="org.vbr.cycling", CFBundleShortVersionString=version,
                CFBundleVersion=version, NSBluetoothAlwaysUsageDescription=usage,
                NSBluetoothPeripheralUsageDescription=usage)
    path.write_bytes(plistlib.dumps(info))
    subprocess.run(["codesign", "--force", "--sign", "-", "--timestamp=none", bundle], check=True)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", bundle], check=True)


def archive_package(desktop, stage, archive):
    if desktop.system == "Linux":
        with tarfile.open(archive, "w:gz", compresslevel=6) as tar:
            tar.add(stage, arcname=stage.name, filter=release_metadata)
    elif desktop.system == "macOS":
        subprocess.run(["ditto", "-c", "-k", "--norsrc", "--keepParent", stage, archive], check=True)
    else:
        shutil.make_archive(str(archive.with_suffix("")), "zip", stage.parent, stage.name)


def main():
    desktop = target()
    DIST.mkdir(exist_ok=True)
    BUILD.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD) as folder:
        work = Path(folder)
        env = isolated_environment(work)
        env["PYINSTALLER_CONFIG_DIR"] = str(work / "pyi")
        stage = work / desktop.name
        freeze(desktop, stage, work, env)
        licenses = stage / "licenses"
        licenses.mkdir()
        license_files(licenses)
        copy_readme(stage)
        archive = work / desktop.archive
        archive_package(desktop, stage, archive)
        destination = DIST / desktop.name
        if destination.exists():
            destination.rename(work / "previous")
        stage.rename(destination)
        archive.replace(DIST / desktop.archive)
        print(destination / desktop.program)
        print(DIST / desktop.archive)


if __name__ == "__main__":
    main()
