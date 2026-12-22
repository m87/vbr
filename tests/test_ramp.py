import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from vbr.app import Controller
from vbr.limits import Limit
from vbr.overlay import IntervalCue
from vbr.preferences import Settings
from vbr.progress import result_detail
from vbr.ride import Ride
from vbr.selftest import TestRadio
from vbr.sensors import Resistance, Sensors, trainer_power
from vbr.style import configure


class RampProtocolTests(unittest.TestCase):
    def test_schedule_does_not_depend_on_ftp_or_intensity(self):
        ride = Ride("ramp_test", ftp=405, intensity=50, limit=Limit("time", 1))
        self.assertEqual(ride.limit, Limit("full"))
        for t, watts, following, left in (
            (0, 80, 100, 300), (299.9, 80, 100, 1), (300, 100, 120, 60),
            (355, 100, 120, 5), (360, 120, 140, 60), (780, 260, 280, 60),
            (966, 320, 340, 54), (2460, 820, 840, 60),
        ):
            goal = ride.workout.info(t, 0.18)
            self.assertEqual((goal["target_w"], goal["next_w"], goal["remaining"]), (watts, following, left))

    def test_best_rolling_minute_includes_final_partial_step(self):
        ride = Ride("ramp_test")
        ride.advance(300, dict(power_w=440))
        self.assertIsNone(ride.ramp.best)
        ride.advance(60, dict(power_w=101))
        ride.advance(30.5, dict(power_w=121))
        expected = (29.5 * 101 + 30.5 * 121) / 60
        self.assertAlmostEqual(ride.ramp.best, expected)
        self.assertEqual(ride.estimated_ftp(), 0)
        ride.finish()
        self.assertEqual(ride.estimated_ftp(), 83)
        self.assertIn("111.2 W", result_detail(ride))
        self.assertIn("75%", result_detail(ride))
        restarted = ride.restart()
        self.assertIsNone(restarted.ramp.best)
        self.assertEqual(restarted.goal()["target_w"], 80)

    def test_interruption_and_short_effort_cannot_score(self):
        for stop in ("short", "missing", "pause"):
            ride = Ride("ramp_test")
            ride.advance(300, dict(power_w=80))
            ride.advance(59.5 if stop == "short" else 60, dict(power_w=100))
            if stop == "missing":
                ride.advance(1, {})
            elif stop == "pause":
                ride.pause()
                ride.resume()
            ride.finish()
            self.assertEqual(ride.estimated_ftp(), 0)
            self.assertEqual(ride.finish_reason, "ramp_early" if stop == "short" else "ramp_interrupted")

    def test_brief_dip_counts_as_measured_and_recovers(self):
        ride = Ride("ramp_test")
        ride.advance(300, dict(power_w=80))
        ride.advance(8, dict(power_w=88))
        ride.advance(1, dict(power_w=0))
        ride.advance(51, dict(power_w=100))
        self.assertFalse(ride.finished)
        self.assertAlmostEqual(ride.ramp.best, (8 * 88 + 51 * 100) / 60)
        ride.advance(9.5, dict(power_w=90))
        self.assertFalse(ride.finished)
        ride.advance(2, dict(power_w=90))
        self.assertEqual(ride.finish_reason, "ramp_test")
        self.assertAlmostEqual(ride.active, 370)

    def test_limit_has_no_false_finish_or_next_target(self):
        with self.assertRaises(ValueError):
            Ride("ramp_test", ramp_limit=99)
        ride = Ride("ramp_test", ramp_limit=250)
        ride.advance(779, dict(power_w=250))
        self.assertEqual((ride.goal()["target_w"], ride.goal()["next_w"]), (240, 0))
        ride.advance(10, dict(power_w=240))
        self.assertEqual((ride.finish_reason, ride.active), ("ramp_limit", 780))
        self.assertEqual(ride.estimated_ftp(), 0)
        self.assertEqual(ride.restart().duration, 780)


class SimulatedDireto(Sensors):
    def __init__(self):
        self.now = 0
        super().__init__(TestRadio, lambda: self.now)
        self.sample = dict(power_w=0, cadence_rpm=0, speed_mps=40 / 3.6)
        self.commands = []
        self.ack = True
        self.devices["trainer"] = dict(id="trainer", name="DIRETO XR", roles=["trainer"])
        link = self.links["trainer"]
        link.id = "trainer"
        link.state = "Connected"
        link.retry_after = float("inf")
        self.resistance = Resistance(profile=trainer_power("DIRETO XR"))
        self.capabilities(4000)

    def capabilities(self, maximum):
        self.resistance.capabilities(dict(erg=True, min_w=0, max_w=maximum, step_w=1))

    def readings(self):
        return dict(self.sample)

    def _send(self, **cmd):
        self.commands.append(cmd)
        if cmd["cmd"] == "target" and self.ack:
            self.resistance.feedback(dict(state="active", watts=cmd["watts"]))
        if cmd["cmd"] == "release":
            self.resistance.feedback(dict(state="released", message=""))


class RampWidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        configure(cls.app)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.s = SimulatedDireto()
        self.c = Controller(Settings(self.folder), self.s, self.s.clock)
        self.c.timer.stop()
        self.c.home()
        self.addCleanup(self.close)
        self.setup = self.c.setup
        self.setup.choice.setCurrentIndex(self.setup.choice.findData("ramp_test"))

    def close(self):
        self.c.shutdown()
        self.app.aboutToQuit.disconnect(self.c.shutdown)
        for obj in (self.c.overlay, self.setup, self.c.summary):
            if obj:
                obj.hide()
                obj.deleteLater()
        self.app.processEvents()

    def tick(self, dt=1, power=None, cadence=87):
        if power is None:
            power = self.c.session.ride.goal()["target_w"]
        self.s.sample.update(power_w=power, cadence_rpm=cadence)
        self.s.now += dt
        self.c.tick()

    def start(self):
        self.setup.erg.click()
        self.assertTrue(self.setup.start.isEnabled())
        self.setup.start.click()
        self.tick(1, 0, 0)
        self.assertFalse(self.s.commands)
        self.tick()
        self.assertEqual(self.s.commands[0]["watts"], 60)
        self.assertTrue(self.s.commands[0]["activate"])
        self.assertEqual(self.c.session.ride.active, 0)

    def until_active(self, seconds):
        session = self.c.session
        while session.ride.active < seconds and not session.ended:
            self.tick(min(3, session.ride.goal()["remaining"], seconds - session.ride.active))
        self.assertEqual(session.ride.active, seconds)

    def test_trainer_limit_requires_consent_without_ftp(self):
        self.assertEqual(self.c.settings.ftp, 0)
        self.assertFalse(self.setup.start.isEnabled())
        self.assertTrue(self.setup.length_button.isHidden())
        self.assertIn("2,300 W", self.setup.erg.text())
        self.c.start()
        self.assertIsNone(self.c.session)
        self.assertFalse((self.folder / "rides").exists())
        self.setup.erg.click()
        self.setup.ramp_limit.setCurrentIndex(1)
        self.assertFalse(self.setup.erg.isChecked())
        self.assertIn("250 W", self.setup.erg.text())
        self.setup.erg.click()
        self.setup.ramp_limit.setCurrentIndex(0)
        self.assertFalse(self.setup.start.isEnabled())
        self.setup.erg.click()
        self.s.capabilities(650)
        self.setup.refresh()
        self.assertFalse(self.setup.erg.isChecked())
        self.assertIn("650 W", self.setup.erg.text())
        self.s.resistance.available = False
        self.setup.refresh()
        self.assertFalse(self.setup.erg.isEnabled())
        self.assertFalse(self.setup.start.isEnabled())

    def test_ramp_result_exports_and_fresh_consent_for_next_test(self):
        self.start()
        self.until_active(295)
        self.assertEqual(self.c.overlay.value.cue, IntervalCue(5, 100))
        self.until_active(300)
        self.assertIsNone(self.c.overlay.value.cue)
        self.assertIn("100 W", self.c.overlay.value.detail)
        self.until_active(355)
        self.assertEqual(self.c.overlay.value.cue, IntervalCue(5, 120))
        self.until_active(1020)
        self.assertEqual(self.c.session.ride.ramp.best, 320)
        self.assertIn("320 W", self.c.overlay.value.progress)
        self.assertIn(320, [cmd.get("watts") for cmd in self.s.commands])
        self.assertEqual(self.c.overlay.pause_button.toolTip(), "Finish ramp test")
        self.tick(2, 0, 0)
        summary = self.c.summary
        self.assertEqual(summary.session.ride.estimated_ftp(), 240)
        self.assertEqual(self.s.commands[-1]["cmd"], "release")
        self.assertFalse(self.s.resistance.enabled)
        self.assertIn("75%", summary.outcome.text())
        self.assertFalse(summary.image.isNull())
        self.assertEqual(len(list((self.folder / "summaries").glob("*.jpg"))), 1)
        self.assertFalse(summary.session.log.save_fit(self.folder / "ramp.fit", False))
        [log] = (self.folder / "rides").glob("*.jsonl")
        rows = [json.loads(row) for row in log.read_text().splitlines()]
        self.assertEqual([r["reason"] for r in rows if r["kind"] == "finish"], ["ramp_test"])
        self.assertEqual(self.c.settings.ftp, 0)
        summary.save_ftp.click()
        self.assertEqual(Settings.load(self.folder).ftp, 240)
        self.assertEqual(Settings.load(self.folder).ceiling, 250)
        summary.replay.click()
        self.assertIsNone(self.c.session)
        self.assertTrue(self.setup.isVisible())
        self.assertFalse(self.setup.erg.isChecked())
        self.assertFalse(self.setup.start.isEnabled())

    def test_one_click_finish_and_missing_power(self):
        self.start()
        self.until_active(360)
        self.c.overlay.pause_button.click()
        self.assertEqual(self.c.session.ride.estimated_ftp(), 75)
        self.assertEqual(self.s.commands[-1]["cmd"], "release")
        self.c.summary.replay.click()
        self.s.commands.clear()
        self.start()
        self.until_active(360)
        self.s.sample.clear()
        self.c.overlay.pause_button.click()
        self.assertEqual(self.c.session.ride.finish_reason, "ramp_interrupted")
        self.assertFalse(hasattr(self.c.summary, "save_ftp"))

    def test_personal_limit_caps_commands_and_result(self):
        self.setup.ramp_limit.setCurrentIndex(1)
        self.start()
        self.until_active(780)
        self.assertEqual(max(cmd.get("watts", 0) for cmd in self.s.commands), 240)
        self.assertEqual(self.s.commands[-1]["cmd"], "release")
        self.assertEqual(self.c.session.ride.finish_reason, "ramp_limit")
        self.assertFalse(hasattr(self.c.summary, "save_ftp"))

    def test_speed_based_trainer_limit_beyond_800_watts(self):
        self.start()
        self.until_active(3310)
        self.assertEqual(self.s.commands[-1]["watts"], 1100)
        self.s.sample["speed_mps"] = 20 / 3.6
        self.until_active(3360)
        self.assertEqual(self.c.session.ride.finish_reason, "ramp_limit")
        self.assertEqual(self.s.commands[-1]["cmd"], "release")
        self.assertEqual(max(cmd.get("watts", 0) for cmd in self.s.commands), 1100)
        self.assertFalse(hasattr(self.c.summary, "save_ftp"))

    def test_full_direto_range_at_40_kmh(self):
        self.start()
        self.until_active(6960)
        self.assertEqual(self.c.session.ride.finish_reason, "ramp_limit")
        targets = [cmd["watts"] for cmd in self.s.commands if cmd["cmd"] == "target"]
        self.assertEqual(max(targets), 2300)
        self.assertTrue(all(y - x <= 10 for x, y in zip(targets, targets[1:])))
        self.assertEqual(self.s.commands[-1]["cmd"], "release")
        self.assertFalse(hasattr(self.c.summary, "save_ftp"))

    def test_erg_confirmation_timeout_never_advances(self):
        self.s.ack = False
        self.start()
        for _ in range(7):
            self.tick()
        self.assertEqual(self.c.session.ride.active, 0)
        self.assertEqual(self.s.commands[-1]["cmd"], "release")
        self.assertEqual(self.c.session.ride.finish_reason, "ramp_interrupted")

    def test_signal_loss_cannot_give_a_result_or_rearm(self):
        self.start()
        self.until_active(360)
        self.s.sample.clear()
        self.s.now += 1
        self.c.tick()
        self.assertEqual(self.s.commands[-1]["cmd"], "release")
        self.assertEqual(self.c.session.ride.finish_reason, "ramp_interrupted")
        self.assertFalse(hasattr(self.c.summary, "save_ftp"))
        self.tick()
        self.assertFalse(self.s.resistance.enabled)

    def test_turning_off_erg_ends_without_estimate(self):
        self.start()
        self.until_active(360)
        self.c.overlay.open_menu()
        QTest.keyClick(self.c.overlay.menu, Qt.Key_R)
        self.assertEqual(self.s.commands[-1]["cmd"], "release")
        self.assertFalse(hasattr(self.c.summary, "save_ftp"))

    def test_cadence_stop_and_automatic_end(self):
        self.start()
        self.until_active(360)
        self.tick(1, 120, 22)
        self.assertIsNone(self.c.summary)
        self.tick(0.5, 120, 22)
        self.assertEqual(self.s.commands[-1]["cmd"], "release")
        self.assertEqual(self.c.session.ride.finish_reason, "ramp_test")
        self.assertEqual(self.c.session.ride.estimated_ftp(), 75)

    def test_unconfirmed_step_ends_without_an_estimate(self):
        self.start()
        self.until_active(359)
        self.s.ack = False
        self.until_active(366)
        self.tick(1, 110)
        self.assertEqual(self.s.commands[-1]["cmd"], "release")
        self.assertEqual(self.c.session.ride.finish_reason, "ramp_interrupted")
        self.assertEqual(self.c.session.ride.estimated_ftp(), 0)

    def test_delayed_update_stops_the_test(self):
        self.start()
        self.until_active(360)
        self.tick(5)
        self.assertEqual(self.c.session.ride.finish_reason, "ramp_interrupted")
        self.assertEqual(self.c.session.ride.estimated_ftp(), 0)
        self.assertEqual(self.s.commands[-1]["cmd"], "release")

    def test_demo_cannot_control_or_save(self):
        self.setup.preview.click()
        self.until_active(370)
        self.c.overlay.pause_button.click()
        self.assertGreater(self.c.session.ride.estimated_ftp(), 0)
        self.assertFalse(self.s.commands)
        self.assertFalse(hasattr(self.c.summary, "save_ftp"))
        self.assertFalse((self.folder / "rides").exists())
        self.assertFalse((self.folder / "summaries").exists())
