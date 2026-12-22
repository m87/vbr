from dataclasses import replace
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QCheckBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QVBoxLayout

from .progress import completed_distance, result_detail, result_title
from .ride_image import archive_image, ride_image, save_image
from .setup import MODES, content, rule
from .strava_card import StravaCard
from .style import button, elapsed, label, number, row
from .upload import Upload


class Summary(QDialog):
    again = Signal()

    def __init__(self, session, strava):
        super().__init__()
        self.session = session
        self.strava = strava
        self.setWindowTitle("vbr · Ride summary")
        self.setFixedWidth(720)
        layout = content(self)
        ride = session.ride
        status = "DEMO" if session.demo else "RIDE SUMMARY"
        layout.addLayout(row(label("vbr", "brand"), label(status, "section"), None,
                             label(result_title(ride), "title")))
        layout.addWidget(rule())
        columns = QHBoxLayout()
        columns.setSpacing(22)
        layout.addLayout(columns)
        stats = QFrame()
        stats.setObjectName("card")
        group = QVBoxLayout(stats)
        group.setSpacing(12)
        group.setContentsMargins(16, 15, 16, 15)
        group.addLayout(row(label("Ride time"), None, label(elapsed(ride.active), "title")))
        group.addWidget(rule())
        if not session.heart_only:
            length = completed_distance(ride.distance)
            group.addLayout(row(label("Distance"), None, label(length, "value")))
            if ride.profile:
                group.addLayout(row(label("Elevation gain"), None, label(f"{ride.ascent:.0f} m", "value")))
            power_label = "Ride avg / peak power" if ride.mode in ("ftp_test", "ramp_test") else "Avg / peak power"
            group.addLayout(row(label(power_label), None,
                                label(f"{number(ride.avg_power)} / {number(ride.peak_power)} W", "value")))
        if session.cadence_seconds:
            rpm = session.cadence_sum / session.cadence_seconds
            group.addLayout(row(label("Average cadence"), None, label(f"{number(rpm)} rpm", "value")))
        if session.pulse_seconds:
            avg = session.pulse_sum / session.pulse_seconds
            group.addLayout(row(label("Avg / peak heart rate"), None,
                                label(f"{number(avg)} / {number(session.max_pulse)} bpm", "value")))
        group.addStretch()
        columns.addWidget(stats, 1)
        options = QVBoxLayout()
        columns.addLayout(options, 1)
        plan = ride.workout.selected
        name = plan.name if plan else MODES[ride.mode]
        heading = label("", "value")
        heading.setText(heading.fontMetrics().elidedText(name, Qt.ElideRight, 310))
        heading.setToolTip(name)
        options.addWidget(heading)
        self.outcome = label(result_detail(ride), "muted", True)
        options.addWidget(self.outcome)
        ftp = ride.estimated_ftp()
        if 0 < ftp <= 1000 and not session.demo:
            self.save_ftp = button(f"Use estimated FTP of {ftp} W", self.apply_ftp, "link")
            options.addWidget(self.save_ftp)
        elif (ride.mode == "ftp_test" or ftp > 1000) and not session.demo:
            reason = ("FTP is above the 1,000 W settings limit." if ftp > 1000 else
                      "No estimate. Complete the full 20-minute effort with power and without pausing.")
            options.addWidget(label(reason, "notice", True))
        self.erg_notice = label("", "notice", True)
        options.addWidget(self.erg_notice)
        self.control_status()
        self.hr = QCheckBox("Include heart rate in FIT and Strava")
        self.hr.setEnabled(bool(session.pulse_seconds))
        error = ""
        if session.demo:
            options.addWidget(label("Simulated readings. No activity was recorded.", "muted", True))
        else:
            error = session.log.error
            if session.log.ride_id:
                self.image = ride_image(session)
                if not archive_image(session, self.image):
                    error = "Could not archive the image. Use Save JPG to try another folder."
                options.addWidget(self.hr)
                options.addLayout(row(button("Save FIT", self.save, icon="export"),
                                      button("Save JPG", self.save_jpg, icon="export")))
                options.addWidget(button("Upload to Strava…", self.upload))
        self.notice = label(error, "notice", True)
        self.notice.setVisible(bool(error))
        options.addWidget(self.notice)
        options.addStretch()
        repeat = "Set up another test" if ride.ramp and not session.demo else "Ride again"
        self.replay = button(repeat, lambda: self.again.emit(), "primary")
        home = button("Ride setup", self.accept)
        home.setVisible(not ride.ramp or session.demo)
        layout.addLayout(row(button("Quit", self.reject, "flat"), None, home, self.replay))

    def control_status(self):
        status = self.session.sensors.resistance
        message = status.description() if status.state == "releasing" else status.warning
        self.erg_notice.setText(message)
        self.erg_notice.setVisible(bool(message))

    def apply_ftp(self):
        prefs = self.session.settings
        estimate = self.session.ride.estimated_ftp()
        saved = replace(prefs, ftp=estimate).save()
        if saved:
            prefs.ftp = estimate
        self.save_ftp.setText("FTP saved" if saved else "Could not save FTP · Retry")
        self.save_ftp.setEnabled(not saved)

    def choose_path(self, suffix):
        suggested = str(Path.home() / datetime.now().strftime(f"vbr-%Y%m%d-%H%M.{suffix}"))
        title = suffix.upper()
        path, _ = QFileDialog.getSaveFileName(self, f"Save {title} file", suggested, f"{title} (*.{suffix})")
        if not path:
            return None
        if not path.lower().endswith("." + suffix):
            path += "." + suffix
            if Path(path).exists():
                self.notice.setText("A file with that name exists. Choose a different name.")
                self.notice.show()
                return None
        return Path(path)

    def save(self):
        if path := self.choose_path("fit"):
            error = self.session.log.save_fit(path, self.hr.isChecked())
            self.notice.setText(error or "FIT file saved.")
            self.notice.show()

    def save_jpg(self):
        if path := self.choose_path("jpg"):
            self.notice.setText("JPG saved." if save_image(self.image, path) else "Could not save the image.")
            self.notice.show()

    def upload(self):
        panel = Upload(self, self.strava, self.session.log.ride_id, self.hr.isChecked())
        if panel.exec() == QDialog.Accepted and panel.editor_url is not None:
            card = StravaCard(self, panel.editor_url, self.image)
            card.share()
            card.deleteLater()
        panel.deleteLater()
