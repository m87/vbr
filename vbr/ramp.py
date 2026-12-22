from collections import deque
from math import floor

WARMUP_SECONDS = 5 * 60
WARMUP_WATTS = 80
FIRST_WATTS = 100
STEP_WATTS = 20
STEP_SECONDS = 60


def target_at(active):
    if active < WARMUP_SECONDS:
        return WARMUP_WATTS
    return FIRST_WATTS + int((active - WARMUP_SECONDS) // STEP_SECONDS) * STEP_WATTS


def last_target(ceiling):
    if ceiling < FIRST_WATTS:
        return 0
    return FIRST_WATTS + (ceiling - FIRST_WATTS) // STEP_WATTS * STEP_WATTS


def duration(ceiling):
    if not last_target(ceiling):
        raise ValueError("The ramp test needs an ERG limit of at least 100 W.")
    steps = 1 + (ceiling - FIRST_WATTS) // STEP_WATTS
    return WARMUP_SECONDS + STEP_SECONDS * steps


class Ramp:
    def __init__(self, ticks_per_second):
        self.rate = ticks_per_second
        self.window = deque(maxlen=STEP_SECONDS * ticks_per_second)
        self.total = 0.0
        self.best = None
        self.slow = 0
        self.below = 0

    def observe(self, active, power, cadence):
        if power is None:
            return "ramp_interrupted"
        stopped = power == 0 or (cadence is not None and cadence < 35)
        self.slow = self.slow + 1 if stopped else 0
        if active >= WARMUP_SECONDS:
            if len(self.window) == self.window.maxlen:
                self.total -= self.window.popleft()
            self.window.append(power)
            self.total += power
            if len(self.window) == self.window.maxlen:
                self.best = max(self.best or 0, self.total / len(self.window))
            self.below = self.below + 1 if power < 0.9 * target_at(active) else 0
        if self.slow >= 1.5 * self.rate or self.below >= 10 * self.rate:
            return self.finish_reason()
        return ""

    def finish_reason(self):
        return "ramp_test" if self.best else "ramp_early"

    def estimate(self):
        return floor(0.75 * self.best + 0.500000001) if self.best else 0
