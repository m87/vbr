import tempfile
import unittest
from dataclasses import FrozenInstanceError

from vbr.gpx import Profile
from vbr.library import Block, Library, Plan
from vbr.limits import Limit, parse_km, parse_minutes
from vbr.ride import Ride


class LimitTests(unittest.TestCase):
    def test_exact_input(self):
        for text in ("12,5", "12.5", " 012.500 "):
            self.assertEqual(parse_km(text), 12500)
        self.assertEqual(parse_km("0,001"), 1)
        self.assertEqual(parse_minutes("37"), 2220)
        self.assertEqual(parse_km("9223372036854775.807"), 2**63 - 1)
        for text in ("0", "", "-1", "nan", "inf", "1,2.3", "1e2", "9" * 100, "+5", "0.0000"):
            for parse in (parse_km, parse_minutes):
                with self.subTest(text=text, parse=parse), self.assertRaises(ValueError):
                    parse(text)
        for text in ("1.5", "2,00", "153722867280912931"):
            with self.assertRaises(ValueError):
                parse_minutes(text)
        with self.assertRaises(ValueError):
            parse_km("9223372036854775.808")

    def test_validated_immutable_limit(self):
        for args in [("time", 0), ("distance", -1), ("full", 1), ("bad", 0),
                     ("time", 2**63), ("time", True), ("distance", 1.5)]:
            with self.assertRaises(ValueError):
                Limit(*args)
        limit = Limit("lap")
        with self.assertRaises(FrozenInstanceError):
            limit.kind = "open"

    def test_distance_and_route(self):
        for meters in (2500, 4000, 12500):
            ride = Ride(mode="freeride", limit=Limit("distance", meters))
            ride.advance(2000, {"speed_mps": 17, "power_w": 150})
            self.assertEqual((ride.distance, ride.finish_reason), (meters, "distance"))
            laps, offset = divmod(meters, 4000)
            self.assertAlmostEqual(ride.altitude, 14*laps + ride.profile.height(offset))
            self.assertGreaterEqual(ride.ascent + .05, laps * ride.profile.ascent)
            self.assertLess(ride.active, 2000)
        for mode in ("gpx", "freeride"):
            ride = Ride(mode=mode)
            ride.advance(2000, {"speed_mps": 15})
            self.assertEqual((ride.finish_reason, ride.distance), ("route", 4000))
            ride.finish()
            self.assertEqual(ride.finish_reason, "route")

    def test_pause_time_open(self):
        ride = Ride(mode="freeride", limit=Limit("time", 2220))
        ride.advance(200, {"speed_mps": 17})
        state = ride.active, ride.distance, ride.goal()
        ride.pause()
        ride.advance(300, {"speed_mps": 11})
        self.assertEqual((ride.active, ride.distance, ride.goal()), state)
        ride.resume()
        ride.advance(2500, {"speed_mps": 11})
        self.assertEqual((ride.active, ride.ticks, ride.finish_reason), (2220, 133200, "time"))
        for ride in (Ride(), Ride(mode="freeride", minutes=-1)):
            ride.advance(420, {"speed_mps": 20})
            self.assertGreater(ride.distance, 8200)
            self.assertFalse(ride.finished)
            self.assertEqual(ride.limit, Limit("open"))
        ride.finish()
        ride.advance(1, {})
        self.assertEqual((ride.active, ride.finish_reason), (420, "manual"))

    def test_training_earlier_or_tie(self):
        plan = Plan("test", "Test plan", (Block(900, 80), Block(900, 60)))
        for seconds, reason in [(1200, "time"), (1800, "workout"), (2400, "workout")]:
            ride = Ride(mode="training", plan=plan,
                        limit=Limit("time", seconds))
            ride.advance(2400, {"speed_mps": 10})
            self.assertEqual(ride.workout.duration, 1800)
            self.assertEqual((ride.active, ride.duration), (min(seconds, 1800), min(seconds, 1800)))
            self.assertEqual(ride.finish_reason, reason)
            self.assertGreater(ride.distance, 8000)
        ride = Ride(mode="training", limit=Limit("distance", 30))
        ride.advance(90, {"speed_mps": 5})
        self.assertEqual((ride.distance, ride.finish_reason), (30, "distance"))

    def test_all_new_workouts_finish_once(self):
        with tempfile.TemporaryDirectory() as folder:
            plans = Library(folder).builtins[3:]
        for plan in plans:
            with self.subTest(plan=plan.id):
                ride = Ride("training", plan=plan)
                finishes = []

                def second():
                    if ride.finished:
                        finishes.append((ride.active, ride.finish_reason))

                ride.advance(plan.duration + 1, {"power_w": 0, "speed_mps": 0}, second)
                ride.advance(1, {"power_w": 100}, second)
                ride.finish()
                self.assertEqual(finishes, [(plan.duration, "workout")])
                self.assertEqual(len(ride.power_trace()), plan.duration)

    def test_gpx_earlier_or_tie(self):
        profile = Profile([0, 8000], [300, 300])
        for kind, value, reason, meters in [
            ("distance", 5000, "distance", 5000), ("distance", 10000, "route", 8000),
            ("distance", 8000, "route", 8000), ("time", 60, "time", 600),
            ("time", 800, "route", 8000),
        ]:
            ride = Ride(mode="gpx", gpx=profile, limit=Limit(kind, value))
            ride.advance(900, {"speed_mps": 10})
            self.assertEqual(ride.finish_reason, reason)
            self.assertAlmostEqual(ride.distance, meters)

    def test_replay_preserves_profile_and_pattern(self):
        ride = Ride(mode="freeride", plan=1, seed=35, limit=Limit("distance", 7250))
        ride.advance(125, {"power_w": 160})
        repeated = ride.restart()
        self.assertEqual(repeated.active, 0)
        self.assertEqual(repeated.limit, ride.limit)
        self.assertEqual(repeated.workout.info(125, 0), ride.goal())
        route = Profile([0, 8000], [300, 450])
        ride = Ride(mode="gpx", gpx=route, limit=Limit("time", 60))
        self.assertIs(ride.restart().profile, route)

    def test_trace_and_finish_callback(self):
        ride = Ride(limit=Limit("distance", 25))
        points = []
        sample = {"power_w": 0, "speed_mps": 10}
        ride.advance(.5, sample)
        ride.advance(30, sample | {"power_w": 200}, lambda: points.append((ride.active, ride.distance)))
        self.assertEqual([s for s, d in points], [1, 2])
        self.assertEqual(ride.ticks, 150)
        for actual, expected in zip(ride.power_trace(), (100, 200, 200), strict=True):
            self.assertAlmostEqual(actual, expected)
        ride = Ride(limit=Limit("time", 1))
        ride.advance(2, {"heart_rate_bpm": 120}, lambda: points.append((ride.active, ride.finish_reason)))
        self.assertEqual(points[-1], (1, "time"))
        self.assertEqual(ride.power_trace(), [None])

    def test_ftp_ignores_limit_manual_result(self):
        ride = Ride(mode="ftp_test", limit=Limit("distance", 50))
        self.assertEqual((ride.limit, ride.duration), (Limit("full"), 1500))
        ride.advance(1499, {"power_w": 200, "speed_mps": 10})
        ride.finish()
        self.assertEqual((ride.finish_reason, ride.estimated_ftp()), ("manual", 0))
