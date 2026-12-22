import argparse
import os
import sys
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication

from vbr import __version__
from vbr.app import Controller
from vbr.preferences import Settings
from vbr.style import configure


def main():
    parser = argparse.ArgumentParser(description="Live cycling metrics over your desktop")
    parser.add_argument("--version", action="version", version=f"vbr {__version__}")
    parser.add_argument("--demo", action="store_true", help="Preview the widget using simulated readings")
    parser.add_argument("--self-test", type=Path, help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.self_test:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication(sys.argv[:1])
    app.setApplicationVersion(__version__)
    app.setQuitOnLastWindowClosed(False)
    configure(app)
    if options.self_test:
        from vbr.selftest import run
        return run(options.self_test)
    folder = os.environ.get("VBR_DATA_DIR") or QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)
    controller = Controller(Settings.load(Path(folder)))
    if options.demo:
        controller.start(reference=True)
    else:
        controller.home()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
