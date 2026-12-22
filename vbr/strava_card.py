from PySide6.QtCore import QDir, QMimeData, QTemporaryDir, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QDrag, QPixmap
from PySide6.QtWidgets import QApplication, QDialog, QLabel

from .ride_image import save_image
from .setup import content
from .style import button, label, row


class CardPreview(QLabel):
    def __init__(self, image, path):
        super().__init__()
        self.path = path
        self.origin = None
        self.setObjectName("rideCard")
        self.setAlignment(Qt.AlignCenter)
        self.setPixmap(QPixmap.fromImage(image).scaledToWidth(300, Qt.SmoothTransformation))
        self.setAccessibleName("Drag ride card as a JPG file")
        self.setCursor(Qt.OpenHandCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.origin = event.position().toPoint()

    def mouseReleaseEvent(self, event):
        self.origin = None

    def mouseMoveEvent(self, event):
        if self.origin is None or not event.buttons() & Qt.LeftButton:
            return
        if (event.position().toPoint() - self.origin).manhattanLength() < QApplication.startDragDistance():
            return
        self.origin = None
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(self.path)])
        drag = QDrag(self)
        drag.setMimeData(data)
        drag.setPixmap(self.pixmap().scaledToWidth(152, Qt.SmoothTransformation))
        drag.exec(Qt.CopyAction)
        drag.deleteLater()


class StravaCard(QDialog):
    def __init__(self, parent, editor_url, image):
        super().__init__(parent, Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setWindowTitle("vbr · Ride card")
        self.setFixedWidth(348)
        self.editor_url = editor_url
        self.folder = QTemporaryDir()
        self.finished.connect(lambda _: self.folder.remove())
        self.path = self.folder.filePath("vbr-ride.jpg")
        layout = content(self, 10)
        if self.folder.isValid() and save_image(image, self.path):
            layout.addWidget(label("Drag this card to Media", "title"))
            self.preview = CardPreview(image, self.path)
            layout.addWidget(self.preview)
            layout.addWidget(label("Select Save in the Strava editor before closing this window.", "muted", True))
            self.copy = button("Copy file path", self.copy_path, "flat")
            self.copy.setToolTip("Paste this path into the file picker if you cannot drag the JPG.")
            layout.addWidget(self.copy)
        else:
            layout.addWidget(label("Could not prepare the JPG. Use Save JPG in Ride summary "
                                   "and select the file in Strava.", "notice", True))
        self.failed = label("Could not open the browser. Paste the editor link into your browser.", "notice", True)
        self.failed.hide()
        layout.addWidget(self.failed)
        self.editor = button("Reopen editor", self.open_editor)
        self.link = button("Copy editor link", self.copy_link)
        self.link.hide()
        layout.addLayout(row(self.editor, self.link, None, button("Close", self.accept)))

    def copy_path(self):
        QApplication.clipboard().setText(QDir.toNativeSeparators(self.path))
        self.copy.setText("File path copied")

    def copy_link(self):
        QApplication.clipboard().setText(self.editor_url.toString())
        self.link.setText("Link copied")

    def open_editor(self):
        opened = QDesktopServices.openUrl(self.editor_url)
        self.failed.setVisible(not opened)
        self.link.setVisible(not opened)
        self.editor.setVisible(opened)
        self.adjustSize()

    def share(self):
        self.open_editor()
        bounds = self.screen().availableGeometry()
        self.move(bounds.left() + 24, bounds.center().y() - self.height() // 2)
        self.exec()
