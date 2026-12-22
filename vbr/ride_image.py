from pathlib import Path

from PySide6.QtCore import QFileDevice, QIODevice, QRect, QRectF, QSaveFile, Qt
from PySide6.QtGui import QColor, QImage, QPainter

from .progress import completed_distance, result_title
from .style import BG, EDGE, INK, LIME, MUTED, PANEL, elapsed, font
from .workout import FTP_WARMUP


def public_name(ride):
    plan = ride.workout.selected
    if plan:
        return plan.name if plan.builtin else "Custom workout"
    return {"gpx": "GPX course", "open": "Open ride", "freeride": "Freeride",
            "ftp_test": "FTP test", "ramp_test": "Ramp test"}[ride.mode]


def ride_image(session):
    ride = session.ride
    image = QImage(1200, 674, QImage.Format_RGB32)
    image.fill(QColor(BG))
    with QPainter(image) as p:
        p.setRenderHint(QPainter.Antialiasing)

        def text(x, y, width, value, size, color=INK, bold=False, italic=False, align=Qt.AlignLeft):
            p.setFont(font(size, bold, italic))
            p.setPen(QColor(color))
            p.drawText(QRect(x, y, width, size + 22), align | Qt.AlignVCenter, value)

        text(56, 28, 180, "vbr", 60, LIME, True, True)
        text(450, 41, 696, result_title(ride), 28, MUTED, True, align=Qt.AlignRight)
        ftp = ride.estimated_ftp()
        text(54, 117, 1092, "Estimated FTP" if ftp else public_name(ride), 56, INK, True)
        if ftp:
            text(615, 104, 531, f"{ftp} W", 76, LIME, True, align=Qt.AlignRight)
        elif ride.mode in ("ftp_test", "ramp_test"):
            text(615, 125, 531, "No estimate", 40, MUTED, True, align=Qt.AlignRight)
        stats = [("RIDE TIME", elapsed(ride.active))]
        if not session.heart_only:
            if ftp and ride.ramp:
                average = ("BEST 60 S POWER", f"{ride.ramp.best:.1f} W")
            elif ftp:
                average = ("20 MIN AVG POWER", f"{ride.ftp_effort_average():.1f} W")
            else:
                average = ("AVERAGE POWER", f"{ride.avg_power:.0f} W")
            stats += [("DISTANCE", completed_distance(ride.distance)), average,
                      ("PEAK POWER", f"{ride.peak_power:.0f} W")]
        for i, (name, value) in enumerate(stats):
            x = 56 + 278 * i
            text(x, 227, 270, name, 19, MUTED, True)
            text(x, 261, 270, value, 42, INK, True)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(PANEL))
        p.drawRoundedRect(QRectF(54, 356, 1092, 263), 18, 18)
        if session.heart_only:
            text(82, 395, 900, "Heart rate session", 32, INK, True)
            text(82, 455, 980, "Heart rate is excluded from shared images.", 24, MUTED)
        else:
            text(80, 371, 500, "POWER   /   W", 19, MUTED, True)
            if ftp:
                text(578, 371, 368, "5 min warm-up", 19, MUTED, True, align=Qt.AlignRight)
                effort = "+20 W/min" if ride.ramp else "20 min effort"
                text(948, 371, 170, effort, 19, LIME, True, align=Qt.AlignRight)
            else:
                text(578, 371, 540, f"Elevation gain   {ride.ascent:.0f} m", 19, MUTED, True, align=Qt.AlignRight)
            values = ride.power_trace()
            count = min(175 if ftp else 174, len(values))
            scale = 134 / max(ride.peak_power, 1)
            p.fillRect(82, 565, 1036, 2, QColor(EDGE))
            for i in range(count):
                group = values[i * len(values) // count:(i + 1) * len(values) // count]
                measured = [v for v in group if v is not None]
                if measured:
                    h = max(2, sum(measured) * scale / len(measured))
                    step = 1036 / count
                    warmup = ftp and i * len(values) // count < FTP_WARMUP
                    p.fillRect(QRectF(82 + i * step, 565 - h, step - 1, h), QColor(MUTED if warmup else LIME))
            text(82, 566, 260, "00:00", 18, MUTED)
            if ftp:
                split = 82 + int(1036 * FTP_WARMUP / ride.active)
                text(split - 70, 566, 140, elapsed(FTP_WARMUP), 18, MUTED, align=Qt.AlignCenter)
            text(855, 566, 263, elapsed(ride.active), 18, INK, True, align=Qt.AlignRight)
    return image


def save_image(image, path):
    output = QSaveFile(str(path))
    if not output.open(QIODevice.WriteOnly):
        return False
    output.setPermissions(QFileDevice.ReadOwner | QFileDevice.WriteOwner)
    if not image.save(output, "JPG", 93):
        output.cancelWriting()
        return False
    return output.commit()


def archive_image(session, image):
    folder = Path(session.settings.folder) / "summaries"
    try:
        folder.mkdir(parents=True, mode=0o700, exist_ok=True)
    except OSError:
        return False
    return save_image(image, folder / f"vbr-{Path(session.log.ride_id).stem}.jpg")
