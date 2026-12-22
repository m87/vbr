import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import QPoint, Qt, QUrl
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from test_fit import decode
from vbr.app import Controller
from vbr.library import Block
from vbr.limits import Limit
from vbr.overlay import IntervalCue
from vbr.preferences import Settings
from vbr.ride import Ride
from vbr.ride_image import public_name
from vbr.selftest import TestRadio, wait_for
from vbr.sensors import Sensors
from vbr.session import Session
from vbr.setup import WorkoutDialog
from vbr.strava_card import StravaCard
from vbr.style import configure
from vbr.upload import Upload


class WidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        configure(cls.app)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.now = 0
        self.sensors = Sensors(TestRadio, lambda: self.now)
        self.c = Controller(Settings(self.folder), self.sensors, lambda: self.now)
        self.c.timer.stop()
        self.c.home()
        self.addCleanup(self.close)

    def close(self):
        self.c.shutdown()
        if self.sensors.worker:
            self.sensors.worker.join(2)
            self.assertFalse(self.sensors.worker.is_alive())
        self.app.aboutToQuit.disconnect(self.c.shutdown)
        for obj in (self.c.overlay, self.c.setup, self.c.summary):
            if obj:
                obj.hide()
                obj.deleteLater()
        self.app.processEvents()

    def connect(self, roles=("trainer", "hr")):
        panel = self.c.setup.devices
        panel.scan.click()
        wait_for(self.c, lambda: not self.sensors.scanning)
        for role in roles:
            panel.devices[role].action.click()
        wait_for(self.c, lambda: all(self.sensors.links[role].samples for role in roles))
        self.assertTrue(self.c.setup.start.isEnabled())

    def tick(self, dt):
        self.now += dt
        self.c.tick()

    def sample(self, role, **data):
        self.sensors.worker.emit("sample", role=role, seq=self.sensors.links[role].seq,
                                 source="HR" if role == "hr" else "FTMS", **data)
        self.sensors.poll()

    def test_preview_and_position_without_devices(self):
        self.assertFalse(self.c.setup.start.isEnabled())
        self.c.setup.preview.click()
        overlay = self.c.overlay
        self.assertTrue(overlay.isVisible())
        self.assertTrue(overlay.windowFlags() & Qt.WindowStaysOnTopHint)
        self.assertTrue(overlay.windowFlags() & Qt.WindowDoesNotAcceptFocus)
        self.assertTrue(overlay.testAttribute(Qt.WA_ShowWithoutActivating))
        self.tick(1)
        self.assertTrue(overlay.value.demo)
        self.assertGreater(overlay.value.power, 0)
        self.assertEqual(overlay.value.active, 1)
        overlay.pause_button.click()
        self.tick(1)
        self.assertEqual(overlay.value.active, 1)
        overlay.pause_button.click()
        self.tick(1)
        self.assertEqual(overlay.value.active, 2)
        overlay.layout_button.click()
        self.assertEqual(overlay.height(), 50)
        overlay.set_option("opacity", 70)
        overlay.set_option("scale", 125)
        overlay.set_option("corner", "Bottom left")
        self.assertTrue(overlay.screen().availableGeometry().contains(overlay.geometry()))
        saved = Settings.load(self.folder)
        self.assertEqual((saved.layout, saved.opacity, saved.scale, saved.corner),
                         ("strip", 70, 125, "Bottom left"))
        self.c.finish()
        self.assertTrue(self.c.summary.isVisible())
        self.assertIsNone(self.c.session.log)
        self.assertFalse(hasattr(self.c.summary, "image"))
        self.c.summary.accept()
        self.assertTrue(self.c.setup.isVisible())
        self.assertFalse(overlay.isVisible())
        self.assertIsNone(self.sensors.worker)
        self.assertFalse((self.folder / "rides").exists())

    def test_heart_only_lost_and_manually_resumed(self):
        self.connect(("hr",))
        self.c.setup.start.click()
        overlay = self.c.overlay
        self.assertTrue(overlay.value.heart_only)
        self.assertIsNone(overlay.value.power)
        self.assertEqual(overlay.value.pulse, 135)
        for _ in range(5):
            self.tick(2)
        self.assertTrue(overlay.value.paused)
        self.assertIsNone(overlay.value.pulse)
        before = overlay.value.active
        self.sample("hr", heart_rate_bpm=135)
        self.tick(1)
        self.assertTrue(overlay.value.paused)
        self.assertEqual(overlay.value.active, before)
        overlay.pause_button.click()
        self.tick(1)
        self.assertEqual(overlay.value.active, before + 1)
        self.assertEqual(overlay.value.distance, 0)
        self.c.finish()
        self.assertTrue(self.c.summary.isVisible())
        self.assertFalse(self.c.summary.hr.isChecked())
        self.c.summary.accept()
        self.assertTrue(self.c.setup.isVisible())

    def test_strap_loss_zero_watts_and_trainer_loss(self):
        self.connect()
        self.c.setup.start.click()
        for _ in range(6):
            self.sample("trainer", power_w=0)
            self.tick(2)
        value = self.c.overlay.value
        self.assertIsNone(value.pulse)
        self.assertEqual(value.power, 0)
        self.assertEqual(value.active, 12)
        self.assertFalse(value.paused)
        with patch.object(self.sensors.worker, "submit") as reconnect:
            self.tick(3)
            self.assertEqual(reconnect.call_args.args[0]["cmd"], "connect")
        self.assertTrue(self.c.overlay.value.paused)
        self.c.toggle_pause()
        self.assertTrue(self.c.overlay.value.paused)
        self.sample("trainer", power_w=202)
        self.tick(1)
        self.assertTrue(self.c.overlay.value.paused)
        self.c.toggle_pause()
        self.tick(1)
        self.assertEqual(self.c.overlay.value.active, 13)
        self.c.finish()
        self.c.shutdown()
        rows = [json.loads(line) for line in next(self.folder.rglob("*.jsonl")).read_text().splitlines()]
        self.assertEqual([r["kind"] for r in rows if r["kind"] != "record"],
                         ["start", "pause", "resume", "finish"])
        self.assertEqual(rows[-1]["active"], 13)

    def test_no_automatic_control_and_release_on_pause(self):
        self.connect()
        self.sensors.resistance.available = True
        self.sensors.resistance.maximum = 4000
        self.c.settings.ftp = 250
        self.c.setup.mode = "training"
        self.c.setup.sync()
        self.assertFalse(self.c.setup.erg.isChecked())
        self.c.setup.start.click()
        self.tick(1)
        self.assertFalse(self.sensors.resistance.enabled)
        self.c.toggle_erg()
        self.tick(1)
        self.assertEqual(self.sensors.resistance.requested, 60)
        self.c.toggle_pause()
        self.assertFalse(self.sensors.resistance.enabled)
        self.c.toggle_pause()
        self.assertFalse(self.sensors.resistance.enabled)
        self.tick(8)
        self.assertTrue(self.c.overlay.value.paused)

    def test_ftp_test_and_demo_cannot_arm_erg(self):
        self.connect()
        self.sensors.resistance.available = True
        self.c.settings.ftp = 250
        for ride, demo in ((Ride("ftp_test"), False), (Ride("open"), False), (Ride("training"), True)):
            session = Session(ride, self.sensors, self.c.settings, demo)
            session.toggle_erg()
            self.assertFalse(self.sensors.resistance.enabled)
            session.finish()

    def test_ftp_result_uses_effort_only_and_requires_confirmation(self):
        setup = self.c.setup
        setup.choice.setCurrentIndex(setup.choice.findData("ftp_test"))
        self.assertIn("95%", setup.mode_hint.text())
        self.assertTrue(setup.erg.isHidden())
        self.assertTrue(setup.length_button.isHidden())
        self.assertIn("Effort avg", setup.layout_preview.value.detail)
        self.connect(("trainer",))
        setup.start.click()
        self.assertIn("Warm-up", self.c.overlay.value.detail)
        for i in range(375):
            self.sample("trainer", power_w=100 if i < 75 else 250)
            self.tick(4)
            if i == 76:
                self.assertIn("Effort avg 250 W", self.c.overlay.value.detail)
                self.assertEqual(self.c.session.ride.estimated_ftp(), 0)
        summary = self.c.summary
        self.assertAlmostEqual(summary.session.ride.avg_power, 220)
        self.assertIn("250.0 W", summary.outcome.text())
        self.assertIn("238 W", summary.outcome.text())
        [path] = (self.folder / "summaries").glob("*.jpg")
        self.assertEqual(QImage(str(path)).size(), summary.image.size())
        self.assertEqual((self.c.settings.ftp, Settings.load(self.folder).ftp), (0, 0))
        with patch.object(Settings, "save", return_value=False):
            summary.save_ftp.click()
        self.assertTrue(summary.save_ftp.isEnabled())
        self.assertEqual(self.c.settings.ftp, 0)
        summary.save_ftp.click()
        self.assertEqual((self.c.settings.ftp, Settings.load(self.folder).ftp), (238, 238))
        summary.accept()
        self.assertIn("238 W FTP", setup.basis.text())
        setup.choice.setCurrentIndex(setup.choice.findData("open"))
        self.assertFalse(setup.layout_preview.value.detail)

    def test_ftp_signal_loss_in_effort_invalidates_estimate(self):
        setup = self.c.setup
        setup.choice.setCurrentIndex(setup.choice.findData("ftp_test"))
        self.connect(("trainer",))
        setup.start.click()
        for _ in range(76):
            self.sample("trainer", power_w=250)
            self.tick(4)
        self.tick(1)
        self.assertEqual(self.c.session.auto_pause, "Power lost")
        self.sample("trainer", power_w=250)
        self.c.toggle_pause()
        self.assertIn("No FTP estimate", self.c.overlay.value.detail)
        for _ in range(299):
            self.sample("trainer", power_w=250)
            self.tick(4)
        self.assertEqual(self.c.session.ride.finish_reason, "ftp_test")
        self.assertFalse(hasattr(self.c.summary, "save_ftp"))
        self.assertNotIn("Estimated FTP", self.c.summary.outcome.text())

    def test_direto_ratings_and_personal_limit(self):
        setup = self.c.setup
        self.assertTrue(setup.devices.ratings.isHidden())
        setup.devices.scan.click()
        wait_for(self.c, lambda: not self.sensors.scanning)
        self.sensors.devices["trainer"]["name"] = "DIRETO XR"
        setup.devices.devices["trainer"].action.click()
        wait_for(self.c, lambda: setup.start.isEnabled())
        self.assertTrue(setup.devices.ratings.isVisible())
        self.assertIn("1,100 W at 20 km/h", setup.devices.ratings.text())
        self.assertIn("2,300 W at 40 km/h", setup.devices.ratings.text())
        setup.settings.ftp = 250
        setup.choice.setCurrentIndex(setup.choice.findData("training"))
        self.assertFalse(setup.erg.isEnabled())
        self.sensors.resistance.capabilities(dict(erg=True, min_w=0, max_w=4000, step_w=1))
        setup.refresh()
        self.assertTrue(setup.erg.isEnabled())
        self.assertFalse(setup.erg.isChecked())
        self.assertIn("250 W", setup.erg.text())
        setup.devices.devices["trainer"].action.click()
        setup.refresh()
        self.assertTrue(setup.devices.ratings.isHidden())

    def test_workout_and_previous_preferences(self):
        path = self.folder / "settings.cfg"
        raw = "[ride]\nmass=79\n[power]\nftp=245\nceiling=335\ncustom=[[120,55],[180,70]]\n"
        path.write_text(raw)
        saved = Settings.load(self.folder)
        self.assertEqual((saved.mass, saved.ftp, saved.ceiling), (79, 245, 335))
        self.assertEqual(saved.custom, [[120, 55], [180, 70]])
        saved.save()
        self.assertEqual(path.read_text(), raw)
        dialog = WorkoutDialog(self.c.setup)
        dialog.ftp.setValue(245)
        dialog.apply()
        self.c.setup.choice.setCurrentIndex(1)
        with self.assertRaises(ValueError):
            Block(0, 99)
        plan = self.c.setup.library.save("Intervals", (Block(30, 55), Block(45, 70)))
        self.c.settings.workout_id = plan.id
        self.assertEqual(self.c.setup.make_ride().duration, 75)
        self.assertEqual(Settings.load(self.folder).ftp, 245)

    def test_strava_settings_before_riding(self):
        setup = self.c.setup
        self.assertTrue(setup.strava_button.isVisible())
        with patch("vbr.app.Upload") as dialog:
            setup.strava_button.click()
            dialog.assert_called_once_with(setup, self.c.strava)
            dialog.return_value.exec.assert_called_once()
        browser = self.enterContext(patch("vbr.upload.QDesktopServices.openUrl", return_value=True))
        network = self.enterContext(patch("helpers.strava.request"))
        network.return_value = dict(access_token="access-test", refresh_token="refresh-test", expires_at=9999999999)
        panel = Upload(setup, self.c.strava)
        panel.show()
        wait_for(self.c, lambda: not panel.pending)
        self.assertEqual(panel.view, "setup")
        browser.assert_not_called()
        panel.api.click()
        browser.assert_called_once_with(QUrl("https://www.strava.com/settings/api"))
        panel.client.setText("12345")
        panel.action.click()
        wait_for(self.c, lambda: not panel.pending)
        self.assertEqual(panel.view, "authorize")
        network.assert_not_called()
        auth = self.c.strava.auth
        panel.redirect.setText(f"{auth['redirect_uri']}?state={auth['state']}&scope=activity:write&code=test")
        panel.secret.setText("test-secret")
        panel.action.click()
        wait_for(self.c, lambda: not panel.pending)
        self.assertEqual(panel.heading.text(), "Strava connected")
        self.assertTrue(panel.action.isHidden())
        self.assertFalse(panel.secret.text() or panel.redirect.text())
        panel.proceed()
        self.assertIsNone(panel.pending)
        panel.dismiss.click()
        panel = Upload(setup, self.c.strava)
        panel.show()
        wait_for(self.c, lambda: not panel.pending)
        self.assertEqual(panel.view, "ready")
        self.assertTrue(panel.action.isHidden())
        panel.forget.click()
        wait_for(self.c, lambda: not panel.pending)
        self.assertEqual(panel.view, "setup")
        self.assertIsNone(self.c.strava.account)
        panel.dismiss.click()
        self.assertFalse((self.folder / "rides").exists())
        self.assertIsNone(self.sensors.worker)
        network.assert_called_once()
        self.assertEqual(network.call_args.args[:2], ("POST", "/oauth/token"))

    def recorded_ride(self):
        self.connect()
        self.c.setup.start.click()
        self.tick(1)
        self.c.finish()
        self.c.strava.account = {"expires_at": 9999999999, "access_token": "demo"}
        self.browser = self.enterContext(patch("vbr.strava_card.QDesktopServices.openUrl", return_value=True))
        return self.enterContext(patch("helpers.strava.request"))

    def send_ride(self, upload):
        upload.show()
        wait_for(self.c, lambda: not upload.pending)
        self.assertEqual(upload.view, "ready")
        upload.action.click()
        wait_for(self.c, lambda: not upload.pending)

    def test_upload_only_on_confirmation(self):
        network = self.recorded_ride()
        network.return_value = {"activity_id": 5}

        def decline(upload):
            upload.show()
            wait_for(self.c, lambda: not upload.pending)
            self.assertEqual(upload.view, "ready")
            network.assert_not_called()
            upload.action.click()
            wait_for(self.c, lambda: not upload.pending)
            self.assertEqual(upload.view, "done")
            self.assertEqual(upload.heading.text(), "Add your ride card?")
            self.assertEqual(upload.dismiss.text(), "No, thanks")
            upload.dismiss.click()
            return upload.result()

        with patch.object(Upload, "exec", decline):
            self.c.summary.upload()
        network.assert_called_once()
        self.browser.assert_not_called()

    def test_strava_card_after_processing(self):
        network = self.recorded_ride()
        network.side_effect = [{"id": 789}, {"id": 789}, {"activity_id_str": "9007199254740993"}]

        def confirm(upload):
            upload.status_timer.setInterval(50)
            self.send_ride(upload)
            self.assertEqual(upload.view, "pending")
            self.assertIsNone(upload.editor_url)
            wait_for(self.c, lambda: upload.view == "done")
            self.browser.assert_not_called()
            self.assertEqual(upload.action.text(), "Yes, open editor")
            upload.action.click()
            return upload.result()

        def drag(card):
            self.browser.assert_called_once()
            self.assertEqual(self.browser.call_args.args[0].toString(),
                             "https://www.strava.com/activities/9007199254740993/edit")
            card.show()
            with patch("vbr.strava_card.QDrag") as create:
                QTest.mousePress(card.preview, Qt.LeftButton, pos=QPoint(20, 20))
                QTest.mouseMove(card.preview, QPoint(80, 60))
                QTest.mouseRelease(card.preview, Qt.LeftButton, pos=QPoint(80, 60))
                create.return_value.exec.assert_called_once_with(Qt.CopyAction)
                mime = create.return_value.setMimeData.call_args.args[0]
                [url] = mime.urls()
                self.assertTrue(url.isLocalFile())
                jpg = Path(url.toLocalFile())
                [archive] = (self.folder / "summaries").glob("*.jpg")
                self.assertEqual(jpg.name, "vbr-ride.jpg")
                self.assertEqual(jpg.read_bytes(), archive.read_bytes())
            card.accept()
            self.assertFalse(jpg.exists())
            self.assertTrue(archive.is_file())

        with patch.object(Upload, "exec", confirm), patch.object(StravaCard, "exec", drag):
            self.c.summary.upload()
        self.assertEqual([call.args[:2] for call in network.call_args_list],
                         [("POST", "/api/v3/uploads")] + [("GET", "/api/v3/uploads/789")] * 2)

    def test_strava_card_requires_confirmed_activity(self):
        network = self.recorded_ride()
        network.return_value = {"id": 789, "error": "duplicate of activity"}
        upload = Upload(self.c.summary, self.c.strava, self.c.session.log.ride_id, False)
        self.send_ride(upload)
        self.assertEqual(upload.view, "done")
        self.assertIsNone(upload.editor_url)
        self.assertTrue(upload.action.isHidden())
        upload.reject()
        self.browser.assert_not_called()

    def test_strava_pending_checks_stop_and_manual_status_remains_available(self):
        network = self.recorded_ride()
        network.return_value = {"id": 123}
        upload = Upload(self.c.summary, self.c.strava, self.c.session.log.ride_id, False)
        upload.checks_left = 1
        upload.status_timer.setInterval(25)
        self.send_ride(upload)
        wait_for(self.c, lambda: not upload.checks_left and not upload.pending)
        self.assertEqual(upload.action.text(), "Check status")
        self.assertFalse(upload.status_timer.isActive())
        self.assertEqual(network.call_count, 2)
        network.return_value = {"activity_id": 987}
        upload.action.click()
        wait_for(self.c, lambda: upload.view == "done")
        self.assertEqual(upload.editor_url.path(), "/activities/987/edit")
        upload.reject()
        self.browser.assert_not_called()

    def test_strava_ignores_invalid_activity_and_cancels_pending_checks_on_close(self):
        network = self.recorded_ride()
        network.return_value = {"id": 789, "activity_id": "123/other"}
        upload = Upload(self.c.summary, self.c.strava, self.c.session.log.ride_id, False)
        self.send_ride(upload)
        self.assertTrue(upload.status_timer.isActive())
        self.assertIsNone(upload.editor_url)
        upload.dismiss.click()
        self.assertFalse(upload.status_timer.isActive())
        network.assert_called_once()
        self.browser.assert_not_called()

    def test_strava_processing_failure_does_not_resend(self):
        network = self.recorded_ride()
        network.side_effect = [{"id": 789}, {"error": "invalid activity"}]
        upload = Upload(self.c.summary, self.c.strava, self.c.session.log.ride_id, False)
        upload.status_timer.setInterval(25)
        self.send_ride(upload)
        wait_for(self.c, lambda: upload.view == "ready")
        self.assertFalse(upload.status_timer.isActive())
        self.assertIsNone(upload.editor_url)
        self.assertIn("could not process", upload.notice.text())
        self.assertEqual([call.args[0] for call in network.call_args_list], ["POST", "GET"])
        upload.reject()
        self.browser.assert_not_called()

    def test_strava_card_browser_failure_keeps_link_and_correct_image(self):
        network = self.recorded_ride()
        self.browser.return_value = False
        url = QUrl("https://www.strava.com/activities/321/edit")
        card = StravaCard(self.c.summary, url, self.c.summary.image)
        card.open_editor()
        self.assertFalse(card.link.isHidden())
        self.assertFalse(card.failed.isHidden())
        with patch("vbr.strava_card.QApplication.clipboard") as clipboard:
            card.link.click()
            clipboard.return_value.setText.assert_called_once_with(url.toString())
        self.assertTrue(Path(card.path).is_file())
        card.reject()
        self.assertFalse(Path(card.path).exists())
        network.assert_not_called()
        card.deleteLater()

    def test_fractional_finish_archive_fit_and_repeat(self):
        self.connect()
        setup = self.c.setup
        setup.choice.setCurrentIndex(1)
        plan = setup.library.save("Private name", (Block(60, 110, "work"),))
        setup.settings.workout_id = plan.id
        setup.apply_length(Limit("distance", 21))
        setup.start.click()
        self.tick(3)
        summary = self.c.summary
        self.assertTrue(summary.isVisible())
        self.c.finish()
        self.assertIs(summary, self.c.summary)
        session = self.c.session
        ride = session.ride
        self.assertEqual((ride.distance, ride.finish_reason), (21, "distance"))
        self.assertTrue(2 < ride.active < 3)
        self.assertEqual(len(ride.power_trace()), 3)
        self.assertEqual(public_name(ride), "Custom workout")
        [photo] = (self.folder / "summaries").glob("*.jpg")
        self.assertFalse(QImage(str(photo)).isNull())
        self.assertNotIn(plan.name.encode(), photo.read_bytes())
        [log] = (self.folder / "rides").glob("*.jsonl")
        rows = [json.loads(line) for line in log.read_text().splitlines()]
        self.assertEqual(sum(r["kind"] == "finish" for r in rows), 1)
        self.assertEqual(rows[-1]["reason"], "distance")
        self.assertEqual([r["active"] for r in rows if r["kind"] == "record"], [0, 1, 2, ride.active])
        self.assertEqual(rows[-2]["distance"], 21)
        fit = self.folder / "partial.fit"
        self.assertEqual(session.log.save_fit(fit), "")
        messages = decode(fit)
        self.assertEqual(messages[-2][1]["total_distance"], 21)
        self.assertAlmostEqual(messages[-2][1]["total_timer_time"], ride.active, places=3)
        self.assertFalse(any("heart_rate" in k for _, d in messages for k in d))
        summary.replay.click()
        self.assertIsNone(self.c.summary)
        repeated = self.c.session.ride
        self.assertEqual((repeated.active, repeated.distance, repeated.limit), (0, 0, ride.limit))
        self.assertEqual(repeated.workout.selected, plan)
        self.assertFalse(self.sensors.resistance.enabled)
        self.tick(1)
        self.c.toggle_pause()
        self.c.finish()
        self.assertEqual(repeated.finish_reason, "manual")
        self.c.summary.accept()
        self.assertEqual(setup.limit, Limit("full"))

    def test_stop_on_whole_second_has_one_last_sample(self):
        self.connect()
        self.c.setup.choice.setCurrentIndex(1)
        self.c.setup.apply_length(Limit("time", 60))
        self.c.setup.start.click()
        for _ in range(20):
            self.sample("trainer", power_w=0, speed_mps=7)
            self.tick(3)
        self.c.finish()
        self.c.shutdown()
        [path] = (self.folder / "rides").glob("*.jsonl")
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        self.assertEqual([r["active"] for r in rows if r["kind"] == "record"], list(range(61)))
        self.assertEqual([r["reason"] for r in rows if r["kind"] == "finish"], ["time"])
        self.assertEqual(len(list((self.folder / "summaries").glob("*.jpg"))), 1)

    def test_training_power_ceiling_and_manual_release(self):
        self.connect()
        setup = self.c.setup
        self.sensors.resistance.capabilities(dict(erg=True, min_w=0, max_w=1000, step_w=1))
        setup.settings.ftp = 240
        setup.settings.intensity = 95
        plan = setup.library.save("Ramp", (Block(60, 110, "work"),))
        setup.settings.workout_id = plan.id
        setup.choice.setCurrentIndex(1)
        self.assertIn("252 W", setup.profile.detail.text())
        setup.erg.click()
        setup.start.click()
        resistance = self.sensors.resistance
        for _ in range(22):
            self.sample("trainer", power_w=214, cadence_rpm=92)
            self.tick(1)
            self.assertLessEqual(resistance.requested, 250)
            resistance.feedback(dict(state="active", watts=resistance.requested))
        self.c.refresh()
        self.assertEqual(resistance.requested, 250)
        overlay = self.c.overlay
        self.assertIn("252 W", overlay.value.detail)
        self.assertIn("250 W", overlay.value.control)
        overlay.open_menu()
        QTest.keyClick(overlay.menu, Qt.Key_R)
        self.assertFalse(resistance.enabled)

    def test_countdown_uses_active_seconds_and_scaled_next_target(self):
        setup = self.c.setup
        setup.settings.ftp = 240
        setup.settings.intensity = 95
        plan = setup.library.save("Countdown", (Block(15, 50, "warmup"), Block(15, 110, "work"),
                                                 Block(15, 55, "recovery")))
        setup.settings.workout_id = plan.id
        setup.choice.setCurrentIndex(1)
        setup.preview.click()
        overlay = self.c.overlay
        countdown = overlay.countdown
        for dt in (4, 4, 1.75):
            self.tick(dt)
            self.assertFalse(countdown.isVisible())
        self.tick(.25)
        self.assertTrue(countdown.windowFlags() & Qt.WindowDoesNotAcceptFocus)
        self.assertTrue(countdown.windowFlags() & Qt.WindowTransparentForInput)
        self.assertTrue(countdown.testAttribute(Qt.WA_ShowWithoutActivating))
        for second in range(5, 0, -1):
            self.assertTrue(countdown.isVisible())
            self.assertEqual(countdown.cue, IntervalCue(second, 252))
            self.assertEqual(countdown.geometry().center(), overlay.screen().geometry().center())
            self.assertEqual(overlay.value.power, 115)
            if second == 4:
                overlay.pause_button.click()
                self.assertFalse(countdown.isVisible())
                self.tick(300)
                overlay.pause_button.click()
                self.assertTrue(countdown.isVisible())
                self.assertEqual(countdown.cue, IntervalCue(4, 252))
                overlay.layout_button.click()
                overlay.set_option("scale", 125)
            self.tick(.75)
            self.assertEqual(countdown.cue.seconds, second)
            self.tick(.25)
        self.assertFalse(countdown.isVisible())
        self.assertEqual(overlay.value.power, 252)
        for dt in (4, 4, 2):
            self.tick(dt)
        self.assertEqual(countdown.cue, IntervalCue(5, 125))
        self.tick(4)
        self.assertEqual(countdown.cue, IntervalCue(1, 125))
        for dt in (1, 4, 4, 4, 2):
            self.tick(dt)
            self.assertFalse(countdown.isVisible())
        self.assertEqual(overlay.value.active, 44)
        self.assertEqual(overlay.value.power, 125)

    def test_no_countdown_for_interval_cut_off_by_time_limit(self):
        setup = self.c.setup
        setup.choice.setCurrentIndex(1)
        for limit in (298, 300):
            setup.apply_length(Limit("time", limit))
            setup.preview.click()
            self.c.session.ride.advance(295, {"power_w": 110})
            self.c.refresh()
            self.assertFalse(self.c.overlay.countdown.isVisible())
            self.assertNotIn("Next", self.c.overlay.value.detail)
            self.c.finish()
            self.c.summary.accept()

    def test_countdown_hides_on_power_loss_and_finish(self):
        self.connect()
        setup = self.c.setup
        setup.choice.setCurrentIndex(1)
        setup.start.click()
        overlay = self.c.overlay
        self.c.session.ride.advance(292, {"power_w": 100})
        self.tick(4)
        self.assertEqual(overlay.countdown.cue, IntervalCue(4, 160))
        self.tick(1)
        self.assertTrue(overlay.value.paused)
        self.assertFalse(overlay.countdown.isVisible())
        self.sample("trainer", power_w=112)
        self.tick(1)
        self.assertFalse(overlay.countdown.isVisible())
        overlay.pause_button.click()
        self.assertEqual(overlay.countdown.cue, IntervalCue(4, 160))
        self.assertTrue(overlay.countdown.isVisible())
        self.c.finish()
        self.assertFalse(overlay.countdown.isVisible())
        self.c.summary.replay.click()
        self.assertFalse(overlay.countdown.isVisible())

    def test_demo_follow_or_manual_and_replay(self):
        self.c.setup.choice.setCurrentIndex(1)
        self.c.setup.apply_length(Limit("time", 60))
        self.c.setup.preview.click()
        overlay = self.c.overlay
        self.assertEqual(overlay.value.power, 110)
        overlay.open_menu()
        with patch("vbr.app.QInputDialog.getInt", return_value=(0, True)):
            overlay.menu.actions()[1].trigger()
        self.c.timer.stop()
        self.tick(1)
        self.assertEqual(overlay.value.power, 0)
        self.assertFalse(overlay.value.follow)
        overlay.open_menu()
        overlay.menu.actions()[0].trigger()
        self.assertEqual(overlay.value.power, 110)
        for _ in range(20):
            self.tick(3)
        self.assertEqual(self.c.session.ride.finish_reason, "time")
        self.assertTrue(self.c.summary.isVisible())
        self.c.summary.replay.click()
        self.assertTrue(self.c.session.demo)
        self.assertEqual(self.c.session.ride.active, 0)
        self.assertEqual(self.c.session.ride.duration, 60)
        self.assertIsNone(self.sensors.worker)
        self.assertFalse((self.folder / "rides").exists())
        self.assertFalse((self.folder / "summaries").exists())

    def test_reference_preview_ignores_saved_limit_and_repeat_keeps_it_open(self):
        self.c.setup.apply_length(Limit("distance", 1))
        self.c.start(reference=True)
        self.tick(3)
        self.assertTrue(self.c.session.demo)
        self.assertEqual(self.c.session.ride.limit, Limit("open"))
        self.c.finish()
        self.c.summary.replay.click()
        self.assertEqual(self.c.session.ride.limit, Limit("open"))
        self.assertEqual(self.c.setup.limit, Limit("distance", 1))
        self.assertFalse((self.folder / "rides").exists())

    def test_bundled_workouts_in_both_start_paths(self):
        setup = self.c.setup
        setup.choice.setCurrentIndex(1)
        plans = setup.library.builtins[3:]
        self.assertEqual(len(plans), 12)
        for demo in (True, False):
            if not demo:
                self.connect()
            for plan in plans:
                with self.subTest(demo=demo, plan=plan.id):
                    if not demo:
                        self.sample("trainer", power_w=210)
                    self.c.settings.workout_id = plan.id
                    setup.sync()
                    (setup.preview if demo else setup.start).click()
                    self.tick(1)
                    self.assertIs(self.c.session.ride.workout.selected, plan)
                    self.assertEqual(self.c.session.ride.active, 1)
                    self.assertEqual(self.c.session.demo, demo)
                    self.c.finish()
                    self.c.summary.accept()


if __name__ == "__main__":
    unittest.main()
