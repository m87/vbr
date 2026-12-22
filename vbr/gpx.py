from array import array
from bisect import bisect_right
from math import asin, cos, isfinite, radians, sin, sqrt
from pathlib import Path
from xml.parsers import expat

LIMIT = 32 * 1024 * 1024


def pine_pass():
    return Profile(
        (0, 190, 440, 780, 965, 1360, 1600, 1880, 2200, 2500, 2640, 3060, 3500, 3800, 4000),
        (370, 370, 378, 393, 396, 383, 383, 392, 409, 420, 420, 397, 380, 380, 384),
    )


class Profile:
    def __init__(self, distances, heights):
        self._x = distances
        self._y = heights
        self.length = distances[-1]
        self.elevation_change = heights[-1] - heights[0]
        self._window = min(25.0, self.length / 4)
        self._areas = array("d", [0.0])
        for i in range(1, len(distances)):
            dx = distances[i] - distances[i - 1]
            self._areas.append(self._areas[-1] + dx * (heights[i] + heights[i - 1]) / 2)
        self._start = heights[0] - self._smooth(0)[0]
        self._end = heights[-1] - self._smooth(self.length)[0]
        count = min(1_000_000, max(2, int(self.length + 0.999999)))
        old = self.height(0)
        self.ascent = 0.0
        for i in range(1, count + 1):
            new = self.height(self.length * i / count)
            self.ascent += max(0, new - old)
            old = new

    def _area(self, x):
        i = min(len(self._x) - 2, max(0, bisect_right(self._x, x) - 1))
        dx = x - self._x[i]
        h = self._y[i] + dx * (self._y[i + 1] - self._y[i]) / (self._x[i + 1] - self._x[i])
        return self._areas[i] + dx * (self._y[i] + h) / 2, h

    def _smooth(self, x):
        w = self._window
        a, ha = self._area(x - w)
        b, hb = self._area(x + w)
        return (b - a) / (2 * w), (hb - ha) / (2 * w)

    def metrics(self, x):
        x = min(self.length, max(0, x))
        w = self._window
        a, b = max(0, 1 - x / w), max(0, 1 - (self.length - x) / w)
        h, slope = self._smooth(x)
        return h + self._start*a*a + self._end*b*b, slope + 2*(self._end*b - self._start*a)/w

    def height(self, x):
        return self.metrics(x)[0]

    def slope(self, x):
        return self.metrics(x)[1]


def _distance(previous, current):
    lat, lon = map(radians, previous)
    y, x = map(radians, current)
    h = sin((y - lat)/2)**2 + cos(y)*cos(lat)*sin((x - lon)/2)**2
    return 12742000 * asin(sqrt(max(0, min(1, h))))


def _invalid(*args):
    raise ValueError("Invalid GPX file.")


def _number(text, maximum):
    try:
        value = float(text)
    except (ValueError, TypeError):
        _invalid()
    if not isfinite(value) or abs(value) > maximum:
        _invalid()
    return value


def load_gpx(path):
    if "://" in str(path) or str(path).replace("\\", "/").startswith("//"):
        raise ValueError("Choose a local GPX file.")
    roles = []
    x, y = array("d"), array("d")
    previous = current = None
    offset = 0
    elevation = ""
    parents = {"gpx": None, "trk": "gpx", "trkseg": "trk", "trkpt": "trkseg", "ele": "trkpt"}

    def start(name, attrs):
        nonlocal previous, current, elevation
        tag = name.rsplit("}", 1)[-1]
        parent = roles[-1] if roles else None
        if len(roles) > 128 or parent == "ele" or (not roles and tag != "gpx"):
            _invalid()
        role = tag if tag in parents and parents[tag] == parent else ""
        roles.append(role)
        if role == "trkseg":
            previous = None
        if role == "trkpt":
            current = (_number(attrs.get("lat"), 90), _number(attrs.get("lon"), 180))
            elevation = ""

    def chars(data):
        nonlocal elevation
        if roles and roles[-1] == "ele":
            elevation += data
            if len(elevation) > 256:
                _invalid()

    def end(name):
        nonlocal previous, offset
        if roles.pop() != "trkpt":
            return
        height = _number(elevation, 1e6)
        if previous is None:
            offset = y[-1] - height if y else 0
            if not y:
                x.append(0)
                y.append(height)
        else:
            delta = _distance(previous, current)
            if delta > 0.000001:
                x.append(x[-1] + delta)
                y.append(height + offset)
        previous = current

    parser = expat.ParserCreate(namespace_separator="}")
    parser.StartElementHandler, parser.EndElementHandler = start, end
    parser.CharacterDataHandler = chars
    parser.StartDoctypeDeclHandler = _invalid
    try:
        local = Path(path)
        if not local.is_file():
            raise ValueError("Choose a local GPX file.")
        with local.open("rb") as stream:
            total = 0
            while chunk := stream.read(65536):
                total += len(chunk)
                if total > LIMIT:
                    raise ValueError("The GPX file exceeds the 32 MiB limit.")
                parser.Parse(chunk, False)
            parser.Parse(b"", True)
    except (OSError, expat.ExpatError):
        raise ValueError("Could not read the GPX file.") from None
    if len(x) < 2:
        raise ValueError("The GPX track has no segments with a nonzero length.")
    return Profile(x, y)
