import sys
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QCheckBox, QDialog, QLineEdit

from helpers.strava import ORIGIN, StravaError
from .setup import content
from .style import button, label, row


class Upload(QDialog):
    def __init__(self, parent, service, ride_id=None, include_hr=False):
        super().__init__(parent)
        self.service = service
        self.ride_id = ride_id
        self.include_hr = include_hr
        self.setWindowTitle("vbr · Strava")
        self.setFixedWidth(420)
        self.worker = ThreadPoolExecutor(1)
        self.pending = None
        self.poll = QTimer(self, interval=100)
        self.poll.timeout.connect(self.receive)
        self.status_timer = QTimer(self, interval=2000, singleShot=True)
        self.status_timer.timeout.connect(self.check_status)
        self.finished.connect(self.status_timer.stop)
        self.checks_left = 5
        self.editor_url = None
        self.finished.connect(lambda: self.worker.shutdown(wait=False))
        self.view = ""
        layout = content(self)
        self.heading = label("", "title")
        layout.addWidget(self.heading)
        self.info = label("", "muted", True)
        layout.addWidget(self.info)
        self.client = QLineEdit()
        self.client.setPlaceholderText("Client ID")
        self.api = button("Open Strava API settings", self.open_settings, "link")
        self.copy = button("Copy authorization link", self.copy_link)
        self.redirect = QLineEdit()
        self.redirect.setPlaceholderText("Paste the full return URL")
        self.redirect.setEchoMode(QLineEdit.Password)
        self.secret = QLineEdit()
        self.secret.setPlaceholderText("Client secret")
        self.secret.setEchoMode(QLineEdit.Password)
        self.remember = QCheckBox("Remember on this computer with systemd-creds")
        for field in (self.api, self.client, self.copy, self.redirect, self.secret, self.remember):
            layout.addWidget(field)
        self.notice = label("", "notice", True)
        layout.addWidget(self.notice)
        self.action = button("", self.proceed, "primary")
        self.forget = button("Forget access", lambda: self.submit("forget"), "flat")
        self.dismiss = button("Close", self.reject)
        layout.addWidget(self.action)
        layout.addLayout(row(self.forget, None, self.dismiss))
        self.show_page("loading")
        self.submit("open")

    def open_settings(self):
        url = QUrl(f"https://{ORIGIN}/settings/api")
        if not QDesktopServices.openUrl(url):
            self.notice.setText(f"Open {url.toString()} in your browser.")
            self.notice.show()
            self.adjustSize()

    def copy_link(self):
        QApplication.clipboard().setText(self.url)
        self.copy.setText("Copied  ·  Copy again")

    def show_page(self, view, message="", remembered=False, unlock_failed=False):
        self.view = view
        hr = "including heart rate" if self.include_hr else "without heart rate"
        pages = {
            "loading": ("Checking your local connection…", ""),
            "setup": ("Enter your Strava API Client ID. Use 127.0.0.1 as the callback domain in your API settings.",
                      "Create sign-in link"),
            "authorize": ("Open the link in your browser and approve activity uploads. The return page will not "
                          "load. Copy the full URL from the address bar and paste it here.", "Authorize"),
            "ready": (f"Send this ride as a virtual cycling FIT file {hr}. Check visibility on Strava after upload.",
                      "Upload now"),
            "pending": ("Strava is processing this activity.", "Check status"),
            "uncertain": ("Upload unconfirmed. Check your Strava activities before trying again.", ""),
            "done": ("Upload complete.", ""),
        }
        text, action = pages[view]
        offer = view == "done" and self.editor_url is not None
        title = "Strava settings" if self.ride_id is None else "Upload to Strava"
        self.dismiss.setText("No, thanks" if offer else "Close")
        if offer:
            title = "Add your ride card?"
            text = f"{message} Open the activity editor in your browser to add the JPG as a photo."
            action = "Yes, open editor"
            message = ""
        elif view == "ready" and self.ride_id is None:
            title = "Strava connected"
            scope = "Access saved on this computer." if remembered else "Connected for this session."
            text = f"{scope} Choose Upload to Strava in the ride summary to send a ride."
            action = ""
        elif view == "pending" and self.status_timer.isActive():
            text = "Strava is processing this activity. Checking automatically…"
            action = ""
        self.heading.setText(title)
        self.info.setText(text)
        self.api.setVisible(view == "setup")
        self.client.setVisible(view == "setup")
        for field in (self.copy, self.redirect, self.secret):
            field.setVisible(view == "authorize")
        self.remember.setVisible(view == "authorize" and sys.platform == "linux")
        self.action.setText(action)
        self.action.setVisible(bool(action))
        self.forget.setVisible(view in ("ready", "done") or unlock_failed)
        self.notice.setText(message)
        self.notice.setVisible(bool(message))
        self.adjustSize()
        if offer:
            self.dismiss.setFocus()

    def proceed(self):
        if self.view == "setup":
            self.submit("begin", client_id=self.client.text())
        elif self.view == "authorize":
            self.submit("authorize", redirect=self.redirect.text(), secret=self.secret.text(),
                        remember=self.remember.isChecked())
            self.secret.clear()
            self.redirect.clear()
        elif self.view == "ready" and self.ride_id is not None:
            self.submit("upload", include_hr=self.include_hr)
        elif self.view == "pending":
            self.submit("status")
        elif self.view == "done" and self.editor_url is not None:
            self.accept()

    def check_status(self):
        self.checks_left -= 1
        self.submit("status")

    def reject(self):
        if not self.pending:
            super().reject()

    def submit(self, command, **fields):
        if self.pending:
            return
        self.status_timer.stop()
        self.setEnabled(False)
        self.notice.setText("Working…")
        self.notice.show()
        if self.ride_id is not None:
            fields["ride"] = self.ride_id
        self.pending = self.worker.submit(self.service.handle, dict(cmd=command, **fields))
        self.poll.start()

    def receive(self):
        if not self.pending.done():
            return
        self.poll.stop()
        result, self.pending = self.pending, None
        self.setEnabled(True)
        try:
            response = result.result()
        except (StravaError, OSError, ValueError) as error:
            message = str(error) if isinstance(error, StravaError) else "Cannot complete the request."
            page = self.view
            if page == "loading" or page in ("ready", "pending") and not self.service.account:
                page = "setup"
            elif page == "pending" and self.ride_id not in self.service.uploads:
                page = "ready"
            self.show_page(page, message, unlock_failed=self.view == "loading")
            return
        screen = response["screen"]
        if screen == "authorize":
            self.url = response["url"]
        if screen == "pending" and self.checks_left:
            self.status_timer.start()
        self.editor_url = None
        if screen == "done" and response.get("activity_id"):
            self.editor_url = QUrl(f"https://{ORIGIN}/activities/{response['activity_id']}/edit")
        self.show_page(screen, response.get("message") or response.get("warning", ""), response.get("remembered", False))
