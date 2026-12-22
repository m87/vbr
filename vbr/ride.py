from math import floor, hypot, isfinite

from .gpx import pine_pass
from .limits import ride_limit
from .ramp import Ramp
from .workout import FTP_WARMUP, Workout

TICKS_PER_SECOND = 60


def _reading(sample, key):
    value = sample.get(key)
    if isinstance(value, (int, float)) and isfinite(value) and value >= 0:
        return value
    return None


class Ride:
    def __init__(self, mode="open", ftp=200, plan=0, intensity=100, custom=None,
                 minutes=0, mass=85, gpx=None, seed=None, limit=None, ramp_limit=None):
        if mode not in {"open", "training", "freeride", "gpx", "ftp_test", "ramp_test"}:
            raise ValueError("Unknown ride mode.")
        if not isfinite(mass) or mass <= 0:
            raise ValueError("Mass must be positive.")
        self.mode = mode
        self.mass = mass
        self.limit = ride_limit(mode, limit, minutes)
        self.profile = gpx if mode == "gpx" else None
        if mode != "open" and self.profile is None:
            self.profile = pine_pass()
        self.ramp_limit = ramp_limit
        self.ramp = Ramp(TICKS_PER_SECOND) if mode == "ramp_test" else None
        self.workout = Workout(mode, ftp, plan, intensity, custom, seed, ramp_limit)
        self.duration = self.workout.duration
        if self.limit.kind == "time":
            self.duration = min(self.duration or self.limit.value, self.limit.value)
        self._route_end = mode == "gpx" or self.limit.kind == "lap"
        self._distance_end = self.profile.length if self._route_end else float("inf")
        if self.limit.kind == "distance":
            self._distance_end = min(self._distance_end, self.limit.value)
        self.ticks = 0
        self._pending = 0.0
        self.finish_reason = ""
        self._trace = []
        self._second_energy = self._second_power_time = 0.0
        self.distance = self.speed = self.ascent = self.active = 0.0
        self.altitude, self.grade = self.profile.metrics(0) if self.profile else (0.0, 0.0)
        self.avg_power = self.peak_power = 0.0
        self._energy = self._power_time = self._effort_energy = 0.0
        self._ftp_valid = True
        self.finished = self.paused = False

    def restart(self):
        workout = self.workout
        return Ride(mode=self.mode, ftp=workout.ftp, plan=workout.selected or workout.plan,
                    intensity=workout.intensity, mass=self.mass, gpx=self.profile,
                    seed=workout.seed, limit=self.limit, ramp_limit=self.ramp_limit)

    def _move(self, dt, power, measured):
        horizontal = 1 / hypot(1, self.grade)
        if measured is not None:
            self.speed = measured
            speed = measured
        elif power is not None:
            previous = self.speed
            traction = min(300, 0.97 * power / max(1, previous))
            drag = self.mass * 9.81 * horizontal * (self.grade + 0.0045) + 0.21 * previous**2
            self.speed = max(0, previous + dt * (traction - drag) / self.mass)
            speed = (self.speed + previous) / 2
        else:
            self.speed = speed = 0
        distance = self.distance + speed * horizontal * dt
        if distance >= self._distance_end - 1e-9:
            distance = self._distance_end
        if self.profile and distance != self.distance:
            laps, position = (0, distance) if self._route_end else divmod(distance, self.profile.length)
            altitude, self.grade = self.profile.metrics(position)
            if laps:
                altitude += laps * self.profile.elevation_change
            self.ascent += max(0, altitude - self.altitude)
            self.altitude = altitude
        self.distance = distance

    def _reason(self):
        if self.workout.duration and self.ticks >= self.workout.duration * TICKS_PER_SECOND:
            if self.ramp:
                return "ramp_limit"
            return "ftp_test" if self.mode == "ftp_test" else "workout"
        if self._route_end and self.distance >= self.profile.length:
            return "route"
        if self.distance >= self._distance_end:
            return "distance"
        if self.duration and self.ticks >= self.duration * TICKS_PER_SECOND:
            return "time"
        return ""

    def finish(self, reason="manual"):
        if not self.finished:
            self.finish_reason = self.ramp.finish_reason() if self.ramp and reason == "manual" else reason
            self.finished = True

    def _second_average(self):
        return self._second_energy / self._second_power_time if self._second_power_time else None

    def power_trace(self):
        return self._trace + ([self._second_average()] if self.ticks % TICKS_PER_SECOND else [])

    def advance(self, dt, sample, on_second=None):
        if not isfinite(dt) or dt <= 0 or self.paused or self.finished:
            return
        power = _reading(sample, "power_w")
        measured = _reading(sample, "speed_mps")
        cadence = _reading(sample, "cadence_rpm")
        self._pending += dt * TICKS_PER_SECOND
        count = floor(self._pending + 1e-9)
        self._pending = max(0.0, self._pending - count)
        step = 1 / TICKS_PER_SECOND
        for _ in range(count):
            self._move(step, power, measured)
            if power is not None:
                self._second_energy += step * power
                self._second_power_time += step
                self._energy += step * power
                self._power_time += step
                self.avg_power = self._energy / self._power_time
                self.peak_power = max(self.peak_power, power)
            if self.mode == "ftp_test" and self.active >= FTP_WARMUP:
                if power is None:
                    self._ftp_valid = False
                else:
                    self._effort_energy += power * step
            ramp_end = self.ramp.observe(self.active, power, cadence) if self.ramp else ""
            self.ticks += 1
            self.active = self.ticks / TICKS_PER_SECOND
            self.finish_reason = self._reason() or ramp_end
            self.finished = bool(self.finish_reason)
            if self.ticks % TICKS_PER_SECOND == 0:
                self._trace.append(self._second_average())
                self._second_energy = self._second_power_time = 0.0
                if on_second:
                    on_second()
            if self.finished or self.paused:
                self._pending = 0.0
                break

    def pause(self):
        if self.ramp:
            self.finish("ramp_interrupted")
            return
        if self.mode == "ftp_test" and FTP_WARMUP <= self.active < self.workout.duration:
            self._ftp_valid = False
        self.paused = True

    def resume(self):
        self.paused = False

    def goal(self):
        if self.finished:
            return dict(target_w=0, label="Complete", percent=0, remaining=0, progress=1.0)
        goal = self.workout.info(self.active, self.grade)
        if self.mode == "training" and floor(self.active) + goal["remaining"] >= self.duration:
            goal["next_w"] = 0
        return goal

    def ftp_effort_average(self):
        if self.mode == "ftp_test" and self._ftp_valid and self.active > FTP_WARMUP:
            return self._effort_energy / (self.active - FTP_WARMUP)

    def estimated_ftp(self):
        if self.ramp:
            return self.ramp.estimate() if self.finish_reason == "ramp_test" else 0
        average = self.ftp_effort_average() if self.finish_reason == "ftp_test" else None
        return floor(0.95 * average + 0.500000001) if average is not None else 0
