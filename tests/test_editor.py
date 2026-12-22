import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEvent, QPoint, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from vbr.editor import BlockForm, RepeatForm, WorkoutEditor
from vbr.library import Block, Library
from vbr.style import configure


class EditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        configure(cls.app)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.library = Library(Path(folder.name))
        self.editor = WorkoutEditor(None, self.library, 240, 95)
        self.editor.show()
        self.app.processEvents()

    def tearDown(self):
        for widget in self.app.topLevelWidgets():
            if isinstance(widget, WorkoutEditor):
                widget.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)

    def add(self, seconds, percent, role):
        def fill():
            form = self.app.activeModalWidget()
            form.minutes.setValue(seconds // 60)
            form.seconds.setValue(seconds % 60)
            form.percent.setValue(percent)
            form.role.setCurrentIndex(form.role.findData(role))
            form.ok.click()

        QTimer.singleShot(0, fill)
        self.editor.add.click()

    def test_from_scratch_repeat_and_save(self):
        editor = self.editor
        self.assertTrue(editor.name.hasFocus())
        self.assertIn("00:00", editor.total.text())
        editor.name.setText("Środowe tempo")
        self.assertFalse(editor.save_btn.isEnabled())
        self.add(300, 50, "warmup")
        self.add(240, 85, "work")
        self.add(60, 55, "recovery")
        editor.table.selectRow(1)

        def repeat():
            form = self.app.activeModalWidget()
            form.times.setValue(3)
            form.ok.click()

        QTimer.singleShot(0, repeat)
        editor.repeat.click()
        self.add(300, 45, "cooldown")
        self.assertIn("25:00", editor.total.text())
        self.assertEqual(editor.table.item(7, 0).text(), "20:00")
        editor.save_btn.click()
        editor.save(False)
        plan = editor.saved_plan
        self.assertEqual(editor.result(), QDialog.Accepted)
        self.assertEqual((plan.name, len(plan.blocks), plan.duration), ("Środowe tempo", 8, 1500))
        self.assertEqual(sum(p.name == plan.name for p in self.library.mine), 1)

    def test_controls_graph_and_limits(self):
        editor = self.editor
        self.add(61, 110, "work")
        self.add(120, 55, "recovery")
        graph = editor.graph
        QTest.mouseClick(graph, Qt.LeftButton, pos=QPoint(10, 30))
        self.assertEqual(editor.table.currentRow(), 0)
        self.assertEqual(editor.table.item(0, 4).text(), "252 W")
        editor.down.click()
        editor.duplicate.click()
        editor.up.click()
        editor.remove.click()
        self.assertEqual(editor.blocks, [Block(120, 55, "recovery"), Block(61, 110, "work")])
        form = BlockForm(editor, editor.blocks[1], 1, False)
        form.step(-15)
        self.assertEqual(form.block().seconds, 46)
        form.percent.stepUp()
        self.assertEqual(form.block().percent, 115)
        form.minutes.setValue(60)
        self.assertFalse(form.ok.isEnabled())
        form.seconds.setValue(0)
        self.assertTrue(form.ok.isEnabled())
        repeat = RepeatForm(editor, 0)
        repeat.times.setValue(21)
        self.assertFalse(repeat.ok.isEnabled())
        self.assertIn("42 blocks", repeat.preview.text())
        repeat.times.setValue(20)
        editor.blocks = repeat.result_blocks
        editor.refresh(39)
        self.assertFalse(editor.add.isEnabled())
        self.assertFalse(editor.duplicate.isEnabled())
        self.assertLessEqual(editor.sizeHint().height(), 460)
        self.assertLessEqual(editor.sizeHint().width(), 860)

    def test_error_cancel_collision_and_copy(self):
        editor = self.editor
        original = self.library.save("Taken", (Block(61, 55, "work"),))
        self.add(200, 80, "work")
        editor.name.setText("   ")
        self.assertFalse(editor.save_btn.isEnabled())
        editor.name.setText("Taken")
        editor.save_btn.click()
        self.assertEqual(editor.name.text(), "Taken (2)")
        with patch.object(self.library, "save", side_effect=OSError("Disk full")):
            editor.save_btn.click()
        self.assertTrue(editor.isVisible())
        self.assertIn("Disk full", editor.notice.text())
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Cancel):
            QTest.keyClick(editor, Qt.Key_Escape)
        self.assertTrue(editor.isVisible())
        editor.save_btn.click()
        self.assertNotEqual(editor.saved_plan.id, original.id)
        copy_editor = WorkoutEditor(None, self.library, 240, 95, original)
        copy_editor.copy_btn.click()
        copy_editor.save_btn.click()
        self.assertNotEqual(copy_editor.saved_plan.id, original.id)
        built_in = self.library.get("tempo")
        draft = WorkoutEditor(None, self.library, 0, 100, built_in, copy=True)
        draft.drop()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
            draft.reject()
        self.assertIsNone(draft.saved_plan)
        self.assertEqual(self.library.get("tempo"), built_in)
