import re
from dataclasses import dataclass

MAX_VALUE = (1 << 63) - 1


@dataclass(frozen=True)
class Limit:
    kind: str
    value: int = 0

    def __post_init__(self):
        if type(self.value) is not int:
            raise ValueError("The ride limit must be a whole number.")
        if self.kind in ("time", "distance"):
            if not 0 < self.value <= MAX_VALUE:
                raise ValueError("Enter a positive ride limit within range.")
        elif self.kind not in ("lap", "open", "full") or self.value != 0:
            raise ValueError("Invalid ride limit.")


def _positive(digits, multiplier):
    digits = digits.lstrip("0")
    if not digits or len(digits) > 19 or int(digits) > MAX_VALUE // multiplier:
        raise ValueError("Enter a positive value within range.")
    return int(digits) * multiplier


def parse_km(text):
    match = re.fullmatch(r"([0-9]+)(?:[.,]([0-9]{1,3}))?", text.strip())
    if not match:
        raise ValueError("Enter kilometres with up to three decimal places.")
    return _positive(match[1] + (match[2] or "").ljust(3, "0"), 1)


def parse_minutes(text):
    digits = text.strip()
    if not re.fullmatch(r"[0-9]+", digits):
        raise ValueError("Enter whole minutes.")
    return _positive(digits, 60)


def ride_limit(mode, limit, minutes):
    if mode in ("ftp_test", "ramp_test"):
        return Limit("full")
    default = {"open": "open", "freeride": "lap", "training": "full", "gpx": "full"}[mode]
    if limit is None:
        if mode in ("open", "freeride"):
            if minutes == -1:
                return Limit("open")
            if minutes > 0:
                return Limit("time", parse_minutes(str(minutes)))
        return Limit(default)
    if limit.kind in (default, "time", "distance") or (mode == "freeride" and limit.kind == "open"):
        return limit
    raise ValueError("This limit is unavailable in the selected mode.")
