import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import fitdecode


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from desktop import ROOT, editor, isolated_environment


def decode(path):
    with fitdecode.FitReader(path, check_crc=fitdecode.CrcCheck.RAISE) as reader:
        return [(msg.name, {f.name: f.value for f in msg.fields})
                for msg in reader if isinstance(msg, fitdecode.FitDataMessage)]


class ExportTest(unittest.TestCase):
    def test_recorded_ride(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)
            env = isolated_environment(folder)
            env["VBR_FIT_TEST_DIR"] = target.as_posix()
            run = subprocess.run([editor(), "--headless", "--path",
                                  "game", "--script", "../tests/logbook.gd"], cwd=ROOT, env=env,
                                 capture_output=True, encoding="utf-8", timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
            self.assertNotIn("SCRIPT ERROR", run.stderr)
            expected = json.loads(next(s for s in run.stdout.splitlines() if s.startswith("{")))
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
