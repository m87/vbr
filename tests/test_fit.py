import json
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import fitdecode


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vbr.logbook import Logbook


def decode(path):
    with fitdecode.FitReader(path, check_crc=fitdecode.CrcCheck.RAISE) as reader:
        return [(msg.name, {f.name: f.value for f in msg.fields})
                for msg in reader if isinstance(msg, fitdecode.FitDataMessage)]


class ExportTest(unittest.TestCase):
    def test_hr_only(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)
            book = Logbook(target)
            ride = SimpleNamespace(active=0, mass=85, speed=0, distance=0, altitude=100, ascent=0)
            book.begin(ride, {})
            for active, sample in [(1, {"heart_rate_bpm": 120}), (1.1, {"heart_rate_bpm": 130}),
                                   (2, {}), (3, {"heart_rate_bpm": 126})]:
                ride.active = active
                book.record(ride, sample)
            book.event("finish", ride, {})
            self.assertEqual(book.save_fit(target / "hr.fit", True), "")
            records = records_from(target)
            self.assertEqual([row["heart_rate"] for row in records], [120, 126])
            self.assertTrue(all("power" not in row for row in records))
            invalid = Logbook(target / "hr.fit")
            self.assertTrue(invalid.begin(ride, {}))
            self.assertTrue(invalid.error)
            self.assertFalse(invalid.ride_id)

    def test_recorded_ride(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)
            clock = self.enterContext(patch("vbr.logbook.monotonic", return_value=100.0))
            ride = SimpleNamespace(active=0.0, mass=85, distance=0.0, speed=0.0,
                                   ascent=0.0, altitude=370)
            sample = dict(power_w=180, power_source="FTMS", cadence_rpm=80.5,
                          cadence_source="FTMS", heart_rate_bpm=125, heart_rate_source="HR")
            book = Logbook(target)
            self.assertEqual(book.begin(ride, sample), "")
            self.assertEqual(book.ride_id, "")
            self.assertTrue(book.save_fit(target / "partial.fit", True))
            ride.active = ride.distance = 1.0
            book.record(ride, sample)
            del sample["heart_rate_bpm"]
            sample["power_w"] = 0
            ride.active = ride.distance = 2.0
            book.record(ride, sample)
            ride.active = ride.distance = 2.25
            clock.return_value = 102.25
            book.event("pause", ride, sample)
            clock.return_value += 1.1
            book.record(ride, sample)
            book.event("resume", ride, sample)
            sample["power_w"] = 210
            ride.active = ride.distance = 3.0
            book.record(ride, sample)
            ride.active = ride.distance = 3.5
            book.event("pause", ride, {})
            clock.return_value += 0.1
            book.event("finish", ride, sample)
            expected = dict(distance=3.5, active=3.5, elapsed=4.7)
            self.assertRegex(book.ride_id, r"^[0-9]+-[0-9a-f]{16}\.jsonl$")
            self.assertTrue(book.save_fit(target / "missing" / "ride.fit", True))
            self.assertEqual(book.error, "")
            for filename, include_hr in (("hr.fit", True), ("private.fit", False)):
                self.assertEqual(book.save_fit(target / filename, include_hr), "")
            ride.active = ride.distance = 0.0
            sample["heart_rate_bpm"] = 257
            book.begin(ride, sample)
            ride.active = ride.distance = 3.5
            sample["heart_rate_bpm"] = 254
            book.event("finish", ride, sample)
            self.assertEqual(book.save_fit(target / "fraction.fit", True), "")
            for filename in ("hr.fit", "private.fit"):
                msgs = decode(target / filename)
                names = [name for name, _ in msgs]
                self.assertEqual(names[0], "file_id")
                self.assertEqual(msgs[0][1]["type"], "activity")
                self.assertEqual(names[-3:], ["lap", "session", "activity"])
                events = [d["event_type"] for n, d in msgs if n == "event"]
                self.assertEqual(events, ["start", "stop_all", "start", "stop_all"])
                running = False
                for n, d in msgs:
                    if n == "event":
                        running = d["event_type"] == "start"
                    if n == "record":
                        self.assertTrue(running)
                    self.assertFalse(any("position" in k or "serial" in k for k in d))
                    if filename == "private.fit":
                        self.assertNotIn("heart_rate", d)
                records = [d for n, d in msgs if n == "record"]
                self.assertEqual([d["power"] for d in records], [180, 180, 0, 0, 210])
                self.assertEqual(records[0]["fractional_cadence"], 0.5)
                if filename == "hr.fit":
                    self.assertEqual([d.get("heart_rate") for d in records], [125, 125, None, None, None])
                for n, d in msgs[-3:-1]:
                    self.assertEqual(d["sport"], "cycling")
                    self.assertEqual(d["sub_sport"], "virtual_activity")
                    self.assertAlmostEqual(d["total_elapsed_time"], expected["elapsed"], delta=0.001)
                    self.assertEqual(d["total_timer_time"], expected["active"])
                    self.assertAlmostEqual(d["total_distance"], expected["distance"], delta=0.01)
            records = [d for n, d in decode(target / "fraction.fit") if n == "record"]
            self.assertEqual([row.get("heart_rate") for row in records], [None, 254])
            self.assertEqual([row["power"] for row in records], [210, 210])
            self.assertAlmostEqual(records[-1]["distance"], expected["distance"], delta=0.01)
            logs = list(target.rglob("*.jsonl"))
            self.assertEqual(len(logs), 2)
            if sys.platform != "win32":
                self.assertTrue(all(log.stat().st_mode & 0o777 == 0o600 for log in logs))
            self.assertTrue(any(json.loads(line).get("heart_rate_bpm") == 257
                                for log in logs for line in log.read_text().splitlines()))
            ride = max(([json.loads(line) for line in log.read_text().splitlines()] for log in logs), key=len)
            self.assertEqual([r["kind"] for r in ride if r["kind"] != "record"],
                             ["start", "pause", "resume", "pause", "finish"])
            for row, fields in zip((r for r in ride if r["kind"] == "record"), records_from(target)):
                self.assertEqual(row["power_source"], "FTMS")
                self.assertEqual(int(row["utc"]), fields["timestamp"].timestamp())
                for k, tolerance in (("speed", 0.001), ("altitude", 0.2), ("distance", 0.01)):
                    self.assertAlmostEqual(row[k], fields[k], delta=tolerance)


def records_from(target):
    return [d for n, d in decode(target / "hr.fit") if n == "record"]


if __name__ == "__main__":
    unittest.main()
