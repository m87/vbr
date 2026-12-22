import tempfile
import unittest
from pathlib import Path

from vbr.gpx import LIMIT, load_gpx
from vbr.ride import Ride


def point(lat, lon, ele):
    return f'<trkpt lat="{lat}" lon="{lon}"><ele>{ele}</ele></trkpt>'


TRACK = ("<gpx xmlns='urn:gpx'><trk><trkseg>" + point(0, 0, 120) + point(0, 0, 999)
         + point(0, .001, 121) + "</trkseg><trkseg>" + point(60, 10, 500)
         + point(60, 10.001, 507) + "</trkseg></trk></gpx>")


class GpxTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "course.gpx"

    def test_segment_join_and_course_finish(self):
        self.path.write_text(TRACK)
        course = load_gpx(self.path)
        self.assertAlmostEqual(course.length, 166.792, places=2)
        self.assertAlmostEqual(course.ascent, 8)
        ride = Ride(mode="gpx", gpx=course)
        self.assertAlmostEqual(ride.altitude, 120)
        self.assertGreater(ride.goal()["percent"], 65)
        ride.advance(60, {"speed_mps": 5})
        self.assertTrue(ride.finished)
        self.assertEqual(ride.distance, course.length)
        self.assertAlmostEqual(ride.ascent, course.ascent)
        self.assertAlmostEqual(ride.altitude, 128)

    def test_invalid(self):
        for xml in ["<gpx/>", TRACK[:-10], "<!DOCTYPE gpx>" + TRACK,
                    TRACK.replace('lat="60"', 'lat="91"'), TRACK.replace(">121<", ">nan<"),
                    TRACK.replace("<ele>121</ele>", "<ext><ele>121</ele></ext>")]:
            with self.subTest(xml=xml):
                self.path.write_text(xml)
                with self.assertRaises(ValueError):
                    load_gpx(self.path)
        for path in ["https://example.invalid/x", "//host/course.gpx"]:
            with self.assertRaises(ValueError):
                load_gpx(path)

    def test_size_limit(self):
        with self.path.open("wb") as stream:
            stream.write(b"<gpx>")
            stream.write(b" " * LIMIT)
        with self.assertRaisesRegex(ValueError, "32 MiB"):
            load_gpx(self.path)
