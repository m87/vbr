import unittest

from vbr.ride import Ride


class RideTest(unittest.TestCase):
    def test_open_sources(self):
        ride = Ride()
        self.assertEqual((ride.duration, ride.goal()["target_w"]), (0, 0))
        seconds = []
        ride.advance(2.5, {"heart_rate_bpm": 120}, lambda: seconds.append(ride.active))
        self.assertEqual(seconds, [1, 2])
        self.assertEqual((ride.distance, ride.speed, ride.grade), (0, 0, 0))
        ride.advance(1, {"power_w": 200, "speed_mps": 4})
        self.assertAlmostEqual(ride.distance, 4)
        ride.advance(1, {"power_w": 0, "speed_mps": 0})
        self.assertAlmostEqual(ride.avg_power, 100)
        self.assertEqual(ride.peak_power, 200)
        ride.advance(1, {"power_w": 200})
        self.assertGreater(ride.speed, 0)

    def test_frame_rate_pause_and_limit(self):
        distances = []
        for fps in [30, 60, 120]:
            ride = Ride(mode="freeride", minutes=1)
            for _ in range(3 * fps):
                ride.advance(1 / fps, {"power_w": 180})
            distances.append(ride.distance)
            ride.pause()
            ride.advance(3, {"power_w": 300})
            self.assertEqual(ride.distance, distances[-1])
            ride.resume()
            ride.advance(100, {"power_w": 180})
            self.assertTrue(ride.finished)
            self.assertEqual(ride.active, 60)
        self.assertLess(max(distances) - min(distances), 1e-6)

    def test_callback_can_pause(self):
        ride = Ride()
        ride.advance(3, {}, ride.pause)
        self.assertEqual(ride.active, 1)

    def test_ftp(self):
        for interrupt in ("warmup", "effort", "missing"):
            ride = Ride(mode="ftp_test")
            ride.advance(299, {"power_w": 300})
            self.assertEqual(ride.goal()["remaining"], 1)
            if interrupt == "warmup":
                ride.pause()
                ride.resume()
            ride.advance(1, {"power_w": 300})
            self.assertEqual(ride.goal()["remaining"], 1200)
            self.assertEqual(ride.goal()["target_w"], 0)
            self.assertIsNone(ride.ftp_effort_average())
            if interrupt == "effort":
                ride.pause()
                ride.resume()
            ride.advance(600, {"power_w": 200})
            ride.advance(599, {"power_w": 0})
            self.assertEqual(ride.estimated_ftp(), 0)
            ride.advance(1, {} if interrupt == "missing" else {"power_w": 0})
            self.assertTrue(ride.finished)
            self.assertEqual(ride.estimated_ftp(), 95 if interrupt == "warmup" else 0)
            if interrupt == "warmup":
                self.assertAlmostEqual(ride.ftp_effort_average(), 100)
            else:
                self.assertIsNone(ride.ftp_effort_average())

    def test_ftp_uses_unrounded_effort_average_and_requires_full_time(self):
        ride = Ride(mode="ftp_test")
        ride.advance(300, {"power_w": 150})
        ride.advance(300, {"power_w": 249})
        ride.advance(899, {"power_w": 250})
        self.assertEqual(ride.estimated_ftp(), 0)
        ride.advance(1, {"power_w": 250})
        self.assertAlmostEqual(ride.ftp_effort_average(), 249.75)
        self.assertEqual(ride.estimated_ftp(), 237)
