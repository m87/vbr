import asyncio
import re
from dataclasses import dataclass, field
from queue import Empty, SimpleQueue
from threading import Thread
from time import monotonic

from helpers.ble import Radio


class BluetoothThread(Thread):
    def __init__(self, factory, clock):
        super().__init__(name="Bluetooth")
        self.factory = factory
        self.clock = clock
        self.commands = SimpleQueue()
        self.control_epoch = 0
        self.events = SimpleQueue()

    def emit(self, kind, **fields):
        self.events.put((self.clock(), {"type": kind, **fields}))

    def submit(self, command):
        if command["cmd"] in ("release", "stop") or (
            command["cmd"] in ("connect", "disconnect") and command.get("role") == "trainer"
        ):
            self.control_epoch += 1
        self.commands.put((self.clock(), self.control_epoch, command))

    async def serve(self):
        radio = self.factory(self.emit)
        try:
            while True:
                try:
                    sent, epoch, command = self.commands.get_nowait()
                except Empty:
                    await asyncio.sleep(0.02)
                    continue
                if command["cmd"] == "stop":
                    return
                if command["cmd"] == "target" and (epoch != self.control_epoch or self.clock() - sent >= 4.5):
                    continue
                await radio.command(command)
        finally:
            await radio.close()

    def run(self):
        try:
            asyncio.run(self.serve())
        except Exception:
            self.emit("error", message="Bluetooth stopped unexpectedly.")
        finally:
            self.emit("ended")


@dataclass
class Link:
    id: str = ""
    seq: int = 0
    state: str = "Disconnected"
    no_contact: bool = False
    retry_after: float = 0
    samples: dict = field(default_factory=dict)

    def reset(self, device_id=""):
        self.id = device_id
        self.seq += 1
        self.state = "Connecting…" if device_id else "Disconnected"
        self.no_contact = False
        self.samples.clear()

    def update(self, event, now, role):
        source = event["source"]
        if role == "hr":
            if source != "HR":
                return
            fields = ("heart_rate_bpm",)
        else:
            if source not in ("FTMS", "Cycling Power"):
                return
            fields = ("speed_mps", "power_w", "heart_rate_bpm", "cadence_rpm")
        for key in fields:
            if key not in event:
                continue
            value = event[key]
            missing = value is None or (key == "heart_rate_bpm" and value <= 0)
            if role == "hr":
                self.no_contact = missing
            if missing:
                self.samples.pop((source, key), None)
            else:
                self.samples[source, key] = (value, now)
                if key == "power_w":
                    self.retry_after = now + 5


@dataclass(frozen=True)
class TrainerPower:
    watts_at_20: int
    watts_at_40: int

    def limit(self, speed_mps):
        kmh = min(40, max(20, speed_mps * 3.6)) if speed_mps is not None else 20
        return int(self.watts_at_20 + (self.watts_at_40 - self.watts_at_20) * (kmh - 20) / 20)


def trainer_power(name):
    if re.fullmatch(r"(?:ELITE[\s_-]+)?DIRETO[\s_-]*XR(?:[\s_-]*T)?(?:[\s_-]+[0-9]+)?",
                    name.strip(), re.IGNORECASE):
        return TrainerPower(1100, 2300)


@dataclass
class Resistance:
    profile: TrainerPower | None = None
    available: bool = False
    minimum: int = 0
    maximum: int = 0
    step: int = 1
    enabled: bool = False
    state: str = "off"
    warning: str = ""
    confirmed: int = 0
    requested: int = 0
    last_send: float = 0
    slow_since: float | None = None

    def capabilities(self, event):
        self.minimum = max(0, event["min_w"])
        self.maximum = event["max_w"]
        self.step = max(1, event["step_w"])
        self.available = event["erg"] and self.minimum <= 60 <= self.maximum
        if not self.available:
            self.enabled = False

    def arm(self):
        if self.available and self.state == "off":
            self.enabled = True
            self.warning = ""

    def lost(self):
        if self.state != "off":
            self.warning = "ERG reset unconfirmed. Check the trainer before riding."
        self.enabled = self.available = False
        self.state = "off"
        self.slow_since = None

    def feedback(self, event):
        state = event["state"]
        if state == "active":
            if self.state in ("starting", "active"):
                self.confirmed = event["watts"]
                self.state = "active"
        else:
            if state == "error" or self.state not in ("releasing", "off"):
                self.warning = event["message"]
            if event.get("reconnect"):
                self.available = False
            self.enabled = False
            self.state = "off"
            self.requested = self.confirmed = 0

    def release(self):
        self.enabled = False
        self.slow_since = None
        if self.state in ("starting", "active"):
            self.state = "releasing"
            return {"cmd": "release"}

    @property
    def trainer_maximum(self):
        return min(self.maximum, self.profile.watts_at_40) if self.profile else self.maximum

    def power_limit(self, sample, ceiling):
        limit = min(ceiling, self.maximum)
        if self.profile:
            limit = min(limit, self.profile.limit(sample.get("speed_mps")))
        return limit

    def round_down(self, watts):
        return self.minimum + int((watts - self.minimum) // self.step) * self.step

    def update(self, sample, watts, ceiling, now):
        if not self.enabled or not self.available or self.state == "releasing":
            return
        ceiling = self.power_limit(sample, ceiling)
        if "power_w" not in sample or watts <= 0 or ceiling < self.minimum:
            return self.release()
        if sample["power_w"] <= 0 or sample.get("cadence_rpm", 35) < 35:
            if self.slow_since is None:
                self.slow_since = now
            if self.state != "off" and now - self.slow_since >= 1.5:
                self.warning = "ERG off. Re-enable after you start pedaling."
                return self.release()
            return
        self.slow_since = None
        initial = self.state == "off"
        if not initial and now - self.last_send >= 4.5:
            self.warning = "ERG off after a delayed update."
            return self.release()
        if not initial and now - self.last_send < 1:
            return
        ramp = 60 if initial else self.requested + max(10, self.step)
        goal = min(max(self.minimum, watts), ceiling, ramp)
        self.requested = self.round_down(goal)
        if self.requested <= 0:
            self.warning = "ERG off. This power range is unsupported."
            return self.release()
        self.last_send = now
        if initial:
            self.state = "starting"
        return {"cmd": "target", "watts": self.requested, "activate": initial}

    def description(self):
        if self.state == "releasing":
            return "Releasing ERG…"
        if not self.enabled:
            return "ERG off" if self.available else "Manual resistance"
        if self.state == "active":
            return f"ERG  {self.confirmed} W"
        return "Requesting ERG…" if self.state == "starting" else "ERG ready · Pedal to start"


class Sensors:
    def __init__(self, radio_factory=Radio, clock=monotonic):
        self.clock = clock
        self.factory = radio_factory
        self.worker = None
        self.links = {role: Link() for role in ("trainer", "hr")}
        self.devices = {}
        self.scanning = False
        self.message = ""
        self.resistance = Resistance()
        self.closed = False

    def _send(self, **cmd):
        if self.closed:
            return
        if self.worker is None:
            self.worker = BluetoothThread(self.factory, self.clock)
            self.worker.start()
        self.worker.submit(cmd)

    def scan(self):
        if not self.scanning and not self.closed:
            selected = {link.id for link in self.links.values()}
            self.devices = {k: v for k, v in self.devices.items() if k in selected}
            self.scanning = True
            self.message = ""
            self._send(cmd="scan")

    def candidates(self, role):
        other = self.links["hr" if role == "trainer" else "trainer"]
        return [dev for dev in self.devices.values() if role in dev["roles"] and dev["id"] != other.id]

    def select(self, role, id):
        if self.closed or not id or role not in self.links:
            return
        if any(link.id == id for key, link in self.links.items() if key != role):
            return
        link = self.links[role]
        if role == "trainer":
            self.release_control()
            if link.id == id:
                self.resistance.lost()
            else:
                name = self.devices.get(id, {}).get("name", "")
                self.resistance = Resistance(profile=trainer_power(name))
        link.reset(id)
        link.retry_after = self.clock() + 15
        self.message = ""
        self._send(cmd="connect", role=role, id=id, seq=link.seq)

    def disconnect_role(self, role):
        link = self.links[role]
        if link.id:
            if role == "trainer":
                self.release_control()
                self.resistance = Resistance()
            link.reset()
            self._send(cmd="disconnect", role=role, seq=link.seq)

    def disconnect_all(self):
        for role in self.links:
            self.disconnect_role(role)

    def _control(self, command):
        if command:
            self._send(role="trainer", seq=self.links["trainer"].seq, **command)

    def release_control(self):
        self._control(self.resistance.release())

    def control_power(self, sample, watts, ceiling):
        self._control(self.resistance.update(sample, watts, ceiling, self.clock()))

    def _accept(self, now, event):
        kind = event["type"]
        if kind == "device":
            self.devices[event["id"]] = event
        elif kind == "scan_done":
            self.scanning = False
        elif kind == "ended":
            self.worker = None
            self.scanning = False
            self.resistance.lost()
            for link in self.links.values():
                link.reset(link.id)
                if link.id:
                    link.state = "Connection failed"
                    link.retry_after = now + 2
        elif "seq" not in event:
            self.message = event.get("message", "")
        else:
            role = event["role"]
            link = self.links[role]
            if link.seq != event["seq"] or not link.id:
                return
            if kind == "sample":
                link.update(event, now, role)
            elif kind == "control":
                self.resistance.feedback(event)
            elif kind == "capabilities":
                self.resistance.capabilities(event)
            elif kind in ("state", "error"):
                link.state = event.get("state", "Connection failed")
                if link.state == "Connected" and role == "trainer" and not link.samples:
                    link.retry_after = max(link.retry_after, now + 5)
                if link.state in ("Disconnected", "Connection failed"):
                    link.samples.clear()
                    link.no_contact = False
                    self.message = event["message"]
                    if role == "trainer":
                        self.resistance.lost()
                    link.retry_after = now + (2 if kind == "state" else 15)

    def poll(self):
        if self.closed:
            return
        while self.worker is not None:
            try:
                when, event = self.worker.events.get_nowait()
            except Empty:
                break
            self._accept(when, event)
        now = self.clock()
        for role, link in self.links.items():
            if not link.id or link.retry_after > now or link.state == "Connecting…":
                continue
            if role == "hr" and link.state == "Connected":
                continue
            self.select(role, link.id)

    def readings(self):
        now = self.clock()
        result = {}
        for role, sources, expiry in (("hr", ("HR",), 10), ("trainer", ("FTMS", "Cycling Power"), 5)):
            link = self.links[role]
            for source in sources:
                for (origin, key), (value, at) in link.samples.items():
                    if origin == source and key not in result and now - at < expiry:
                        result[key] = value
                        result[key.rsplit("_", 1)[0] + "_source"] = source
        return result

    def _stop_radio(self):
        self.release_control()
        for link in self.links.values():
            link.reset()
        self.resistance.lost()
        self.resistance.profile = None
        self.scanning = False
        if self.worker:
            self.worker.submit({"cmd": "stop"})
        self.devices.clear()
        self.message = ""

    def leave_devices(self):
        self._stop_radio()
        self.worker = None

    def stop(self):
        if not self.closed:
            self._stop_radio()
            self.closed = True
