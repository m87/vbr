from dataclasses import dataclass, replace

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen, QRegion
from PySide6.QtWidgets import QApplication, QMenu, QToolButton, QWidget

from .progress import ftp_effort_detail
from .style import AMBER, BLUE, EDGE, INK, LIME, MUTED, RED, elapsed, font, glyph, number


@dataclass(frozen=True)
class IntervalCue:
    seconds: int
    watts: int


@dataclass(frozen=True)
class Readout:
    active: float = 0
    power: float | None = None
    pulse: float | None = None
    cadence: float | None = None
    speed: float | None = None
    distance: float = 0
    average: float = 0
    heart_only: bool = False
    demo: bool = False
    paused: bool = False
    ramp: bool = False
    detail: str = ""
    alert: bool = False
    estimated: bool = False
    progress: str = ""
    control: str = ""
    follow: bool = True
    cue: IntervalCue | None = None

    def rows(self):
        return [(text, color) for text, color in ((self.detail, INK), (self.progress, MUTED),
                (self.control, AMBER if self.alert else LIME)) if text]

    def metrics(self):
        heart = ("heart", RED, number(self.pulse), "bpm")
        if self.heart_only:
            return [heart]
        return [("power", LIME, number(self.power), "W"), heart,
                ("cadence", BLUE, number(self.cadence), "rpm")]

    def size(self, strip):
        width = (308 if self.heart_only else 472) if strip else (264 if self.heart_only else 330)
        height = 50 if strip else (120 if self.heart_only else 155)
        rows = len(self.rows())
        return QSize(width, height + (6 + 20 * rows if rows else 0))


class LayoutPreview(QWidget):
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.setMinimumHeight(124)
        self.setAccessibleName("Widget preview with simulated readings")
        self.sample = Readout(active=768, power=203, pulse=137, cadence=89, speed=30.6,
                              distance=6.54, average=191, demo=True)
        self.value = self.sample

    def show_mode(self, mode):
        self.value = self.sample
        if mode == "ftp_test":
            self.value = replace(self.sample, detail=ftp_effort_detail(212), progress="25 min  ·  12:12 left  ·  51%")
        elif mode == "ramp_test":
            self.value = replace(self.sample, ramp=True, active=408, power=119, average=88, distance=3.47,
                                 detail="Step 2  ·  00:12  ·  120 W  ·  Next 140 W",
                                 progress="Ramp test  ·  Best 60 s   116 W", control="ERG  120 W")
        self.update()

    def paintEvent(self, event):
        strip = self.settings.layout == "strip"
        size = self.value.size(strip)
        scale = min(1.0, self.width() / size.width(), self.height() / size.height())
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.translate((self.width() - size.width() * scale) / 2, (self.height() - size.height() * scale) / 2)
            painter.scale(scale, scale)
            surface = Surface(painter, size, self.value)
            surface.draw(strip)
            for i, icon in enumerate(("stop" if self.value.ramp else "pause", "card" if strip else "strip", "more")):
                surface.icon(icon, RED if icon == "stop" else INK, size.width() - 92 + i * 30, 17 if strip else 13, 16)


class FloatingWindow(QWidget):
    def __init__(self, parent=None, extra_flags=Qt.Widget):
        flags = Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
        self.x11 = QGuiApplication.platformName() == "xcb"
        if self.x11:
            flags |= Qt.X11BypassWindowManagerHint
        super().__init__(parent, flags | extra_flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)

    def resize_panel(self, size, scale):
        self.setFixedSize(size * scale)
        if self.x11:
            shape = QPainterPath()
            shape.addRoundedRect(QRectF(self.rect()), 15 * scale, 15 * scale)
            self.setMask(QRegion(shape.toFillPolygon().toPolygon()))


class IntervalCountdown(FloatingWindow):
    base = QSize(316, 126)

    def __init__(self, overlay):
        super().__init__(overlay, Qt.WindowTransparentForInput)
        self.setWindowTitle("vbr · Next interval")
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.cue = None
        self.scale = 0

    def display(self, cue, screen, scale):
        if cue is None:
            self.hide()
            self.cue = None
            return
        if scale != self.scale:
            self.scale = scale
            self.resize_panel(self.base, scale)
        bounds = self.rect()
        bounds.moveCenter(screen.geometry().center())
        if self.pos() != bounds.topLeft():
            self.move(bounds.topLeft())
        if self.cue != cue:
            self.cue = cue
            unit = "second" if cue.seconds == 1 else "seconds"
            self.setAccessibleName(f"Next target {cue.watts} watts in {cue.seconds} {unit}")
            self.update()
        if not self.isVisible():
            self.show()

    def paintEvent(self, event):
        if not self.cue:
            return
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.scale(self.scale, self.scale)
            surface = Surface(painter, self.base, self.cue)
            surface.countdown()


class Overlay(FloatingWindow):
    pauseRequested = Signal()
    finishRequested = Signal()
    ergRequested = Signal()
    devicesRequested = Signal()
    demoRequested = Signal(bool)
    releaseRequested = Signal()

    def __init__(self, settings):
        super().__init__()
        self.setWindowTitle("vbr · Live metrics")
        self.setCursor(Qt.OpenHandCursor)
        self.settings = settings
        self.value = Readout()
        self.countdown = IntervalCountdown(self)
        self.erg_action = ""
        self.drag = None
        self.menu = None
        self.pause_button = self._button(self.pause_or_finish)
        self.layout_button = self._button(self.toggle_layout)
        self.more_button = self._button(self.open_menu)
        self._controls()
        self.reflow()
        self.keep_above = QTimer(self, interval=1000)
        self.keep_above.timeout.connect(self._raise)
        QGuiApplication.instance().screenRemoved.connect(self.place)

    def _button(self, slot):
        control = QToolButton(self)
        control.setCursor(Qt.PointingHandCursor)
        control.setFocusPolicy(Qt.NoFocus)
        control.setAutoRaise(True)
        control.clicked.connect(lambda: slot())
        return control

    def pause_or_finish(self):
        if self.value.ramp:
            self.finishRequested.emit()
        else:
            self.pauseRequested.emit()

    def _controls(self):
        paused = self.value.paused
        strip = self.settings.layout == "strip"
        action = ("play", "Resume") if paused else ("pause", "Pause")
        if self.value.ramp:
            action = ("stop", "Finish ramp test")
        for control, icon, name in (
            (self.pause_button, *action),
            (self.layout_button, "card" if strip else "strip", "Show card" if strip else "Show compact strip"),
            (self.more_button, "more", "Ride options and finish"),
        ):
            control.setToolTip(name)
            control.setAccessibleName(name)
            control.setIcon(glyph(icon, {"stop": RED, "play": LIME}.get(icon, INK)))

    def showEvent(self, event):
        super().showEvent(event)
        self.place()
        self.sync_countdown()
        if self.x11:
            self.keep_above.start()

    def hideEvent(self, event):
        self.keep_above.stop()
        self.countdown.hide()
        if self.menu:
            self.menu.close()
        super().hideEvent(event)

    def _raise(self):
        if not QApplication.activePopupWidget() and not QApplication.activeModalWidget():
            self.raise_()
            if self.countdown.isVisible():
                self.countdown.raise_()

    def sync_countdown(self):
        if self.isVisible() and (self.value.cue or self.countdown.isVisible()):
            self.countdown.display(self.value.cue, self.screen(), self.settings.scale / 100)

    def closeEvent(self, event):
        event.ignore()
        self.finishRequested.emit()

    def display(self, value):
        old = self.value
        self.value = value
        if old.paused != value.paused or old.ramp != value.ramp:
            self._controls()
        if old.heart_only != value.heart_only or len(old.rows()) != len(value.rows()):
            self.reflow()
        self.sync_countdown()
        self.update()

    def set_option(self, key, value):
        setattr(self.settings, key, value)
        if key == "corner":
            self.settings.position = []
        self.settings.save()
        self.reflow()
        self.sync_countdown()

    def toggle_layout(self):
        self.set_option("layout", "card" if self.settings.layout == "strip" else "strip")

    def reflow(self):
        scale = self.settings.scale / 100
        strip = self.settings.layout == "strip"
        self.base = self.value.size(strip)
        self.resize_panel(self.base, scale)
        self.setWindowOpacity(self.settings.opacity / 100)
        self._controls()
        for index, control in enumerate((self.pause_button, self.layout_button, self.more_button)):
            x = self.base.width() - 98 + index * 30
            control.setGeometry(round(x * scale), round((11 if strip else 7) * scale),
                                round(28 * scale), round(28 * scale))
            control.setIconSize(QSize(16, 16) * scale)
        self.place()
        self.update()

    def place(self):
        position = self.settings.position
        if position:
            pt = QPoint(*position)
            screen = QGuiApplication.screenAt(pt)
            if screen:
                self._bounded_move(pt, screen.availableGeometry())
                return
        screen = self.screen() if self.isVisible() else QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        corner = self.settings.corner
        self._bounded_move(QPoint(area.right() - self.width() - 19 if corner.endswith("right") else area.left() + 20,
                                  area.bottom() - self.height() - 19 if corner.startswith("Bottom") else area.top() + 20), area)

    def _bounded_move(self, pt, area):
        self.move(max(area.left(), min(pt.x(), area.right() + 1 - self.width())),
                  max(area.top(), min(pt.y(), area.bottom() + 1 - self.height())))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag = event.globalPosition().toPoint() - self.pos()
            self.setCursor(Qt.ClosedHandCursor)
        elif event.button() == Qt.RightButton:
            self.open_menu(event.globalPosition().toPoint())

    def mouseMoveEvent(self, event):
        if self.drag is not None:
            pt = event.globalPosition().toPoint()
            screen = QGuiApplication.screenAt(pt) or self.screen()
            self._bounded_move(pt - self.drag, screen.availableGeometry())

    def mouseReleaseEvent(self, event):
        if self.drag is not None and event.button() == Qt.LeftButton:
            self.drag = None
            self.setCursor(Qt.OpenHandCursor)
            self.settings.position = [self.x(), self.y()]
            self.settings.save()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag = None
            self.setCursor(Qt.OpenHandCursor)
            self.toggle_layout()

    def eventFilter(self, source, event):
        if source is self.menu and event.type() == QEvent.KeyPress and event.key() == Qt.Key_R:
            self.releaseRequested.emit()
            source.close()
            return True
        return super().eventFilter(source, event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_R:
            self.releaseRequested.emit()
            return
        super().keyPressEvent(event)

    def open_menu(self, at=None):
        if self.menu:
            self.menu.close()
        menu = QMenu(self)
        menu.installEventFilter(self)
        self.menu = menu
        menu.aboutToHide.connect(menu.deleteLater)
        menu.aboutToHide.connect(self._menu_closed)
        if self.value.demo:
            follow = menu.addAction("Follow targets")
            follow.setCheckable(True)
            follow.setChecked(self.value.follow)
            follow.triggered.connect(lambda checked: self.demoRequested.emit(checked))
            menu.addAction("Set demo power…", lambda: self.demoRequested.emit(False))
        elif not self.value.ramp:
            menu.addAction("Devices…", self.devicesRequested.emit)
        if self.erg_action:
            menu.addAction(self.erg_action, self.ergRequested.emit)
        menu.addAction(self.layout_button.toolTip(), self.toggle_layout)
        for label, key, options in (
            ("Position", "corner", ("Top left", "Top right", "Bottom left", "Bottom right")),
            ("Size", "scale", (85, 100, 125, 150)),
            ("Opacity", "opacity", (55, 70, 85, 100)),
        ):
            submenu = menu.addMenu(label)
            for option in options:
                item = submenu.addAction(option if key == "corner" else f"{option}%")
                item.setCheckable(True)
                if key != "corner" or not self.settings.position:
                    item.setChecked(option == getattr(self.settings, key))
                item.triggered.connect(lambda checked, k=key, v=option: self.set_option(k, v))
        menu.addSeparator()
        finish = "Finish ramp test" if self.value.ramp else "End preview" if self.value.demo else "Finish ride"
        menu.addAction(glyph("stop", RED), finish, self.finishRequested.emit)
        menu.popup(at or self.more_button.mapToGlobal(QPoint(0, self.more_button.height() + 4)))

    def _menu_closed(self):
        self.menu = None

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.scale(self.settings.scale / 100, self.settings.scale / 100)
            surface = Surface(painter, self.base, self.value)
            surface.draw(self.settings.layout == "strip")


class Surface:
    def __init__(self, painter, size, value):
        self.p = painter
        self.w = size.width()
        self.h = size.height()
        self.value = value

    def text(self, rect, text, size, color=INK, bold=False, align=Qt.AlignCenter):
        self.p.setFont(font(size, bold))
        self.p.setPen(QColor(color))
        self.p.drawText(QRect(*rect), align | Qt.AlignVCenter, text)

    def icon(self, name, color, x, y, size):
        glyph(name, color).paint(self.p, QRect(x, y, size, size))

    def rule(self, x, y, x2, y2):
        self.p.setPen(QPen(QColor(EDGE), 1))
        self.p.drawLine(x, y, x2, y2)

    def background(self):
        self.p.setBrush(QColor("#11191d"))
        self.p.setPen(QPen(QColor("#3b4a50"), 1))
        self.p.drawRoundedRect(QRectF(0.5, 0.5, self.w - 1, self.h - 1), 15, 15)

    def countdown(self):
        self.background()
        self.p.setBrush(Qt.NoBrush)
        for i in range(5):
            color = LIME if i < self.value.seconds else EDGE
            self.p.setPen(QPen(QColor(color), 6, Qt.SolidLine, Qt.RoundCap))
            self.p.drawArc(QRectF(20, 17, 92, 92), (84 - i * 72) * 16, -60 * 16)
        self.text((20, 15, 92, 92), str(self.value.seconds), 56, LIME, True)
        self.icon("power", LIME, 156, 24, 17)
        self.text((178, 21, 112, 23), "NEXT TARGET", 14, MUTED, True, Qt.AlignLeft)
        watts = f"{self.value.watts} W"
        self.text((122, 42, 184, 68), watts, 48 if self.value.watts < 1000 else 41, INK, True)

    def draw(self, strip):
        self.background()
        self.p.setPen(Qt.NoPen)
        self.p.setBrush(QColor("#65767b"))
        for x in (11, 15):
            for dy in (-5, 0, 5):
                self.p.drawEllipse(QRectF(x, (24 if strip else 20) + dy, 2, 2))
        if strip:
            self.strip()
        else:
            self.card()
        rows = self.value.rows()
        if rows:
            y = self.h - 20 * len(rows) - 7
            self.rule(15, y, self.w - 15, y)
            for i, (text, color) in enumerate(rows):
                size = 12
                self.p.setFont(font(size, True))
                while size > 9 and self.p.fontMetrics().horizontalAdvance(text) > self.w - 16:
                    size -= 1
                    self.p.setFont(font(size, True))
                fitted = self.p.fontMetrics().elidedText(text, Qt.ElideRight, self.w - 16)
                self.text((8, y + 2 + i * 20, self.w - 16, 20), fitted, size, color, True)

    def card(self):
        v = self.value
        status = "PAUSED" if v.paused else ("DEMO" if v.demo else "LIVE")
        tint = AMBER if v.paused or v.demo else LIME
        self.p.setBrush(QColor(tint))
        self.p.drawEllipse(QRectF(29, 18, 7, 7))
        self.text((43, 0, 55, 42), status, 11, tint, True, Qt.AlignLeft)
        self.text((93, 0, self.w - 195, 42), elapsed(v.active), 16, INK, True)
        self.rule(15, 42, self.w - 15, 42)
        metrics = v.metrics()
        cell = (self.w - 18) // len(metrics)
        for i, (icon, color, value, unit) in enumerate(metrics):
            x = 9 + i * cell
            if i:
                self.rule(x, 58, x, 101)
            self.text((x, 45, cell, 45), value, 35, INK if value != "—" else MUTED, True)
            title = "WATTS" if unit == "W" else unit.upper()
            offset = 30 if unit == "W" else 23
            self.icon(icon, color, x + cell // 2 - offset, 90, 14)
            self.text((x + cell // 2 - offset + 19, 87, 52, 20), title, 11, color, True, Qt.AlignLeft)
        if v.heart_only:
            return
        self.rule(15, 116, self.w - 15, 116)
        speed = "—" if v.speed is None else ("≈" if v.estimated else "") + number(v.speed, 1)
        self.text((4, 116, 117, 36), f"{speed} km/h", 14)
        self.text((120, 116, 90, 36), f"{v.distance:.2f} km", 14)
        self.text((210, 116, 115, 36), f"Avg {v.average:.0f} W", 14, MUTED)

    def strip(self):
        v = self.value
        tint = AMBER if v.demo or v.paused else LIME
        status = "PAUSED" if v.paused else ("DEMO" if v.demo else "LIVE")
        self.text((17, 7, 66, 14), status, 10, tint, True)
        self.text((17, 21, 66, 22), elapsed(v.active), 14, INK, True)
        self.rule(89, 11, 89, 39)
        for i, (icon, color, value, unit) in enumerate(v.metrics()):
            x = 99 + i * 92
            self.icon(icon, color, x, 16, 17)
            self.text((x + 19, 6, 40, 36), value, 21 if len(value) < 4 else 16, INK, True)
            self.text((x + 61, 11, 28, 31), unit, 11, MUTED, False, Qt.AlignLeft)
