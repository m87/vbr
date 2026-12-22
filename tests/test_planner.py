import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from vbr.browser import Browser
from vbr.editor import RepeatForm, WorkoutEditor
from vbr.gpx import Profile
from vbr.length import LengthDialog
from vbr.library import Block
from vbr.limits import Limit
from vbr.preferences import Settings
from vbr.progress import completed_distance, distance, result_detail, session_progress
from vbr.sensors import Sensors
from vbr.setup import Setup
from vbr.style import configure


class PlannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        configure(cls.app)

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.setup = self.open_setup(self.folder)

    def open_setup(self, folder):
        setup = Setup(Settings.load(folder), Sensors())
        self.addCleanup(setup.deleteLater)
        self.addCleanup(setup.hide)
        setup.show()
        self.app.processEvents()
        return setup

    def test_legacy_limits_custom_and_restart(self):
        for minutes, limit in ((0, Limit("lap")), (-1, Limit("open")), (45, Limit("time", 2700))):
            folder = self.folder / str(minutes)
            folder.mkdir()
            old = folder / "settings.cfg"
            raw = f"[power]\nfreeride_minutes={minutes}\ncustom=[[22,51],[18,82]]\nftp=240\n"
            old.write_text(raw)
            setup = self.open_setup(folder)
            self.assertEqual(setup.limit, Limit("open"))
            setup.choice.setCurrentIndex(2)
            self.assertEqual(setup.limit, limit)
            self.assertEqual(setup.library.mine[0].blocks, (Block(22, 51), Block(18, 82)))
            setup.apply_length(Limit("distance", 12500))
            setup.library.delete("custom")
            second = self.open_setup(folder)
            second.choice.setCurrentIndex(2)
            self.assertEqual(second.limit, Limit("distance", 12500))
            self.assertEqual(second.settings.ftp, 240)
            self.assertEqual(second.library.mine, ())
            self.assertEqual(old.read_text(), raw)

    def test_older_profile_paths_and_independent_goals(self):
        old = self.folder / "przelecz"
        old.mkdir()
        (old / "ustawienia.cfg").write_text("[jazda]\nmasa=75\n")
        current = self.folder / "vbr"
        self.assertEqual(Settings.load(current).mass, 75)
        prior = self.folder / "mountain-pass"
        prior.mkdir()
        (prior / "settings.cfg").write_text("[power]\nftp=230\nfreeride_minutes=45\n")
        setup = self.open_setup(current)
        self.assertEqual(setup.settings.ftp, 230)
        setup.apply_length(Limit("distance", 7250))
        saved = Settings.load(current)
        self.assertEqual(saved.open_limit(), Limit("distance", 7250))
        self.assertEqual(saved.freeride_limit(), Limit("time", 2700))

    def test_length_keys_cancel_and_switch(self):
        setup = self.setup
        setup.choice.setCurrentIndex(2)
        dialog = LengthDialog(setup, setup.mode, setup.limit)
        dialog.show()
        dialog.kind.setCurrentIndex(dialog.kind.findData("distance"))
        self.app.processEvents()
        field = dialog.inputs["distance"]
        for invalid in ("", "0", "-1", "1.5555", "NaN", "1,2.3", "9" * 20):
            field.setText(invalid)
            self.assertFalse(dialog.apply_button.isEnabled())
            self.assertTrue(dialog.message.text())
        field.clear()
        QTest.keyClicks(field, "12,5")
        QTest.keyClick(field, Qt.Key_Tab)
        self.assertFalse(field.hasFocus())
        QTest.keyClick(dialog.focusWidget(), Qt.Key_Tab, Qt.ShiftModifier)
        self.assertTrue(field.hasFocus())
        QTest.keyClick(field, Qt.Key_Return)
        self.assertEqual(dialog.result(), QDialog.Accepted)
        self.assertEqual(dialog.limit, Limit("distance", 12500))
        setup.apply_length(dialog.limit)
        other = LengthDialog(setup, setup.mode, setup.limit)
        other.show()
        other.kind.setCurrentIndex(other.kind.findData("time"))
        other.inputs["time"].setText("37")
        self.assertEqual(other.validate(), Limit("time", 2220))
        QTest.keyClick(other, Qt.Key_Escape)
        self.assertEqual(other.limit, setup.limit)
        setup.choice.setCurrentIndex(1)
        setup.apply_length(Limit("time", 60))
        self.assertIn("cooldown", setup.hint.text())
        setup.choice.setCurrentIndex(3)
        self.assertEqual(setup.limit, Limit("full"))
        setup.apply_length(Limit("distance", 2100))
        setup.set_course(Profile([0, 8000], [0, 0]))
        self.assertEqual(setup.limit, Limit("full"))
        setup.apply_length(Limit("distance", 10000))
        self.assertIn("8 km", setup.hint.text())
        setup.choice.setCurrentIndex(4)
        self.assertEqual(setup.make_ride().duration, 1500)
        self.assertFalse(setup.length_button.isVisible())
        setup.choice.setCurrentIndex(2)
        self.assertEqual(setup.limit, Limit("distance", 12500))

    def test_new_workout_from_filter_restart_and_delete(self):
        setup = self.setup
        setup.choice.setCurrentIndex(1)
        setup.apply_length(Limit("time", 60))
        browser = Browser(setup)
        browser.show()
        browser.times.button(2).click()
        self.assertEqual(browser.list.count(), 3)
        previous = setup.library.mine

        def fill():
            editor = self.app.activeModalWidget()
            editor.name.setText("Środowe")
            QTest.keyClicks(editor.name, " tempo")
            editor.blocks = ([Block(300, 50, "warmup")] +
                             [Block(240, 85, "work"), Block(60, 55, "recovery")] * 3 +
                             [Block(300, 45, "cooldown")])
            editor.refresh(7)
            editor.save_btn.click()

        QTimer.singleShot(0, fill)
        browser.new.click()
        plan = browser.current()
        self.assertEqual((browser.source.checkedId(), browser.times.checkedId()), (1, 0))
        self.assertEqual((plan.name, plan.duration, len(plan.blocks)), ("Środowe tempo", 1500, 8))
        self.assertEqual(setup.library.mine, (*previous, plan))
        self.assertEqual(setup.selected.id, "tempo")
        self.assertEqual(setup.limit, Limit("time", 60))
        browser.reject()

        def choose():
            panel = self.app.activeModalWidget()
            panel.source.button(1).click()
            panel.list.setCurrentRow(1)
            panel.use_button.click()

        QTimer.singleShot(0, choose)
        setup.workouts.click()
        self.assertEqual(setup.limit, Limit("full"))
        self.assertEqual(setup.selected, plan)
        setup.hide()
        reopened = self.open_setup(self.folder)
        reopened.choice.setCurrentIndex(1)
        self.assertEqual(reopened.selected, plan)
        ride = reopened.make_ride()
        for delta, watts in ((0, 100), (300, 170), (240, 110)):
            ride.advance(delta, {"power_w": 150, "speed_mps": 9})
            self.assertEqual(ride.goal()["target_w"], watts)
        ride.advance(1500, {"power_w": 150, "speed_mps": 9})
        self.assertEqual((ride.active, ride.finish_reason), (1500, "workout"))
        reopened.apply_length(Limit("time", 60))

        def remove():
            panel = self.app.activeModalWidget()
            panel.remove.click()
            panel.reject()

        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            QTimer.singleShot(0, remove)
            reopened.workouts.click()
        self.assertEqual(reopened.selected.id, "tempo")
        self.assertEqual(reopened.limit, Limit("full"))
        self.assertEqual(Settings.load(self.folder).workout_id, "tempo")
        self.assertEqual(reopened.library.mine, previous)

    def test_empty_personal_library_and_cancel(self):
        setup = self.setup
        setup.choice.setCurrentIndex(1)
        setup.library.delete("custom")
        browser = Browser(setup)
        browser.show()
        browser.source.button(1).click()
        self.assertTrue(browser.empty.isVisible())
        self.assertTrue(browser.new.isVisible())
        self.assertFalse(browser.use_button.isEnabled())
        browser.reject()

        def discard():
            editor = self.app.activeModalWidget()
            editor.name.setText("Unsaved ride")
            QTest.keyClick(editor, Qt.Key_Escape)

        with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
            QTimer.singleShot(0, discard)
            setup.new.click()
        self.assertEqual(setup.library.mine, ())
        self.assertEqual(setup.selected.id, "tempo")

    def test_six_pairs_match_bundled_surges(self):
        library = self.setup.library
        editor = WorkoutEditor(self.setup, library, 200, 100)
        editor.blocks = [Block(180, 50, "warmup"), Block(180, 65, "warmup"),
                         Block(30, 110, "work"), Block(60, 55, "recovery"), Block(300, 45, "cooldown")]
        series = RepeatForm(editor, 2)
        series.times.setValue(6)
        self.assertIn("15 blocks", series.preview.text())
        self.assertIn("20:00", series.preview.text())
        self.assertEqual(tuple(series.result_blocks), library.get("vbr-20-surges").blocks)
        series.result_blocks[2] = Block(45, 80, "work")
        self.assertEqual(series.result_blocks[4], Block(30, 110, "work"))

    def test_counts_down_and_never_rounds_up_to_finished(self):
        setup = self.setup
        setup.choice.setCurrentIndex(1)
        setup.settings.workout_id = "vbr-30-pyramid"
        setup.apply_length(Limit("time", 1200))
        ride = setup.make_ride()
        ride.advance(1199.98, {"speed_mps": 10, "power_w": 200})
        self.assertIn("00:01 left", session_progress(ride))
        self.assertIn("30 min", session_progress(ride))
        self.assertIn("20 min", session_progress(ride))
        ride.advance(1, {"power_w": 0})
        self.assertEqual(result_detail(ride), "20 min of 30 min")
        self.assertEqual(setup.selected.duration, 1800)
        setup.choice.setCurrentIndex(0)
        setup.apply_length(Limit("distance", 2500))
        ride = setup.make_ride()
        ride.advance(249.99, {"speed_mps": 10})
        self.assertIn("1 m left", session_progress(ride))
        self.assertNotIn("100%", session_progress(ride))
        self.assertEqual(distance(2**63 - 1), "9223372036854775.807 km")
        self.assertEqual(completed_distance(12500), "12.50 km")
        self.assertEqual(completed_distance(7251), "7.251 km")
        interrupted = self.setup
        interrupted.choice.setCurrentIndex(1)
        partial = interrupted.make_ride()
        partial.advance(2.5, {"power_w": 200})
        partial.finish()
        self.assertEqual(result_detail(partial), "00:02 of 30 min")
