import tempfile
import unittest
from collections import Counter

from vbr.library import Block, Library, Plan
from vbr.workout import Workout, intervals, plans


class WorkoutTest(unittest.TestCase):
    def test_training(self):
        for plan in range(3):
            workout = Workout("training", 200, plan, 100)
            elapsed = 0
            for seconds, percent in intervals(plan):
                goal = workout.info(elapsed, 0)
                self.assertEqual((goal["remaining"], goal["target_w"]), (seconds, 2 * percent))
                elapsed += seconds
            self.assertEqual(workout.duration, elapsed)
            self.assertEqual(workout.info(elapsed, 0)["target_w"], 0)
        with self.assertRaises(ValueError):
            Workout("training", 250, 3, 80, custom=[[16, 100]])
        plan = Plan("personal", "Personal", (Block(16, 100), Block(20, 50)))
        workout = Workout("training", 250, plan, 80)
        self.assertEqual(workout.info(2.5, 0), dict(target_w=200, remaining=14, progress=2.5/16,
                                                    label="Block 1", percent=80, block=1, count=2, role="", next_w=100))
        self.assertEqual(workout.info(16, 0)["target_w"], 100)

    def test_catalogue_boundaries(self):
        with tempfile.TemporaryDirectory() as folder:
            library = Library(folder)
        self.assertEqual(library.error, "")
        plans = library.builtins[3:]
        self.assertEqual(Counter(p.duration for p in plans), {s: 3 for s in (1200, 1800, 2400, 3600)})
        for plan in plans:
            workout = Workout("training", 200, plan, 100)
            self.assertEqual(workout.selected, plan)
            elapsed = 0
            for index, block in enumerate(plan.blocks):
                for offset in (0, block.seconds - 0.001):
                    goal = workout.info(elapsed + offset, 0)
                    self.assertEqual(goal["role"], block.role)
                    self.assertEqual(goal["block"], index + 1)
                    self.assertEqual(goal["count"], len(plan.blocks))
                    self.assertEqual(goal["target_w"], 2 * block.percent)
                    self.assertEqual(goal["remaining"], block.seconds if offset == 0 else 1)
                    self.assertEqual(goal["next_w"], 2 * plan.blocks[index + 1].percent
                                     if index + 1 < len(plan.blocks) else 0)
                elapsed += block.seconds
            self.assertEqual(workout.info(elapsed, 0)["label"], "Complete")
        surges = Workout("training", 200, library.get("vbr-20-surges"), 100)
        self.assertEqual([surges.info(t, 0)["target_w"] for t in (359.99, 360, 390)], [130, 220, 110])
        self.assertEqual(surges.info(180, 0)["label"], "Warm-up")

    def test_grade_and_freeride(self):
        workout = Workout("gpx", 200, 0, 120)
        self.assertEqual([workout.info(0, g)["percent"] for g in [-1, .06, 1]], [36, 114, 144])
        self.assertEqual(len(plans("freeride")), 3)
        for plan in range(3):
            times = range(0, 300, 3)
            workout = Workout("freeride", 200, plan, 100, seed=13)
            values = [workout.info(t, 0)["percent"] for t in times]
            replica = Workout("freeride", 200, plan, 100, seed=13)
            self.assertEqual(values[::-1], [replica.info(t, 0)["percent"] for t in times[::-1]])
            self.assertGreater(len(set(values)), 1)
            self.assertTrue(all(45 <= v <= 115 for v in values))
            if plan == 0:
                self.assertTrue(all(abs(a-b) <= 5 for a, b in zip(values, values[1:])))
            if plan == 2:
                self.assertTrue(all((v >= 95) == (t % 90 < 30) for t, v in zip(times, values)))
