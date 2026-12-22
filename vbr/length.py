from PySide6.QtWidgets import QComboBox, QDialog, QGridLayout, QLineEdit, QVBoxLayout, QWidget

from .limits import Limit, parse_km, parse_minutes
from .progress import stop_hint
from .style import button, label, row


class LengthDialog(QDialog):
    def __init__(self, parent, mode, current, natural=0):
        super().__init__(parent)
        self.mode = mode
        self.limit = current
        self.natural = natural
        self.setFixedWidth(410)
        early = mode in ("training", "gpx")
        title = "Stop early" if early else "Ride length"
        self.setWindowTitle(f"vbr · {title}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)
        layout.addWidget(label(title, "title"))
        self.kind = QComboBox()
        self.kind.setAccessibleName(title)
        if early:
            self.kind.addItem("Full workout" if mode == "training" else "Full route", "full")
        if mode == "freeride":
            self.kind.addItem("One lap", "lap")
        self.kind.addItem("Distance", "distance")
        self.kind.addItem("Time", "time")
        if not early:
            self.kind.addItem("Until stopped", "open")
        layout.addWidget(self.kind)
        self.inputs = {}
        self.groups = {}
        for key, unit, values in (("distance", "km", (5, 10, 20, 30, 40, 50)),
                                  ("time", "min", (15, 20, 30, 40, 45, 60, 90, 120))):
            group = QWidget()
            box = QVBoxLayout(group)
            box.setContentsMargins(0, 0, 0, 0)
            field = QLineEdit()
            field.setAccessibleName("Distance in kilometres" if unit == "km" else "Time in whole minutes")
            field.setPlaceholderText("e.g. 12.5 or 12,5" if unit == "km" else "e.g. 37")
            if key == current.kind:
                if key == "distance":
                    whole, metres = divmod(current.value, 1000)
                    field.setText(f"{whole}.{metres:03d}".rstrip("0").rstrip("."))
                else:
                    field.setText(str(current.value // 60))
            field.textChanged.connect(self.validate)
            box.addLayout(row(field, label(unit)))
            shortcuts = QGridLayout()
            for index, n in enumerate(values):
                choose = button(f"{n} {unit}", lambda checked, value=n, source=field: source.setText(str(value)))
                shortcuts.addWidget(choose, *divmod(index, len(values) // 2))
            box.addLayout(shortcuts)
            layout.addWidget(group)
            self.groups[key] = group
            self.inputs[key] = field
        self.message = label("", "notice", True)
        layout.addWidget(self.message)
        self.apply_button = button("Apply", self.apply, "primary")
        self.apply_button.setDefault(True)
        layout.addLayout(row(button("Cancel", self.reject, "flat"), self.apply_button))
        self.kind.setCurrentIndex(self.kind.findData(current.kind))
        self.kind.currentIndexChanged.connect(self.switch)
        self.switch()

    def switch(self):
        key = self.kind.currentData()
        for kind, group in self.groups.items():
            group.setVisible(kind == key)
        if key in self.inputs:
            self.inputs[key].setFocus()
            self.inputs[key].selectAll()
        self.validate()
        self.adjustSize()

    def validate(self):
        key = self.kind.currentData()
        try:
            if key in self.inputs:
                parse = parse_km if key == "distance" else parse_minutes
                value = parse(self.inputs[key].text())
                candidate = Limit(key, value)
            else:
                candidate = Limit(key)
        except ValueError as exc:
            self.apply_button.setEnabled(False)
            self.message.setText(str(exc))
            return None
        self.apply_button.setEnabled(True)
        self.message.setText(stop_hint(self.mode, candidate, self.natural))
        return candidate

    def apply(self):
        candidate = self.validate()
        if candidate:
            self.limit = candidate
            self.accept()
