from time import monotonic

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialog, QInputDialog

from helpers.export_fit import build_fit
from helpers.strava import Strava
from .limits import Limit
from .overlay import Overlay
from .ride import Ride
from .sensors import Sensors
from .session import Session, preview
from .setup import DevicePanel, Setup, button, content, label
from .summary import Summary
from .upload import Upload


class Controller:
    def __init__(self, settings, sensors=None, clock=monotonic):
        self.settings = settings
        self.clock = clock
        self.sensors = sensors or Sensors()
        self.strava = Strava(settings.folder, build_fit)
        self.session = None
        self.summary = None
        self.panel = None
        self.setup = Setup(settings, self.sensors)
        self.setup.strava_button.clicked.connect(self.configure_strava)
        self.setup.startRequested.connect(self.start)
        self.setup.rejected.connect(QApplication.quit)
        self.overlay = Overlay(settings)
        self.overlay.pauseRequested.connect(self.toggle_pause)
        self.overlay.finishRequested.connect(self.finish)
        self.overlay.ergRequested.connect(self.toggle_erg)
        self.overlay.releaseRequested.connect(self.release_erg)
        self.overlay.demoRequested.connect(self.demo_power)
        self.overlay.devicesRequested.connect(self.devices)
        self.timer = QTimer(interval=250)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        QApplication.instance().aboutToQuit.connect(self.shutdown)

    def home(self):
        if self.summary:
            self.summary.deleteLater()
            self.summary = None
            self.setup.early = Limit("full")
        self.session = None
        self.setup.sync()
        self.setup.show()
        self.setup.adjustSize()

    def configure_strava(self):
        panel = Upload(self.setup, self.strava)
        panel.exec()
        panel.deleteLater()

    def start(self, demo=False, previous=None, reference=False):
        if self.session:
            return
        self.sensors.poll()
        self.setup.refresh()
        try:
            if reference:
                demo = True
                ride = Ride()
            elif previous:
                ride = previous.ride.restart()
            else:
                ride = self.setup.make_ride(demo=demo)
            if ride.ramp and not demo and not self.setup.erg.isChecked():
                raise ValueError("Allow ERG for this ramp test before starting.")
            if demo:
                self.sensors.leave_devices()
            self.session = Session(ride, self.sensors, self.settings, demo, self.clock)
            if previous and demo:
                self.session.manual_watts = previous.manual_watts
                self.session.sample = preview(ride, previous.manual_watts)
        except ValueError as exc:
            self.setup.show()
            self.setup.warn(str(exc))
            return
        if not demo and self.setup.erg.isChecked():
            self.session.toggle_erg()
        self.setup.erg.setChecked(False)
        self.setup.hide()
        self.overlay.reflow()
        self.refresh()
        self.overlay.show()

    def refresh(self):
        session = self.session
        resistance = self.sensors.resistance
        if resistance.enabled:
            self.overlay.erg_action = "Turn off ERG    R"
        elif session.can_control and resistance.state == "off":
            limit = resistance.power_limit(session.sample, session.erg_limit)
            self.overlay.erg_action = f"Enable ERG up to {limit} W"
        else:
            self.overlay.erg_action = ""
        self.overlay.display(session.readout())

    def tick(self):
        self.sensors.poll()
        if self.panel:
            self.panel.refresh()
        if self.summary:
            self.summary.control_status()
        elif self.session:
            self.session.tick()
            if self.session.ended:
                self.finish()
            else:
                self.refresh()
        elif self.setup.isVisible() and self.sensors.worker:
            self.setup.refresh()

    def toggle_pause(self):
        if self.session.ride.paused:
            self.sensors.poll()
            self.session.resume()
        else:
            self.session.pause()
        self.refresh()

    def toggle_erg(self):
        self.session.toggle_erg()
        if self.session.ended:
            self.finish()
        else:
            self.refresh()

    def release_erg(self):
        if self.session and not self.session.demo and self.sensors.resistance.enabled:
            self.toggle_erg()

    def demo_power(self, follow):
        session = self.session
        if not session or not session.demo:
            return
        if follow:
            session.manual_watts = None
        else:
            self.overlay.hide()
            self.timer.stop()
            watts, ok = QInputDialog.getInt(None, "vbr · Demo", "Manual power (W)",
                                            int(session.sample["power_w"]), 0, 2000, 5)
            if ok:
                session.manual_watts = watts
            session.last = self.clock()
            self.timer.start()
            self.overlay.show()
        session.sample = preview(session.ride, session.manual_watts)
        self.refresh()

    def devices(self):
        self.session.pause()
        self.overlay.hide()
        dialog = QDialog()
        dialog.setWindowTitle("vbr · Devices")
        dialog.setFixedWidth(426)
        layout = content(dialog)
        self.panel = DevicePanel(self.sensors)
        layout.addWidget(self.panel)
        layout.addWidget(label("The ride is paused. Resume from the widget when ready.", "muted", True))
        layout.addWidget(button("Back to widget", dialog.accept, "primary"))
        dialog.exec()
        self.panel = None
        dialog.deleteLater()
        self.refresh()
        self.overlay.show()

    def finish(self):
        if self.summary or not self.session:
            return
        if self.session.ride.ramp and not self.session.ended and not self.session.demo:
            self.sensors.poll()
        self.session.finish()
        self.overlay.hide()
        self.summary = Summary(self.session, self.strava)
        self.summary.rejected.connect(QApplication.quit)
        self.summary.accepted.connect(self.home)
        self.summary.again.connect(self.repeat)
        self.summary.show()

    def repeat(self):
        previous = self.session
        self.summary.hide()
        if previous.ride.ramp and not previous.demo:
            self.home()
            return
        self.summary.deleteLater()
        self.summary = None
        self.session = None
        self.setup.sync()
        self.start(previous.demo, previous)

    def shutdown(self):
        self.timer.stop()
        self.overlay.hide()
        if self.session:
            self.session.finish()
        self.sensors.stop()
