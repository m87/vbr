import json
import os
import secrets
from pathlib import Path
from time import monotonic, time

from helpers.export_fit import export


SOURCES = {"power_w": "power_source", "cadence_rpm": "cadence_source",
           "heart_rate_bpm": "heart_rate_source"}


class Logbook:
    def __init__(self, folder):
        self._folder = Path(folder) / "rides"
        self._file = None
        self.error = ""
        self.ride_id = ""

    def begin(self, ride, sample):
        if self._file is not None:
            return self.error or "Finish the current ride first."
        self.error = ""
        self.ride_id = ""
        self._utc = time()
        self._start = monotonic()
        self._pause = None
        self._paused_time = 0.0
        self._last_active = -1.0
        try:
            self._folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            name = f"{int(self._utc)}-{secrets.token_hex(8)}.jsonl"
            self._path = self._folder / name
            self._file = open(self._path, "x", encoding="utf-8",
                              opener=lambda path, flags: os.open(path, flags, 0o600))
        except OSError:
            self.error = "Could not create the ride log."
            return self.error
        self._write(dict(kind="start", utc=self._utc, mass=ride.mass))
        self._point(ride, sample, self._utc)
        return self.error

    def _close(self):
        try:
            self._file.close()
        except OSError:
            self.error = "Could not save the ride log."
        self._file = None

    def _write(self, row):
        if self._file is None:
            return
        try:
            self._file.write(json.dumps(row, allow_nan=False) + "\n")
            self._file.flush()
        except (OSError, ValueError):
            self.error = "Could not save the ride log."
            self._close()

    def _point(self, ride, sample, utc):
        if ride.active <= self._last_active:
            return
        fields = {}
        for name, source in SOURCES.items():
            if sample.get(name) is not None:
                fields[name] = sample[name]
                if sample.get(source):
                    fields[source] = sample[source]
        if fields:
            self._write(dict(kind="record", utc=utc, active=ride.active, distance=ride.distance,
                             speed=ride.speed, altitude=ride.altitude, **fields))
            self._last_active = ride.active

    def _elapsed(self, ride, now):
        return max(ride.active + self._paused_time, now - self._start)

    def record(self, ride, sample):
        if self._file and self._pause is None and int(ride.active) > int(self._last_active):
            self._point(ride, sample, self._utc + self._elapsed(ride, monotonic()))
        return self.error

    def event(self, kind, ride, sample):
        if not self._file or kind not in ("pause", "resume", "finish"):
            return self.error
        now = monotonic()
        if self._pause is None:
            if kind == "resume":
                return self.error
            if kind == "pause":
                self._pause = now
            self._point(ride, sample, self._utc + self._elapsed(ride, now))
        else:
            if kind == "pause":
                return self.error
            self._paused_time += now - self._pause
            self._pause = None
        elapsed = self._elapsed(ride, now)
        entry = dict(kind=kind, utc=self._utc + elapsed, elapsed=elapsed,
                     active=ride.active, distance=ride.distance, ascent=ride.ascent)
        if kind == "finish":
            entry["reason"] = getattr(ride, "finish_reason", "manual")
        self._write(entry)
        if kind == "finish" and self._file:
            self._close()
            if not self.error:
                self.ride_id = self._path.name
        return self.error

    def save_fit(self, path, include_hr=False):
        if not self.ride_id:
            return self.error or "Finish the ride first."
        try:
            with self._path.open(encoding="utf-8") as log:
                export(log, Path(path), include_hr)
        except Exception:
            return "Could not save the FIT file."
        return ""
