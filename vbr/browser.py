from PySide6.QtCore import QSignalBlocker, QSize, Qt
from PySide6.QtWidgets import (
    QButtonGroup, QDialog, QFrame, QHBoxLayout, QListWidget, QListWidgetItem, QMessageBox,
    QVBoxLayout, QWidget,
)

from .editor import PowerGraph, ROLES, WorkoutEditor
from .library import target
from .progress import duration
from .style import button, elapsed, label, row


def choices(names, changed):
    panel = QWidget()
    layout = QHBoxLayout(panel)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(5)
    group = QButtonGroup(panel)
    for index, name in enumerate(names):
        choice = button(name, None, "choice")
        choice.setCheckable(True)
        group.addButton(choice, index)
        layout.addWidget(choice)
    group.button(0).setChecked(True)
    group.idClicked.connect(changed)
    return panel, group


class PlanPreview(QFrame):
    def __init__(self, settings, large=False):
        super().__init__()
        self.settings = settings
        self.setObjectName("card")
        self.name = label("", "title" if large else "value")
        self.name.setMinimumWidth(1)
        self.name.setMaximumWidth(360 if large else 342)
        self.stats = label("", "muted")
        self.graph = PowerGraph()
        self.graph.setFixedHeight(112 if large else 53)
        self.graph.setCursor(Qt.PointingHandCursor)
        self.graph.blockSelected.connect(self.select_block)
        self.detail = label("", "muted")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(5)
        for widget in (self.name, self.stats, self.graph, self.detail):
            layout.addWidget(widget)

    def set_plan(self, plan):
        self.plan = plan
        self.name.setText(self.name.fontMetrics().elidedText(plan.name, Qt.ElideRight, self.name.maximumWidth()))
        self.name.setToolTip(plan.name)
        count = len(plan.blocks)
        level = f"   ·   {plan.level.capitalize()}" if plan.level else ""
        self.stats.setText(f"{duration(plan.duration)}   ·   {count} {'blocks' if count != 1 else 'block'}{level}")
        self.select_block(0)

    def select_block(self, i):
        blocks = self.plan.blocks
        block = blocks[i]
        ftp = self.settings.ftp
        pct, watts = target(ftp or 200, self.settings.intensity, block.percent)
        self.graph.set_blocks(blocks, ftp, self.settings.intensity, i)
        role = ROLES.get(block.role, "Block")
        self.detail.setText(f"{i + 1}. {role}   ·   {elapsed(block.seconds)}   ·   {pct}% FTP   ·   {watts} W")


class Browser(QDialog):
    minutes = (0, 20, 30, 40, 60)

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("vbr · Workouts")
        self.setFixedSize(774, 438)
        self.library = parent.library
        self.settings = parent.settings
        self.chosen = None
        current = parent.selected
        layout = QVBoxLayout(self)
        layout.setContentsMargins(19, 13, 19, 16)
        layout.setSpacing(10)
        self.new = button("+ New workout", self.create, "link")
        layout.addLayout(row(label("Workouts", "title"), None, self.new))
        source, self.source = choices(["Built-in", "My workouts"], self.populate)
        times, self.times = choices(["All", "20 min", "30 min", "40 min", "60 min"], self.populate)
        layout.addLayout(row(source, None, times))
        body = QHBoxLayout()
        body.setSpacing(14)
        layout.addLayout(body, 1)
        self.list = QListWidget()
        self.list.setAccessibleName("Workouts")
        self.list.setFixedWidth(307)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.currentRowChanged.connect(self.display)
        self.list.itemDoubleClicked.connect(self.use)
        body.addWidget(self.list)
        preview = QVBoxLayout()
        body.addLayout(preview, 1)
        self.profile = PlanPreview(self.settings, True)
        preview.addWidget(self.profile)
        self.empty = label("", "muted", True)
        preview.addWidget(self.empty)
        preview.addStretch()
        self.edit = button("Edit", lambda: self.open_editor(self.current()))
        self.copy = button("Make a copy", lambda: self.open_editor(self.current(), True))
        self.remove = button("Delete", self.delete, "flat")
        preview.addLayout(row(self.edit, self.copy, None, self.remove))
        self.message = label(self.library.error, "notice", True)
        self.message.setVisible(bool(self.library.error))
        layout.addWidget(self.message)
        self.use_button = button("Use workout", self.use, "primary")
        self.use_button.setDefault(True)
        basis = f"{self.settings.ftp} W FTP" if self.settings.ftp else "200 W preview FTP"
        layout.addLayout(row(label(f"{basis}   ·   {self.settings.intensity}% intensity", "muted"),
                             None, button("Cancel", self.reject, "flat"), self.use_button))
        self.source.button(int(not current.builtin)).setChecked(True)
        self.populate(wanted=current.id)

    def current(self):
        item = self.list.currentItem()
        return self.library.get(item.data(Qt.UserRole)) if item else None

    def populate(self, index=None, wanted=None):
        mine = self.source.checkedId() == 1
        minutes = self.minutes[self.times.checkedId()]
        selected = 0
        with QSignalBlocker(self.list):
            self.list.clear()
            for plan in self.library.mine if mine else self.library.builtins:
                if minutes and plan.duration != minutes * 60:
                    continue
                if wanted == plan.id:
                    selected = self.list.count()
                item = QListWidgetItem(f"{elapsed(plan.duration)}     {plan.name}")
                item.setSizeHint(QSize(265, 36))
                item.setToolTip(plan.name)
                item.setData(Qt.UserRole, plan.id)
                self.list.addItem(item)
            self.list.setCurrentRow(selected)
        self.display()
        if self.list.currentItem():
            self.list.scrollToItem(self.list.currentItem())

    def display(self):
        plan = self.current()
        self.empty.setVisible(not plan)
        self.empty.setText("Build your first workout with + New workout." if not self.library.mine and
                           self.source.checkedId() else "No workouts of this length. Try All.")
        self.use_button.setEnabled(bool(plan))
        self.profile.setVisible(bool(plan))
        if plan:
            self.profile.set_plan(plan)
        self.edit.setVisible(bool(plan and not plan.builtin))
        self.remove.setVisible(bool(plan and not plan.builtin))
        self.copy.setVisible(bool(plan))

    def use(self):
        if self.current():
            self.chosen = self.current()
            self.accept()

    def create(self):
        return self.open_editor()

    def open_editor(self, plan=None, copy=False):
        dialog = WorkoutEditor(self, self.library, self.settings.ftp, self.settings.intensity, plan, copy)
        saved = bool(dialog.exec() and dialog.saved_plan)
        if saved:
            self.source.button(1).setChecked(True)
            self.times.button(0).setChecked(True)
            self.populate(wanted=dialog.saved_plan.id)
            self.list.setFocus()
        dialog.deleteLater()
        return saved

    def delete(self):
        plan = self.current()
        if not plan or plan.builtin:
            return
        response = QMessageBox.question(self, "Delete workout", "Delete this workout from My workouts?",
                                        QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
        if response == QMessageBox.Yes:
            try:
                self.library.delete(plan.id)
            except (OSError, ValueError) as exc:
                self.message.setText(str(exc))
                self.message.show()
                return
            self.populate()
