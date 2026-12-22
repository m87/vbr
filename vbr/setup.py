from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QPoint, QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QFrame, QMenu,
    QHBoxLayout, QSpinBox, QVBoxLayout, QWidget,
)

from .gpx import load_gpx
from .browser import Browser, PlanPreview
from .length import LengthDialog
from .library import Library
from .limits import Limit
from .overlay import LayoutPreview
from .progress import goal_name, stop_hint
from .ramp import last_target
from .ride import Ride
from .style import LIME, RED, button, glyph, label, number, row
from .workout import plans


MODES = {"open": "Open ride", "training": "Training", "freeride": "Freeride",
         "gpx": "GPX course", "ftp_test": "FTP test", "ramp_test": "Ramp test (ERG)"}
FTP_TESTS = ("ftp_test", "ramp_test")


def content(panel, spacing=14):
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(22, 18, 22, 22)
    layout.setSpacing(spacing)
    return layout


def rule():
    line = QFrame()
    line.setObjectName("rule")
    line.setFixedHeight(1)
    return line


def spin(low, high, value, suffix="", special=""):
    widget = QSpinBox()
    widget.setButtonSymbols(QSpinBox.PlusMinus)
    widget.setRange(low, high)
    widget.setValue(value)
    widget.setSuffix(suffix)
    widget.setSpecialValueText(special)
    return widget


class DeviceRow(QWidget):
    def __init__(self, sensors, role):
        super().__init__()
        self.sensors = sensors
        self.role = role
        self.title = label("", "value")
        self.info = label("", "muted")
        self.action = button("", self.choose)
        mark = label()
        icon = glyph("trainer", LIME) if role == "trainer" else glyph("heart", RED)
        mark.setPixmap(icon.pixmap(22, 22))
        labels = QVBoxLayout()
        labels.setSpacing(3)
        labels.addWidget(self.title)
        labels.addWidget(self.info)
        line = row(mark, None, self.action, gap=12)
        line.insertLayout(1, labels)
        line.setContentsMargins(0, 0, 0, 0)
        self.setLayout(line)
        self.title.setFixedWidth(184)
        self.info.setFixedWidth(184)

    def update_status(self, sample):
        link = self.sensors.links[self.role]
        candidates = self.sensors.candidates(self.role)
        trainer = self.role == "trainer"
        name = "Smart trainer" if trainer else "Heart rate monitor"
        detail = "Power, cadence and speed" if trainer else "Optional Bluetooth strap"
        self.action.setEnabled(bool(link.id or candidates))
        self.action.setVisible(bool(link.id or candidates))
        if link.id:
            selected = next((d for d in candidates if d["id"] == link.id), None)
            if selected:
                name = selected["name"]
            self.action.setText("Disconnect")
            if link.no_contact:
                detail = "Check strap contact"
            elif link.state == "Connected":
                if trainer:
                    detail = f"{number(sample.get('power_w'))} W  ·  {number(sample.get('cadence_rpm'))} rpm"
                else:
                    detail = f"{number(sample.get('heart_rate_bpm') if sample.get('heart_rate_source') == 'HR' else None)} bpm"
                detail = "Connected  ·  " + detail
            elif link.state == "Connecting…":
                detail = link.state
            else:
                detail = "Reconnecting…"
        elif candidates:
            detail = candidates[0]["name"] if len(candidates) == 1 else f"{len(candidates)} devices found"
            self.action.setText("Connect" if len(candidates) == 1 else "Choose…")
        self.title.setText(self.title.fontMetrics().elidedText(name, Qt.ElideRight, self.title.width()))
        self.info.setText(self.info.fontMetrics().elidedText(detail, Qt.ElideRight, self.info.width()))
        self.setToolTip(f"{name} · {detail}")

    def choose(self):
        if self.sensors.links[self.role].id:
            self.sensors.disconnect_role(self.role)
            return
        devices = self.sensors.candidates(self.role)
        if len(devices) == 1:
            self.sensors.select(self.role, devices[0]["id"])
        elif devices:
            menu = QMenu(self)
            for device in devices:
                name = device["name"].replace("&", "&&")[:55]
                entry = menu.addAction(f"{name}   ·   {device['id'][-5:]}")
                entry.setData(device["id"])
            action = menu.exec(self.action.mapToGlobal(QPoint(0, self.action.height())))
            if action:
                self.sensors.select(self.role, action.data())
            menu.deleteLater()


class DevicePanel(QWidget):
    def __init__(self, sensors):
        super().__init__()
        self.sensors = sensors
        self.searched = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(9)
        self.scan = button("Scan", self.begin, "link")
        self.scan.setIcon(glyph("bluetooth", LIME))
        layout.addLayout(row(label("BLUETOOTH DEVICES", "section"), None, self.scan))
        card = QFrame()
        card.setObjectName("card")
        group = QVBoxLayout(card)
        group.setContentsMargins(15, 14, 14, 14)
        group.setSpacing(14)
        self.devices = {role: DeviceRow(sensors, role) for role in ("trainer", "hr")}
        group.addWidget(self.devices["trainer"])
        self.ratings = label("", "muted", True)
        group.addWidget(self.ratings)
        group.addWidget(rule())
        group.addWidget(self.devices["hr"])
        layout.addWidget(card)
        self.feedback = label("", "notice", True)
        layout.addWidget(self.feedback)
        self.refresh()

    def begin(self):
        self.searched = True
        self.sensors.scan()
        self.refresh()

    def refresh(self):
        sensors = self.sensors
        sample = sensors.readings()
        for device in self.devices.values():
            device.update_status(sample)
        profile = sensors.resistance.profile
        self.ratings.setVisible(profile is not None)
        if profile:
            self.ratings.setText(f"Max power   {profile.watts_at_20:,} W at 20 km/h  ·  {profile.watts_at_40:,} W at 40 km/h")
            self.ratings.setToolTip("Maximum trainer power from the Elite Direto XR / XR-T profile")
        self.scan.setEnabled(not sensors.scanning)
        self.scan.setText("Scanning…" if sensors.scanning else "Scan")
        message = sensors.message
        if not message and self.searched and not sensors.scanning and not sensors.devices:
            message = "No devices found. Wake your sensors and scan again."
        self.feedback.setText(message)
        self.feedback.setVisible(bool(message))


class WorkoutDialog(QDialog):
    def __init__(self, setup):
        super().__init__(setup)
        self.setWindowTitle("vbr · Ride options")
        self.setFixedWidth(382)
        layout = content(self, 12)
        self.settings = setup.settings
        prefs = self.settings
        self.ftp = spin(0, 1000, prefs.ftp, " W", "Not set")
        self.mass = spin(35, 250, prefs.mass, " kg")
        self.ceiling = spin(50, 800, prefs.ceiling, " W")
        self.intensity = spin(50, 120, prefs.intensity, "%")
        layout.addWidget(label("Ride options", "title"))
        form = QFormLayout()
        form.setSpacing(10)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        for text, widget in (("FTP", self.ftp), ("Intensity", self.intensity), ("Personal ERG limit", self.ceiling),
                             ("Rider + bike", self.mass)):
            form.addRow(text, widget)
        layout.addLayout(form)
        layout.addWidget(label("Without an FTP value, targets use a 200 W preview. "
                               "vbr detects trainer limits automatically. Your personal limit caps the power "
                               "vbr can request when you enable ERG.", "muted", True))
        self.error = label("", "notice", True)
        self.error.hide()
        layout.addWidget(self.error)
        apply = button("Apply", self.apply, "primary")
        apply.setDefault(True)
        layout.addLayout(row(button("Cancel", self.reject, "flat"), apply))

    def apply(self):
        changed = {key: getattr(self, key).value() for key in ("mass", "ftp", "ceiling", "intensity")}
        if not replace(self.settings, **changed).save():
            self.error.setText("Could not save your settings. Check the data folder and try again.")
            self.error.show()
            return
        for key, value in changed.items():
            setattr(self.settings, key, value)
        self.accept()


class Setup(QDialog):
    startRequested = Signal(bool)

    def __init__(self, settings, sensors):
        super().__init__()
        self.settings = settings
        self.sensors = sensors
        self.library = Library(settings.folder, settings.custom)
        self.mode = "open"
        self.gpx = None
        self.early = Limit("full")
        self.setWindowTitle("vbr · Ride setup")
        self.setFixedWidth(818)
        layout = content(self, 12)
        layout.setContentsMargins(20, 12, 20, 18)
        close = button("", self.reject, "flat", "close")
        close.setToolTip("Quit vbr")
        close.setAccessibleName("Quit vbr")
        close.setFixedWidth(38)
        self.basis = label("", "muted")
        self.strava_button = button("Strava", None)
        self.strava_button.setToolTip("Connect Strava or manage saved access")
        self.options = button("Options", self.edit_options)
        layout.addLayout(row(label("vbr", "brand"), label("Ride setup", "value"), None,
                             self.basis, self.strava_button, self.options, close, gap=13))
        layout.addWidget(rule())
        panels = QHBoxLayout()
        panels.setSpacing(24)
        layout.addLayout(panels)
        devices = QVBoxLayout()
        devices.setSpacing(9)
        self.devices = DevicePanel(sensors)
        self.devices.setFixedWidth(376)
        devices.addWidget(self.devices)
        devices.addSpacing(3)
        devices.addWidget(label("WIDGET LAYOUT", "section"))
        controls = row()
        self.layouts = QButtonGroup(self)
        for index, (key, title) in enumerate((("card", "Card"), ("strip", "Compact strip"))):
            choice = button(title, lambda checked, k=key: self.set_layout(k), "choice", key)
            choice.setCheckable(True)
            self.layouts.addButton(choice, index)
            controls.addWidget(choice, 1)
        devices.addLayout(controls)
        self.ramp_limit = QComboBox()
        self.ramp_limit.setAccessibleName("Ramp test limit")
        self.ramp_limit.addItem("Trainer limit  ·  Automatic", "trainer")
        self.ramp_limit.addItem("Personal limit", "personal")
        devices.addWidget(self.ramp_limit)
        self.ramp_consent = None
        self.erg = QCheckBox("Let vbr control trainer resistance (ERG)")
        devices.addWidget(self.erg)
        self.ramp_hint = label("", "muted", True)
        self.ramp_hint.setFixedWidth(376)
        devices.addWidget(self.ramp_hint)
        self.notice = label("", "notice", True)
        self.notice.setFixedWidth(376)
        self.notice.hide()
        devices.addWidget(self.notice)
        devices.addStretch()
        self.start = button("Start ride", lambda: self.startRequested.emit(False), "primary")
        self.preview = button("Try demo", lambda: self.startRequested.emit(True), "flat")
        actions = row(self.preview, self.start)
        actions.setStretch(1, 1)
        devices.addLayout(actions)
        panels.addLayout(devices)
        panels.addLayout(self.planner(), 1)
        self.erg.clicked.connect(self.refresh)
        self.ramp_limit.currentIndexChanged.connect(self.refresh)
        self.sync()

    def planner(self):
        layout = QVBoxLayout()
        layout.setSpacing(9)
        self.choice = QComboBox()
        self.choice.setAccessibleName("Ride mode")
        for key, title in MODES.items():
            self.choice.addItem(title, key)
        self.choice.currentIndexChanged.connect(self.change_mode)
        mode_row = row(label("RIDE MODE", "section"), self.choice, gap=16)
        mode_row.setStretch(1, 1)
        layout.addLayout(mode_row)
        self.pattern = QComboBox()
        self.pattern.setAccessibleName("Freeride pattern")
        self.pattern.addItems(plans("freeride"))
        layout.addWidget(self.pattern)
        self.workouts = button("Workouts", lambda: self.browse(), "link")
        self.new = button("+ New workout", lambda: self.browse("new"))
        self.edit = button("Make a copy", lambda: self.browse("edit"))
        self.profile = PlanPreview(self.settings)
        self.workout_actions = QWidget()
        actions = row(self.workouts, self.new, self.edit, gap=6)
        actions.setContentsMargins(0, 0, 0, 0)
        self.workout_actions.setLayout(actions)
        layout.addWidget(self.profile)
        layout.addWidget(self.workout_actions)
        self.course = button("Choose GPX…", self.load_course, icon="folder")
        self.reset = button("Pine Pass", lambda: self.set_course(None))
        layout.addLayout(row(self.course, self.reset))
        self.mode_hint = label("", "muted", True)
        self.mode_hint.setFixedWidth(372)
        layout.addWidget(self.mode_hint)
        self.goal_title = label("", "section")
        self.length_button = button("", self.edit_length)
        self.length_button.setMinimumWidth(186)
        layout.addLayout(row(self.goal_title, None, self.length_button))
        self.hint = label("", "muted", True)
        self.hint.setFixedWidth(372)
        layout.addWidget(self.hint)
        self.layout_preview = LayoutPreview(self.settings)
        layout.addWidget(self.layout_preview, 1)
        return layout

    @property
    def selected(self):
        return self.library.get(self.settings.workout_id) or self.library.get("tempo")

    @property
    def limit(self):
        if self.mode == "freeride":
            return self.settings.freeride_limit()
        if self.mode == "open":
            return self.settings.open_limit()
        return Limit("full") if self.mode in FTP_TESTS else self.early

    @property
    def natural(self):
        if self.mode == "training":
            return self.selected.duration
        return self.gpx.length if self.gpx else 4000

    def change_mode(self):
        self.mode = self.choice.currentData()
        self.early = Limit("full")
        self.sync()

    def set_layout(self, key):
        self.settings.layout = key
        self.layout_preview.update()
        if not self.settings.save():
            self.warn("Could not remember the layout.")

    def sync(self):
        with QSignalBlocker(self.choice):
            self.choice.setCurrentIndex(self.choice.findData(self.mode))
        self.layouts.button(int(self.settings.layout == "strip")).setChecked(True)
        self.notice.hide()
        self.erg.setChecked(False)
        prefs = self.settings
        basis = f"{prefs.ftp} W FTP" if prefs.ftp else "200 W preview FTP"
        self.basis.setText(f"{basis}   ·   {prefs.intensity}% intensity")
        if self.mode == "ramp_test":
            self.basis.setText("Ramp test   ·   +20 W/min")
            self.ramp_limit.setItemText(1, f"Personal limit  ·  {prefs.ceiling:,} W")
        training = self.mode == "training"
        self.profile.setVisible(training)
        self.layout_preview.setVisible(not training)
        self.layout_preview.show_mode(self.mode)
        self.workout_actions.setVisible(training)
        self.pattern.setVisible(self.mode == "freeride")
        self.course.setVisible(self.mode == "gpx")
        self.reset.setVisible(self.mode == "gpx" and self.gpx is not None)
        self.mode_hint.setVisible(not training)
        self.length_button.setVisible(self.mode not in FTP_TESTS)
        self.goal_title.setVisible(self.mode not in FTP_TESTS)
        self.goal_title.setText("STOP EARLY" if self.mode in ("training", "gpx") else "RIDE LENGTH")
        self.hint.setVisible(self.mode not in FTP_TESTS)
        self.ramp_limit.setVisible(self.mode == "ramp_test")
        self.ramp_hint.setVisible(self.mode == "ramp_test")
        if training:
            self.profile.set_plan(self.selected)
            self.edit.setText("Make a copy" if self.selected.builtin else "Edit")
            if self.library.error:
                self.warn(self.library.error)
        elif self.mode == "gpx":
            self.mode_hint.setText(f"Imported track  ·  {self.gpx.length/1000:.2f} km  ·  {self.gpx.ascent:.0f} m up"
                                   if self.gpx else "Pine Pass  ·  4 km. Import a GPX track to use its grade.")
        elif self.mode == "freeride":
            self.mode_hint.setText("Follow changing power targets on the Pine Pass loop.")
        elif self.mode == "ftp_test":
            self.mode_hint.setText("Warm up for 5 min, then ride for 20 min at your highest steady power. "
                                   "Use manual resistance (ERG off).\n\n"
                                   "FTP is 95% of your 20 min average, including 0 W. "
                                   "Pausing during the effort invalidates the result.")
        elif self.mode == "ramp_test":
            self.mode_hint.setText("ERG sets an 80 W warm-up for 5 min, then 100 W and another 20 W every minute. "
                                   "No previous FTP needed.\n\n"
                                   "When you can’t hold the target, stop pedaling or press the red stop button. "
                                   "FTP is 75% of your best 60 seconds after warm-up.")
        else:
            self.mode_hint.setText("Connect a trainer, a heart rate monitor or both. "
                                   "You can also try the widget with simulated readings.")
        goal = goal_name(self.limit, self.mode)
        self.length_button.setText(self.length_button.fontMetrics().elidedText(goal, Qt.ElideRight, 208))
        self.length_button.setToolTip(goal)
        self.hint.setText(stop_hint(self.mode, self.limit, self.natural))
        self.refresh()
        self.adjustSize()

    def edit_options(self):
        dialog = WorkoutDialog(self)
        if dialog.exec():
            self.sync()
        dialog.deleteLater()

    def edit_length(self):
        dialog = LengthDialog(self, self.mode, self.limit, self.natural)
        if dialog.exec():
            self.apply_length(dialog.limit)
        dialog.deleteLater()

    def apply_length(self, goal):
        if self.mode == "freeride":
            self.settings.freeride_kind = goal.kind
            self.settings.freeride_value = goal.value
        elif self.mode == "open":
            self.settings.open_metres = goal.value if goal.kind == "distance" else 0
            self.settings.minutes = goal.value // 60 if goal.kind == "time" else 0
        elif self.mode not in FTP_TESTS:
            self.early = goal
        self.sync()
        if self.mode in ("freeride", "open") and not self.settings.save():
            self.warn("Could not save the selected ride length.")

    def browse(self, action="browse"):
        before = self.selected
        dialog = Browser(self)
        if action == "new":
            proceed = dialog.create()
        elif action == "edit":
            proceed = dialog.open_editor(before, before.builtin)
        else:
            proceed = True
        if proceed:
            dialog.exec()
        current = dialog.chosen or self.library.get(before.id) or self.library.get("tempo")
        if current != before:
            self.early = Limit("full")
        self.settings.workout_id = current.id
        self.sync()
        if current != before and not self.settings.save():
            self.warn("Could not remember the selected workout.")
        dialog.deleteLater()

    def load_course(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load a local course", "", "GPX files (*.gpx *.GPX)")
        if path:
            try:
                self.set_course(load_gpx(Path(path)))
            except ValueError as exc:
                self.warn(str(exc))

    def set_course(self, profile):
        self.gpx = profile
        self.early = Limit("full")
        self.sync()

    def make_ride(self, seed=None, demo=False):
        p = self.settings
        ceiling = self.test_ceiling(demo) if self.mode == "ramp_test" else None
        return Ride(mode=self.mode, ftp=p.ftp or 200, plan=self.selected if self.mode == "training" else self.pattern.currentIndex(),
                    intensity=p.intensity, mass=p.mass, gpx=self.gpx, limit=self.limit, seed=seed, ramp_limit=ceiling)

    def test_ceiling(self, demo=False):
        control = self.sensors.resistance
        personal = self.ramp_limit.currentData() == "personal"
        if demo or not control.available:
            return self.settings.ceiling if personal else None
        return min(self.settings.ceiling, control.trainer_maximum) if personal else control.trainer_maximum

    def refresh_ramp(self, sample):
        resistance = self.sensors.resistance
        limit = self.test_ceiling()
        link = self.sensors.links["trainer"]
        consent = (link.id, link.seq, self.ramp_limit.currentData(), limit)
        if consent != self.ramp_consent:
            self.erg.setChecked(False)
            self.ramp_consent = consent
        ready = "power_w" in sample and resistance.available and resistance.state == "off"
        last = last_target(limit) if limit else 0
        self.erg.setVisible(True)
        self.erg.setEnabled(ready and bool(last))
        if not self.erg.isEnabled():
            self.erg.setChecked(False)
        status = "Connect an ERG trainer to start"
        if resistance.state == "releasing":
            status = "Waiting for ERG reset…"
        if ready:
            status = f"Allow ERG up to {limit:,} W for this test"
        self.erg.setText(status)
        if self.ramp_limit.currentData() == "trainer" and (last or limit is None):
            self.ramp_hint.setText(f"For this test only, trainer limits replace your {self.settings.ceiling:,} W "
                                   "personal limit. Power increases one step at a time.")
        elif last:
            self.ramp_hint.setText(f"Last available step   {last} W. Completing it ends the test without an FTP estimate.")
        else:
            self.ramp_hint.setText("The test needs at least 100 W. Check the trainer range and your limit in Options.")
        self.start.setText("Start ramp test")
        self.start.setToolTip("Connect a trainer and allow ERG for this test.")
        self.start.setEnabled(self.erg.isEnabled() and self.erg.isChecked())

    def refresh(self):
        self.devices.refresh()
        s = self.sensors
        sample = s.readings()
        if self.mode == "ramp_test":
            self.refresh_ramp(sample)
        else:
            self.refresh_ride(sample)
        if self.isVisible() and self.height() != self.sizeHint().height():
            self.adjustSize()

    def refresh_ride(self, sample):
        s = self.sensors
        trainer = "power_w" in sample
        hr_only = self.mode == "open" and not s.links["trainer"].id and "heart_rate_bpm" in sample
        needs_distance = self.limit.kind == "distance"
        self.start.setText("Trainer required" if hr_only and needs_distance else
                           "Start with heart rate" if hr_only else "Start ride")
        self.start.setEnabled(trainer or (hr_only and not needs_distance))
        self.start.setToolTip("Connect a trainer, or use a heart rate sensor alone for an open ride without a distance goal.")
        target = self.mode in ("training", "freeride", "gpx")
        self.erg.setVisible(target)
        allowed = target and trainer and self.settings.ftp > 0 and s.resistance.available
        if not allowed or s.resistance.state != "off" or self.settings.ceiling < s.resistance.minimum:
            self.erg.setChecked(False)
            self.erg.setEnabled(False)
            self.erg.setText("ERG requires FTP and a compatible trainer")
        else:
            self.erg.setEnabled(True)
            limit = s.resistance.power_limit(sample, self.settings.ceiling)
            self.erg.setText(f"Allow trainer control (ERG) up to {limit} W")

    def warn(self, message):
        self.notice.setText(message)
        self.notice.show()
        self.adjustSize()
