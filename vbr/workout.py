from math import ceil
from random import Random, SystemRandom

from vbr.library import ORIGINALS, Plan, target
from . import ramp

FTP_WARMUP = ramp.WARMUP_SECONDS
FTP_EFFORT = 20 * 60


def plans(mode):
    if mode == "freeride":
        return ["Smooth hills", "Rolling walk", "Surges"]
    return []


def intervals(plan):
    return [[b.seconds, b.percent] for b in ORIGINALS[plan].blocks] if 0 <= plan < 3 else []


class Workout:
    def __init__(self, mode, ftp, plan, intensity, custom=None, seed=None, ramp_limit=None):
        self.mode = mode
        self.ftp = max(1, ftp)
        self.plan = min(max(plan, 0), 2) if mode == "freeride" else plan
        self.selected = None
        self.intensity = min(120, max(50, intensity))
        self.seed = SystemRandom().getrandbits(64) if seed is None else seed
        self.rng = Random(self.seed)
        self.walk = [self.rng.randint(55, 85)]
        if mode == "training":
            if isinstance(plan, Plan):
                self.selected = plan
            elif isinstance(plan, int) and 0 <= plan < len(ORIGINALS):
                self.selected = ORIGINALS[plan]
            else:
                raise ValueError("Choose a workout.")
        self.blocks = self.selected.blocks if self.selected else ()
        if mode == "ramp_test":
            self.duration = ramp.duration(ramp_limit) if ramp_limit is not None else 0
        elif mode == "ftp_test":
            self.duration = FTP_WARMUP + FTP_EFFORT
        else:
            self.duration = sum(b.seconds for b in self.blocks)

    def _result(self, label, base=0, elapsed=0, length=0):
        percent, watts = target(self.ftp, self.intensity, base)
        return dict(label=label, percent=percent, target_w=watts, role="", block=0,
                    count=len(self.blocks), next_w=0, remaining=ceil(length - elapsed),
                    progress=elapsed / length if length else 0.0)

    def _at(self, index, low, high):
        return Random(f"{self.seed}/{index}").randint(low, high)

    def _free(self, active):
        label = plans("freeride")[self.plan]
        if self.plan == 0:
            hill = int(active // 60)
            t = active % 60 / 60
            a, b = (self._at(i, 45, 105) for i in (hill, hill + 1))
            return self._result(label, a + (b - a) * t * t * (3 - 2 * t))
        if self.plan == 1:
            step = int(active // 12)
            while len(self.walk) <= step:
                self.walk.append(max(45, min(105, self.walk[-1] + self.rng.randint(-8, 8))))
            return self._result(label, self.walk[step])
        cycle, elapsed = divmod(active, 90)
        if elapsed < 30:
            return self._result("Surge", self._at(int(cycle), 95, 115), elapsed, 30)
        return self._result("Recovery", self._at(int(cycle), 45, 60), elapsed - 30, 60)

    def info(self, active, grade):
        if self.mode == "open":
            return self._result("Open ride")
        if self.mode == "freeride":
            return self._free(active)
        if self.mode == "gpx":
            return self._result("Course grade", min(120, max(30, 65 + 500 * grade)))
        if self.mode == "ramp_test" and (not self.duration or active < self.duration):
            if active < FTP_WARMUP:
                goal = self._result("Warm-up", 0, active, FTP_WARMUP)
                end = FTP_WARMUP
            else:
                index, offset = divmod(active - FTP_WARMUP, ramp.STEP_SECONDS)
                goal = self._result(f"Step {int(index) + 1}", 0, offset, ramp.STEP_SECONDS)
                end = FTP_WARMUP + (int(index) + 1) * ramp.STEP_SECONDS
            following = ramp.target_at(end) if not self.duration or end < self.duration else 0
            return goal | dict(target_w=ramp.target_at(active), next_w=following)
        if self.mode == "ftp_test":
            if active < FTP_WARMUP:
                return self._result("Warm-up", 0, active, FTP_WARMUP)
            if active < self.duration:
                return self._result("Self-paced effort", 0, active - FTP_WARMUP, FTP_EFFORT)
        for i, block in enumerate(self.blocks):
            if active < block.seconds:
                labels = {"warmup": "Warm-up", "work": "Work", "recovery": "Recovery", "cooldown": "Cooldown"}
                label = labels.get(block.role, f"Block {i + 1}")
                following = self.blocks[i + 1].percent if i + 1 < len(self.blocks) else 0
                return self._result(label, block.percent, active, block.seconds) | dict(
                    role=block.role, block=i + 1, next_w=target(self.ftp, self.intensity, following)[1])
            active -= block.seconds
        return self._result("Complete") | {"progress": 1.0}
