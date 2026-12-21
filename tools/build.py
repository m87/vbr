import plistlib
import re
import shutil
import struct
import subprocess
import sys
import sysconfig
import tarfile
import tempfile
import zipfile
from importlib.metadata import distributions
from pathlib import Path

from desktop import GODOT_VERSION, ROOT, app_version, editor, isolated_environment, target


DIST = ROOT / "dist"
BUILD = ROOT / "build"


def release_metadata(member):
    return member.replace(uid=0, gid=0, uname="", gname="", mtime=0, deep=False)


def copy_readme(stage):
    readme = ROOT / "README.md"
    shutil.copyfile(readme, stage / readme.name)
    images = re.findall(r"!\[[^\]]*\]\((docs/screenshots/[a-z0-9-]+\.png)\)", readme.read_text(encoding="utf-8"))
    for path in images:
        (stage / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / path, stage / path)


def license_files(directory):
    shutil.copyfile(ROOT / "game/art/OFL.txt", directory / "Lato.txt")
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
        name = package.name.lower()
        if name in ("bleak", "dbus-fast", "fit-tool", "pyinstaller", "certifi") or name.startswith(("winrt-", "pyobjc-")):
            for file in package.files or ():
                if ".dist-info/" in file.as_posix() and file.name.lower().startswith(("license", "copying")):
                    shutil.copyfile(file.locate(), directory / f"{name}-{file.name}.txt")


def package_helper(name, work, destination, env):
    options = []
    if name == "ble":
        backends = {"linux": ["dbus_fast"], "win32": ["winrt"],
                    "darwin": ["objc", "CoreBluetooth", "Foundation", "CoreFoundation", "libdispatch"]}
        for module in backends[sys.platform]:
            options.extend(["--collect-submodules", module])
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--onedir", "--log-level", "WARN",
        "--specpath", work, "--workpath", work / "obj", "--distpath", destination,
        *options, ROOT / "helpers" / f"{name}.py"
    ], cwd=ROOT, env=env, check=True)


def windows_icon(folder):
    sizes = [16, 32, 48, 64, 128, 256]
    header = struct.pack("<HHH", 0, 1, len(sizes))
    images = bytearray()
    for size in sizes:
        image = (folder / f"{size}.png").read_bytes()
        offset = 6 + 16 * len(sizes) + len(images)
        header += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(image), offset)
        images.extend(image)
    return header + images


def mac_icon(folder):
    entries = bytearray()
    for size, code in [(16, b"icp4"), (32, b"icp5"), (64, b"icp6"), (128, b"ic07"),
                       (256, b"ic08"), (512, b"ic09"), (1024, b"ic10")]:
        image = (folder / f"{size}.png").read_bytes()
        entries.extend(struct.pack(">4sI", code, len(image) + 8) + image)
    return struct.pack(">4sI", b"icns", len(entries) + 8) + entries


def mac_bundle(template, contents, work, arch):
    binary = contents / "MacOS/vbr"
    binary.parent.mkdir()
    universal = work / "godot.universal"
    with zipfile.ZipFile(template) as archive:
        with archive.open("macos_template.app/Contents/MacOS/godot_macos_release.universal") as source:
            with universal.open("wb") as out:
                shutil.copyfileobj(source, out)
    subprocess.run(["lipo", universal, "-thin", arch, "-output", binary], check=True)
    binary.chmod(0o755)
    (contents / "Resources/vbr.icns").write_bytes(mac_icon(work))
    usage = "vbr connects to your indoor trainer and heart rate sensor during rides."
    info = {
        "CFBundleExecutable": "vbr", "CFBundleName": "vbr", "CFBundleIdentifier": "org.vbr.cycling",
        "CFBundlePackageType": "APPL", "CFBundleIconFile": "vbr.icns", "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleShortVersionString": app_version(), "CFBundleVersion": app_version(),
        "NSHighResolutionCapable": True, "NSPrincipalClass": "NSApplication",
        "LSApplicationCategoryType": "public.app-category.healthcare-fitness",
        "NSBluetoothAlwaysUsageDescription": usage, "NSBluetoothPeripheralUsageDescription": usage,
    }
    (contents / "Info.plist").write_bytes(plistlib.dumps(info))
    subprocess.run(["codesign", "--force", "--sign", "-", "--timestamp=none", contents.parent], check=True)
    subprocess.run(["codesign", "--verify", "--strict", contents.parent], check=True)


def install_program(desktop, template, stage, work):
    program = stage / desktop.program
    if desktop.system == "macOS":
        mac_bundle(template, program.parents[1], work, desktop.arch)
    else:
        shutil.copyfile(template, program)
        program.chmod(0o755)
        if desktop.system == "Windows":
            from PyInstaller.utils.win32.icon import CopyIcons_FromIco
            icon = work / "vbr.ico"
            icon.write_bytes(windows_icon(work))
            CopyIcons_FromIco(str(program), [str(icon)])
    return program


def archive_package(desktop, stage, archive):
    if desktop.system == "Linux":
        with tarfile.open(archive, "w:gz", compresslevel=6) as tar:
            tar.add(stage, arcname=stage.name, filter=release_metadata)
    elif desktop.system == "macOS":
        subprocess.run(["ditto", "-c", "-k", "--norsrc", "--keepParent", stage, archive], check=True)
    else:
        shutil.make_archive(str(archive.with_suffix("")), "zip", stage.parent, stage.name)


def check_version(program, env):
    version = subprocess.check_output([program, "--version"], env=env, encoding="utf-8", timeout=30).strip()
    if version.split(".official")[0] != GODOT_VERSION + ".stable":
        raise SystemExit(f"Expected Godot {GODOT_VERSION} stable, got {version} from {program}")


def main():
    desktop = target()
    template = desktop.template_path()
    if not template.is_file():
        raise SystemExit(f"Missing template {template}. Set GODOT_TEMPLATE.")
    DIST.mkdir(exist_ok=True)
    BUILD.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD) as folder:
        work = Path(folder)
        env = isolated_environment(work)
        env["PYINSTALLER_CONFIG_DIR"] = str(work / "pyi")
        check_version(editor(), env)
        stage = work / desktop.name
        licenses = stage / "licenses"
        licenses.mkdir(parents=True)
        license_files(licenses)
        resources = stage / desktop.resources
        resources.mkdir(parents=True, exist_ok=True)
        subprocess.run([editor(), "--headless", "--path", ROOT / "game", "--script",
                        "../tools/pack.gd", "--", resources / "vbr.pck", licenses / "Godot.txt", work],
                       env=env, check=True, timeout=60)
        for helper in ("ble", "export_fit"):
            package_helper(helper, work, stage / desktop.helpers, env)
        program = install_program(desktop, template, stage, work)
        check_version(program, env)
        copy_readme(stage)
        subprocess.run([program, "--headless", "--quit-after", "3", "--log-file", work / "test.log"],
                       cwd=stage, env=env, check=True, timeout=45)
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
