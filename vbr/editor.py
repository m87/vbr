from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QFormLayout, QHBoxLayout, QHeaderView,
    QLineEdit, QMessageBox, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from .library import Block, target
from .style import AMBER, BLUE, EDGE, INK, LIME, MUTED, PANEL, button, elapsed, label, row


ROLES = {"warmup": "Warm-up", "work": "Work", "recovery": "Recovery", "cooldown": "Cool-down"}
COLORS = {"warmup": AMBER, "work": LIME, "recovery": BLUE, "cooldown": "#a3b2db"}


class PowerGraph(QWidget):
    blockSelected = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(40)
        self.setAccessibleName("Workout power profile")
        self.set_blocks((), 200, 100)

    def set_blocks(self, blocks, ftp, intensity, selected=-1):
        self.blocks = tuple(blocks)
        self.selected = selected
        self.watts = [target(ftp or 200, intensity, b.percent)[1] for b in self.blocks]
        self.duration = sum(b.seconds for b in self.blocks)
        self.update()

    def spans(self):
        start = 0
        width = max(1, self.width() - 12)
        for block in self.blocks:
            left = 6 + width * start / self.duration
            start += block.seconds
            yield left, 6 + width * start / self.duration

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            for index, (left, right) in enumerate(self.spans()):
                if left <= event.position().x() < right:
                    self.blockSelected.emit(index)
                    return
        super().mousePressEvent(event)

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), QColor(PANEL))
            bottom = self.height() - 5
            painter.setPen(QColor(EDGE))
            painter.drawLine(5, bottom, self.width() - 5, bottom)
            if not self.blocks:
                painter.setPen(QColor(MUTED))
                painter.drawText(self.rect(), Qt.AlignCenter, "No blocks yet")
                return
            peak = max(1, max(self.watts))
            for i, (left, right) in enumerate(self.spans()):
                height = max(1, (bottom - 7) * self.watts[i] / peak)
                rect = QRectF(left, bottom - height, max(1, right - left - 1), height)
                color = QColor(COLORS.get(self.blocks[i].role, MUTED))
                color.setAlpha(255 if i == self.selected else 175)
                painter.fillRect(rect, color)
                if i == self.selected:
                    painter.fillRect(QRectF(left, 2, right - left, 2), QColor(INK))


def spin(low, high, value):
    field = QSpinBox()
    field.setRange(low, high)
    field.setValue(value)
    return field


class BlockForm(QDialog):
    def __init__(self, parent, block, index, adding):
        super().__init__(parent)
        self.setWindowTitle("Add block" if adding else "Edit block")
        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)
        self.role = QComboBox()
        if not block.role:
            self.role.addItem(f"Block {index + 1}", "")
        for key, title in ROLES.items():
            self.role.addItem(title, key)
        self.role.setCurrentIndex(self.role.findData(block.role))
        form.addRow("&Role", self.role)
        self.minutes = spin(0, 60, block.seconds // 60)
        self.seconds = spin(0, 59, block.seconds % 60)
        self.minutes.setAccessibleName("Minutes")
        self.seconds.setAccessibleName("Seconds")
        self.percent = spin(20, 180, block.percent)
        self.percent.setSingleStep(5)
        form.addRow("Duration", row(self.minutes, label("min"), self.seconds, label("s")))
        form.addRow("", row(button("−15 s", lambda: self.step(-15)), button("+15 s", lambda: self.step(15))))
        form.addRow("&Power (% FTP)", self.percent)
        self.preview = label("", "live")
        layout.addWidget(self.preview)
        self.ok = button("Add block" if adding else "Apply", self.accept, "primary")
        self.ok.setDefault(True)
        layout.addLayout(row(None, button("Cancel", self.reject), self.ok))
        self.ftp, self.intensity = parent.ftp, parent.intensity
        for field in (self.minutes, self.seconds, self.percent):
            field.valueChanged.connect(self.refresh)
        self.refresh()

    def duration(self):
        return self.minutes.value() * 60 + self.seconds.value()

    def block(self):
        return Block(self.duration(), self.percent.value(), self.role.currentData())

    def step(self, delta):
        duration = min(3600, max(15, self.duration() + delta))
        self.minutes.setValue(duration // 60)
        self.seconds.setValue(duration % 60)

    def refresh(self):
        valid = 15 <= self.duration() <= 3600
        self.ok.setEnabled(valid)
        percent, watts = target(self.ftp or 200, self.intensity, self.percent.value())
        basis = f"{self.ftp} W FTP" if self.ftp else "200 W preview FTP"
        self.preview.setText(f"{watts} W   ·   {percent}% of {basis}" if valid else "Enter a duration from 00:15 to 60:00.")


class RepeatForm(QDialog):
    def __init__(self, parent, start):
        super().__init__(parent)
        self.setWindowTitle("Repeat series")
        self.blocks = parent.blocks
        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)
        count = len(self.blocks)
        self.first = spin(1, count, start + 1)
        self.last = spin(1, count, min(count, start + 2))
        self.times = spin(2, 40, 2)
        form.addRow("First block", self.first)
        form.addRow("Last block", self.last)
        form.addRow("Total repetitions ×", self.times)
        self.preview = label("", "live")
        layout.addWidget(self.preview)
        self.ok = button("Apply series", self.accept, "primary")
        self.ok.setDefault(True)
        layout.addLayout(row(None, button("Cancel", self.reject), self.ok))
        for field in (self.first, self.last, self.times):
            field.valueChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        first, end = self.first.value() - 1, self.last.value()
        self.result_blocks = self.blocks[:first] + self.blocks[first:end] * self.times.value() + self.blocks[end:]
        count = len(self.result_blocks)
        duration = elapsed(sum(b.seconds for b in self.result_blocks))
        valid = first < end
        self.ok.setEnabled(valid and count <= 40)
        message = f"Result   {count} blocks   ·   {duration}"
        if count > 40:
            message += "   ·   Maximum 40 blocks"
        self.preview.setText(message if valid else "Choose adjacent blocks in ascending order.")


class WorkoutEditor(QDialog):
    def __init__(self, parent, library, ftp, intensity, plan=None, copy=False):
        super().__init__(parent)
        self.library, self.ftp, self.intensity = library, ftp, intensity
        self.saved_plan = None
        self.blocks = list(plan.blocks) if plan else []
        copying = plan and (copy or plan.builtin)
        self.plan_id = plan.id if plan and not copying else None
        title = "Make a copy" if copying else "Edit workout" if plan else "New workout"
        self.setWindowTitle(title)
        self.setMaximumSize(860, 460)
        self.resize(820, 450)
        self.setStyleSheet("QPushButton, QLineEdit { padding: 4px 9px; } QTableWidget { border: 0; }"
                           f"QHeaderView::section {{background:{PANEL}; color:{MUTED}; border:0; padding:3px;}}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 12)
        layout.setSpacing(6)
        self.total = label("", "value")
        layout.addLayout(row(label(title, "title"), None, self.total))
        self.name = QLineEdit()
        self.name.setPlaceholderText("Workout name")
        name_label = label("&Workout name")
        name_label.setBuddy(self.name)
        layout.addLayout(row(name_label, self.name))
        if plan:
            self.name.setText(library.suggest(plan.name + " (copy)") if copying else plan.name)
        self.initial = self.snapshot()
        self.graph = PowerGraph()
        self.graph.setFixedHeight(58)
        layout.addWidget(self.graph)
        body = QHBoxLayout()
        layout.addLayout(body, 1)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Start", "Block", "Duration", "% FTP", "Target"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(26)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAccessibleName("Workout blocks")
        body.addWidget(self.table, 1)
        actions = QVBoxLayout()
        actions.setSpacing(4)
        body.addLayout(actions)
        self.add = button("+ Add block", lambda: self.edit(True), "link")
        self.edit_btn = button("Edit block", lambda: self.edit(False))
        self.duplicate = button("Duplicate", self.clone)
        self.repeat = button("Repeat series…", self.series)
        self.up = button("↑ Up", lambda: self.move(-1))
        self.down = button("↓ Down", lambda: self.move(1))
        self.remove = button("Remove block", self.drop)
        actions.addWidget(self.add)
        actions.addLayout(row(self.edit_btn, self.duplicate))
        actions.addLayout(row(self.up, self.down))
        actions.addWidget(self.repeat)
        actions.addWidget(self.remove)
        actions.addStretch()
        self.notice = label("", "notice")
        layout.addWidget(self.notice)
        self.save_btn = button("Save", lambda: self.save(False), "primary")
        self.copy_btn = button("Save as copy", lambda: self.save(True))
        layout.addLayout(row(button("Cancel", self.reject), None, self.copy_btn, self.save_btn))
        self.graph.blockSelected.connect(self.table.selectRow)
        self.table.itemSelectionChanged.connect(self.selection)
        self.table.cellDoubleClicked.connect(lambda *_: self.edit(False))
        self.name.textChanged.connect(self.selection)
        self.refresh(0)
        self.name.setFocus()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            focus = self.focusWidget()
            if isinstance(focus, QPushButton):
                focus.click()
                return
            if focus is self.table and self.edit_btn.isEnabled():
                self.edit(False)
                return
            if focus is self.name:
                self.add.setFocus()
                return
        super().keyPressEvent(event)

    def snapshot(self):
        return self.name.text(), tuple(self.blocks)

    def refresh(self, selected):
        self.table.setRowCount(len(self.blocks))
        start = 0
        for i, block in enumerate(self.blocks):
            watts = target(self.ftp or 200, self.intensity, block.percent)[1]
            values = (elapsed(start), ROLES.get(block.role, f"Block {i + 1}"), elapsed(block.seconds),
                      f"{block.percent}%", f"{watts} W")
            for column, value in enumerate(values):
                self.table.setItem(i, column, QTableWidgetItem(value))
            start += block.seconds
        self.total.setText(f"{len(self.blocks)} blocks   ·   {elapsed(start)}")
        self.table.setHorizontalHeaderItem(4, QTableWidgetItem("Target" if self.ftp else "W (200 FTP preview)"))
        if self.blocks:
            self.table.selectRow(min(selected, len(self.blocks) - 1))
        self.selection()

    def selection(self):
        i = self.table.currentRow()
        count = len(self.blocks)
        active = 0 <= i < count
        self.graph.set_blocks(self.blocks, self.ftp, self.intensity, i)
        for control in (self.edit_btn, self.remove):
            control.setEnabled(active)
        self.add.setEnabled(count < 40)
        self.duplicate.setEnabled(active and count < 40)
        self.repeat.setEnabled(active and count < 40)
        self.up.setEnabled(active and i > 0)
        self.down.setEnabled(active and i + 1 < count)
        valid = bool(self.name.text().strip() and self.blocks and not self.saved_plan)
        self.save_btn.setEnabled(valid)
        self.copy_btn.setEnabled(valid and self.plan_id is not None)

    def edit(self, adding):
        i = len(self.blocks) if adding else self.table.currentRow()
        block = Block(60, 75, "work") if adding else self.blocks[i]
        form = BlockForm(self, block, i, adding)
        if form.exec():
            self.blocks[i:i + 1] = [form.block()]
            self.refresh(i)
        form.deleteLater()

    def move(self, offset):
        i = self.table.currentRow()
        self.blocks.insert(i + offset, self.blocks.pop(i))
        self.refresh(i + offset)

    def clone(self):
        i = self.table.currentRow()
        self.blocks.insert(i + 1, self.blocks[i])
        self.refresh(i + 1)

    def drop(self):
        i = self.table.currentRow()
        self.blocks.pop(i)
        self.refresh(i)

    def series(self):
        form = RepeatForm(self, self.table.currentRow())
        if form.exec():
            self.blocks = form.result_blocks
            self.refresh(form.first.value() - 1)
        form.deleteLater()

    def save(self, as_copy):
        if self.saved_plan or not self.blocks or not self.name.text().strip():
            return
        name = self.name.text().strip()
        plan_id = None if as_copy else self.plan_id
        try:
            suggested = self.library.suggest(name, ignore_id=plan_id)
            if suggested != name:
                if as_copy:
                    self.plan_id = None
                    self.setWindowTitle("Save as copy")
                self.name.setText(suggested)
                self.name.setFocus()
                self.name.selectAll()
                self.notice.setText("Name already in use. Edit the suggestion or confirm it to save.")
                return
            self.saved_plan = self.library.save(name, tuple(self.blocks), plan_id=plan_id)
        except (ValueError, OSError) as exc:
            self.notice.setText(f"Could not save: {exc}")
            self.notice.setWordWrap(True)
            return
        self.accept()

    def reject(self):
        if self.snapshot() != self.initial and QMessageBox.question(
            self, "Discard changes?", "Discard your unsaved workout changes?",
            QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Cancel
        ) != QMessageBox.Discard:
            return
        super().reject()
