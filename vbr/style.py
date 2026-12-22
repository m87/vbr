from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QDir, Qt, QSize
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton


ASSETS = Path(__file__).parent / "assets"
BG = "#101619"
PANEL = "#192226"
EDGE = "#314044"
INK = "#f3f7f6"
MUTED = "#a3b4b8"
LIME = "#cefb59"
RED = "#ff8093"
BLUE = "#78d8ef"
AMBER = "#ffcb79"

PATHS = {
    "power": "M13 2 4 14h7l-1 8 10-13h-8z",
    "heart": "M12 21 3.8 12.6C-1 7.3 5.7.7 11 5.6l1 1 1-1C18.3.7 25 7.3 20.2 12.6z",
    "cadence": "M21 12a9 9 0 1 1-9-9 M12 12l6-8h4 M13.5 12a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0",
    "time": "M21 13a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 8v5l3 2 M10 1h4",
    "speed": "M3 19a10 10 0 1 1 18 0H3z M12 15l5-6 M5 10l1 1 M12 6v1",
    "distance": "M4 17h12a3 3 0 0 0 0-6H8a3 3 0 1 1 0-6h10 M15 2l3 3-3 3 M7 14l-3 3 3 3",
    "pause": "M7 5h2v14H7z M15 5h2v14h-2z",
    "play": "M6 4v16l13-8z",
    "stop": "M6 6h12v12H6z",
    "more": "M4 12h.2 M12 12h.2 M20 12h.2",
    "strip": "M4 8h16q2 0 2 2v4q0 2-2 2H4q-2 0-2-2v-4q0-2 2-2Z",
    "card": "M5 4h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V6q0-2 2-2Z M3 10h18",
    "trainer": "M10 15a4 4 0 1 1-8 0 4 4 0 0 1 8 0 M22 15a4 4 0 1 1-8 0 4 4 0 0 1 8 0 M6 15l4-7h6l2 7 M12 15 8 5H6 M14 5h4",
    "bluetooth": "M6 6l12 12-6 4V2l6 4L6 18",
    "down": "m6 9 6 6 6-6",
    "close": "M6 6l12 12M18 6 6 18",
    "folder": "M2 5h7l3 3h10v12H2z M2 11h20",
    "check": "M4 12l6 6L20 6",
    "back": "M4 12h16M11 5l-7 7 7 7",
    "export": "M12 3v12M6 9l6 6 6-6 M3 16v5h18v-5",
}


@lru_cache(maxsize=128)
def glyph(name, color=INK):
    fill = color if name in ("play", "pause", "power", "stop", "heart") else "none"
    width = 4 if name == "more" else 2
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           f'<path d="{PATHS[name]}" stroke="{color}" stroke-width="{width}" fill="{fill}" '
           'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    pixmap = QPixmap(96, 96)
    pixmap.fill(Qt.transparent)
    with QPainter(pixmap) as painter:
        QSvgRenderer(svg.encode()).render(painter)
    return QIcon(pixmap)


def font(size, bold=False, italic=False):
    f = QFont("Lato")
    f.setPixelSize(size)
    f.setWeight(QFont.Black if bold else QFont.DemiBold)
    f.setItalic(italic)
    return f


def configure(app):
    app.setApplicationName("vbr")
    app.setStyle("Fusion")
    palette = app.palette()
    for role, color in ((QPalette.Window, BG), (QPalette.WindowText, INK), (QPalette.Text, INK),
                        (QPalette.ButtonText, INK), (QPalette.Button, PANEL), (QPalette.Base, PANEL),
                        (QPalette.PlaceholderText, MUTED), (QPalette.Highlight, LIME),
                        (QPalette.HighlightedText, BG)):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    QDir.setSearchPaths("vbricons", [str(ASSETS)])
    for path in ASSETS.glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(path))
    app.setWindowIcon(QIcon(str(ASSETS / "icon.svg")))
    app.setFont(font(14))
    app.setStyleSheet((ASSETS / "theme.qss").read_text(encoding="utf-8"))


def label(text="", name="", wrap=False):
    widget = QLabel(text)
    widget.setTextFormat(Qt.PlainText)
    widget.setObjectName(name)
    widget.setWordWrap(wrap)
    return widget


class ActionButton(QPushButton):
    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.click()
        else:
            super().keyPressEvent(event)


def button(text, callback, name="", icon=""):
    widget = ActionButton(text)
    widget.setObjectName(name)
    widget.setCursor(Qt.PointingHandCursor)
    widget.setAutoDefault(False)
    if icon:
        widget.setIcon(glyph(icon, BG if name == "primary" else INK))
        widget.setIconSize(QSize(16, 16))
    if callback:
        widget.clicked.connect(callback)
    return widget


def row(*items, gap=8):
    layout = QHBoxLayout()
    layout.setSpacing(gap)
    for item in items:
        if item is None:
            layout.addStretch()
        else:
            layout.addWidget(item)
    return layout


def elapsed(seconds):
    total = max(0, int(seconds))
    minutes, s = divmod(total, 60)
    hours, m = divmod(minutes, 60)
    return f"{hours}:{m:02}:{s:02}" if hours else f"{m:02}:{s:02}"


def number(value, places=0):
    return "—" if value is None else f"{value:.{places}f}"
