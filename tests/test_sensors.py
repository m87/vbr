import time
import unittest

from vbr.sensors import Resistance, Sensors, trainer_power


class FakeRadio:
    def __init__(self, sink):
        self.emit = sink
        self.commands = []
        self.closed = False

    async def command(self, cmd):
        self.commands.append(cmd)
        if cmd["cmd"] == "scan":
            for role in ("trainer", "hr"):
                self.emit("device", id=role, roles=[role], name=role, capabilities=role)
            self.emit("scan_done")
        if cmd["cmd"] == "connect":
            self.emit("state", role=cmd["role"], seq=cmd["seq"], state="Connected", message="")
        if cmd["cmd"] == "crash":
            raise ValueError()

    async def close(self):
        self.closed = True


class WidgetSensors(unittest.TestCase):
    def setUp(self):
        self.now = 12
        self.radios = []

        def factory(emit):
            radio = FakeRadio(emit)
            self.radios.append(radio)
            return radio

        self.s = Sensors(factory, lambda: self.now)
        self.addCleanup(self.close)

    def close(self):
        self.s.stop()
        if self.s.worker:
            self.s.worker.join(1)
            self.assertFalse(self.s.worker.is_alive())
        self.assertTrue(all(radio.closed for radio in self.radios))

    def until(self, condition):
        until = time.monotonic() + 1
        while time.monotonic() < until:
            self.s.poll()
            if condition():
                return
            time.sleep(0.002)
        self.fail("Bluetooth event did not arrive")

    def connect(self):
        self.assertIsNone(self.s.worker)
        self.s.scan()
        self.until(lambda: not self.s.scanning)
        self.assertEqual(len(self.s.candidates("hr")), 1)
        self.assertFalse(any(link.id for link in self.s.links.values()))
        for role in self.s.links:
            self.s.select(role, role)
        self.until(lambda: all(link.state == "Connected" for link in self.s.links.values()))

    def event(self, kind, role, **data):
        self.radios[-1].emit(kind, role=role, seq=self.s.links[role].seq, **data)
        self.s.poll()

    def test_roles_and_expiry(self):
        self.connect()
        self.event("sample", "hr", source="HR", heart_rate_bpm=145)
        self.event("sample", "trainer", source="FTMS", power_w=0, heart_rate_bpm=130, speed_mps=7)
        self.now += 2
        self.event("sample", "trainer", source="Cycling Power", power_w=80)
        self.assertEqual(self.s.readings()["power_w"], 0)
        self.assertEqual(self.s.readings()["heart_rate_bpm"], 145)
        self.event("sample", "hr", source="HR", heart_rate_bpm=None)
        self.assertTrue(self.s.links["hr"].no_contact)
        self.assertEqual(self.s.readings()["heart_rate_bpm"], 130)
        self.now += 3
        self.assertEqual(self.s.readings()["power_w"], 80)
        self.assertNotIn("speed_mps", self.s.readings())
        self.event("sample", "hr", source="HR", heart_rate_bpm=101)
        self.s.disconnect_role("trainer")
        self.now += 9
        self.assertEqual(self.s.readings()["heart_rate_bpm"], 101)
        self.now += 1
        self.assertEqual(self.s.readings(), {})
        self.event("state", "hr", state="Disconnected", message="Lost")
        self.now += 2
        self.until(lambda: self.s.links["hr"].state == "Connected")
        self.assertFalse(self.s.links["trainer"].id)

    def test_direto_ratings_and_limits(self):
        for name in ("DIRETO XR", "Elite Direto XR-T", "direto xr t", "DIRETO XR-T 1234"):
            profile = trainer_power(name)
            self.assertEqual(profile.limit(20 / 3.6), 1100)
            self.assertEqual(profile.limit(30 / 3.6), 1700)
            self.assertEqual(profile.limit(40 / 3.6), 2300)
            self.assertEqual(profile.limit(60 / 3.6), 2300)
            self.assertEqual(profile.limit(10 / 3.6), 1100)
            self.assertEqual(profile.limit(None), 1100)
        for other in ("Elite Direto", "Direto X", "DIRETO XRS", "Trainer", ""):
            self.assertIsNone(trainer_power(other))
        control = Resistance(profile=trainer_power("DIRETO XR"))
        control.arm()
        self.assertFalse(control.enabled)
        control.capabilities(dict(erg=True, min_w=0, max_w=2000, step_w=5))
        control.arm()
        sample = dict(power_w=220, speed_mps=40 / 3.6)
        self.assertEqual(control.power_limit(sample, 4000), 2000)
        self.assertEqual(control.power_limit(sample, 250), 250)
        for second in range(205):
            command = control.update(sample, 2600, 4000, second)
            self.assertEqual(command["watts"], min(60 + 10 * second, 2000))
            control.feedback(dict(state="active", watts=command["watts"]))
        sample["speed_mps"] = 20 / 3.6
        self.assertEqual(control.update(sample, 2600, 4000, 205)["watts"], 1100)
        self.assertEqual(control.update(sample, 2600, 252, 206)["watts"], 250)

    def test_direto_profile_follows_trainer_selection(self):
        self.connect()
        self.s.devices["elite"] = dict(id="elite", name="DIRETO XR", roles=["trainer"])
        self.s.select("trainer", "elite")
        self.until(lambda: self.s.links["trainer"].state == "Connected")
        self.event("capabilities", "trainer", erg=True, min_w=0, max_w=4000, step_w=1)
        self.event("sample", "trainer", source="FTMS", speed_mps=40 / 3.6, power_w=110)
        self.assertEqual(self.s.resistance.power_limit(self.s.readings(), 4000), 2300)
        self.now += 4
        self.event("sample", "trainer", source="Cycling Power", power_w=110)
        self.now += 1
        self.assertEqual(self.s.resistance.power_limit(self.s.readings(), 4000), 1100)
        self.s.disconnect_role("hr")
        self.assertIsNotNone(self.s.resistance.profile)
        self.event("state", "trainer", state="Disconnected", message="Lost")
        self.now += 2
        self.until(lambda: self.s.links["trainer"].state == "Connected")
        self.assertIsNotNone(self.s.resistance.profile)
        self.assertFalse(self.s.resistance.available)
        self.s.select("trainer", "trainer")
        self.assertIsNone(self.s.resistance.profile)
        self.s.select("trainer", "elite")
        self.s.disconnect_role("trainer")
        self.assertIsNone(self.s.resistance.profile)

    def test_control_and_reconnect(self):
        self.connect()
        self.event("capabilities", "trainer", erg=True, min_w=0, max_w=4000, step_w=1)
        sample = {"power_w": 90}
        self.s.control_power(sample, 250, 150)
        self.assertEqual(self.s.resistance.state, "off")
        self.s.resistance.arm()
        self.s.control_power(sample, 250, 150)
        commands = self.radios[0].commands
        self.until(lambda: commands[-1]["cmd"] == "target")
        self.assertEqual(commands[-1]["watts"], 60)
        self.assertTrue(commands[-1]["activate"])
        self.event("control", "trainer", state="active", watts=60)
        self.s.release_control()
        self.until(lambda: commands[-1]["cmd"] == "release")
        self.event("control", "trainer", state="released", message="", watts=0)
        self.s.control_power(sample, 250, 150)
        self.assertFalse(self.s.resistance.enabled)
        self.s.worker.submit({"cmd": "crash"})
        self.until(lambda: self.s.worker is None)
        self.assertTrue(self.radios[0].closed)
        self.now += 2
        self.until(lambda: all(link.state == "Connected" for link in self.s.links.values()))
        self.assertEqual(len(self.radios), 2)
        self.assertFalse(self.s.resistance.enabled)
