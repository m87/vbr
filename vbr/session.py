from math import sin
from time import monotonic

from .logbook import Logbook
from .overlay import IntervalCue, Readout
from .progress import ftp_effort_detail, session_progress
from .style import elapsed
from .workout import FTP_WARMUP


def preview(ride, manual_watts=None):
    t = ride.active
    watts = manual_watts
    if watts is None:
        watts = ride.goal()["target_w"] or round(195 + 13 * sin(t / 3) + 8 * sin(t / 5))
    return {"power_w": watts, "cadence_rpm": round(88 + 5 * sin(t / 4)) if watts else 0,
            "heart_rate_bpm": round(135 + 6 * sin(t / 11))}


class Session:
    def __init__(self, ride, sensors, settings, demo=False, clock=monotonic):
        self.ride = ride
        self.sensors = sensors
        self.settings = settings
        self.demo = demo
        self.manual_watts = None
        self.clock = clock
        self.sample = preview(ride) if demo else sensors.readings()
        self.heart_only = (not demo and ride.mode == "open" and not sensors.links["trainer"].id
                           and "power_w" not in self.sample)
        self.required = "heart_rate_bpm" if self.heart_only else "power_w"
        if self.required not in self.sample:
            raise ValueError("Wait for a live reading before starting.")
        self.log = None
        self.pulse_sum = self.pulse_seconds = self.max_pulse = 0
        self.cadence_sum = self.cadence_seconds = 0
        self.auto_pause = ""
        self.unconfirmed_since = None
        self.ended = False
        if not demo:
            self.log = Logbook(settings.folder)
            if error := self.log.begin(ride, self.sample):
                raise ValueError(error)
        self.last = self.clock()

    @property
    def erg_limit(self):
        if self.ride.ramp and self.ride.ramp_limit is not None:
            return self.ride.ramp_limit
        return self.settings.ceiling

    @property
    def can_control(self):
        resistance = self.sensors.resistance
        allowed = self.ride.mode == "ramp_test" or (
            self.settings.ftp > 0 and self.ride.mode in ("training", "freeride", "gpx"))
        return (allowed and not self.demo and not self.ended and not self.ride.paused
                and self.erg_limit >= resistance.minimum and resistance.available
                and "power_w" in self.sample)

    def toggle_erg(self):
        if self.sensors.resistance.enabled:
            if self.ride.ramp:
                self.finish("ramp_interrupted")
            else:
                self.sensors.release_control()
        elif self.can_control:
            self.sensors.resistance.arm()

    def _ramp_control(self, now):
        resistance = self.sensors.resistance
        target = self.ride.goal()["target_w"]
        limit = self.erg_limit
        if target > resistance.power_limit(self.sample, limit):
            self.finish("ramp_limit")
            return
        self.sensors.control_power(self.sample, target, limit)
        if not resistance.enabled:
            self.finish("ramp_interrupted")
        elif resistance.state == "off" or resistance.confirmed == resistance.round_down(target):
            self.unconfirmed_since = None
        elif self.unconfirmed_since is None:
            self.unconfirmed_since = now
        elif now - self.unconfirmed_since >= 7:
            self.finish("ramp_interrupted")

    def tick(self):
        if self.ended:
            return
        now = self.clock()
        dt, self.last = now - self.last, now
        ride = self.ride
        self.sample = preview(ride, self.manual_watts) if self.demo else self.sensors.readings()
        if self.heart_only:
            self.sample = {k: v for k, v in self.sample.items() if k.startswith("heart_rate_")}
        if ride.paused:
            return
        if self.required not in self.sample:
            reason = "Heart rate lost" if self.heart_only else "Power lost"
            self.pause(reason)
            return
        if dt > 4.5:
            self.pause("Updates stopped")
            return
        live_ramp = ride.ramp is not None and not self.demo
        if live_ramp:
            resistance = self.sensors.resistance
            if not self.can_control or not resistance.enabled or (ride.active and resistance.state != "active"):
                self.finish("ramp_interrupted")
                return
            if ride.goal()["target_w"] > resistance.power_limit(self.sample, self.erg_limit):
                self.finish("ramp_limit")
                return
            if resistance.state != "active":
                self._ramp_control(now)
                return
        elif self.can_control and self.sensors.resistance.enabled:
            self.sensors.control_power(self.sample, ride.goal()["target_w"], self.erg_limit)
        before = ride.active
        if self.demo:
            while dt > 1e-10 and not ride.finished:
                part = min(dt, int(ride.active) + 1 - ride.active)
                ride.advance(part, self.sample)
                self.sample = preview(ride, self.manual_watts)
                dt -= part
        else:
            ride.advance(dt, self.sample, self._record)
        duration = ride.active - before
        if "heart_rate_bpm" in self.sample:
            pulse = self.sample["heart_rate_bpm"]
            self.pulse_seconds += duration
            self.pulse_sum += duration * pulse
            self.max_pulse = max(self.max_pulse, pulse)
        if "cadence_rpm" in self.sample:
            self.cadence_seconds += duration
            self.cadence_sum += duration * self.sample["cadence_rpm"]
        if ride.finished:
            self.finish()
        elif live_ramp:
            self._ramp_control(now)

    def _record(self):
        if self.log:
            self.log.record(self.ride, self.sample)

    def pause(self, reason=""):
        if self.ended or self.ride.paused:
            return
        if self.ride.ramp:
            self.finish("ramp_interrupted")
            return
        self.auto_pause = reason
        self.ride.pause()
        if self.log:
            self.sensors.release_control()
            self.log.event("pause", self.ride, self.sample)

    def resume(self):
        if self.ended or not self.ride.paused:
            return
        self.tick()
        if self.required not in self.sample:
            self.auto_pause = "Waiting for signal"
            return
        self.auto_pause = ""
        self.ride.resume()
        if self.log:
            self.log.event("resume", self.ride, self.sample)

    def finish(self, reason="manual"):
        if self.ended:
            return
        if self.ride.ramp and self.ride.ramp.best and not self.demo and not self.ride.finished and reason == "manual":
            resistance = self.sensors.resistance
            if (not resistance.enabled or resistance.state != "active" or
                    "power_w" not in self.sensors.readings() or self.clock() - self.last > 4.5):
                reason = "ramp_interrupted"
        self.ended = True
        self.ride.finish(reason)
        if self.log:
            self.sensors.release_control()
            self.log.event("finish", self.ride, self.sample)

    def control_info(self, target):
        resistance = self.sensors.resistance
        if self.log and self.log.error:
            return self.log.error, True
        if self.auto_pause:
            if self.required in self.sample:
                return "Ready to resume", True
            return self.auto_pause + "  ·  Check devices", True
        if self.demo:
            return (f"Manual demo  ·  {self.manual_watts} W" if self.manual_watts is not None else ""), False
        if resistance.warning:
            return resistance.warning, True
        if resistance.enabled or resistance.state == "releasing":
            cap = resistance.power_limit(self.sample, self.erg_limit)
            suffix = f"   ·   Limit {cap} W" if target > cap else ""
            return resistance.description() + suffix, False
        return "", False

    def detail(self, goal):
        ride = self.ride
        if ride.mode == "open":
            return ""
        if ride.mode == "ftp_test" and ride.active > FTP_WARMUP:
            return ftp_effort_detail(ride.ftp_effort_average())
        title = f"Grade {ride.grade:+.1%}" if ride.mode == "gpx" else goal["label"]
        if goal.get("block"):
            title = f"{goal['block']}/{goal['count']}  {title}"
        parts = [title]
        if goal["remaining"]:
            parts.append(elapsed(goal["remaining"]))
        if ride.mode == "ftp_test" and ride.active < FTP_WARMUP:
            parts.append("Next 20 min effort")
        if goal["target_w"]:
            parts.append(f"{goal['target_w']} W")
        if goal.get("next_w"):
            parts.append(f"Next {goal['next_w']} W")
        return "  ·  ".join(parts)

    def readout(self):
        r, s = self.ride, self.sample
        goal = r.goal()
        control, alert = self.control_info(goal["target_w"])
        cue = None
        if r.mode in ("training", "ramp_test") and not r.paused and goal.get("next_w") and 1 <= goal["remaining"] <= 5:
            cue = IntervalCue(goal["remaining"], goal["next_w"])
        speed = s.get("speed_mps", r.speed) if "power_w" in s else None
        return Readout(active=r.active, power=s.get("power_w"), pulse=s.get("heart_rate_bpm"),
                       cadence=s.get("cadence_rpm"), speed=speed * 3.6 if speed is not None else None,
                       distance=r.distance / 1000, average=r.avg_power, heart_only=self.heart_only,
                       demo=self.demo, paused=r.paused, ramp=r.ramp is not None, detail=self.detail(goal), alert=alert, cue=cue,
                       progress=session_progress(r), control=control, follow=self.manual_watts is None,
                       estimated="speed_mps" not in s)
