from time import monotonic, sleep

from PySide6.QtWidgets import QApplication

from .app import Controller
from .preferences import Settings
from .ride import Ride
from .sensors import Sensors


class TestRadio:
    def __init__(self, emit):
        self.emit = emit

    async def command(self, cmd):
        if cmd["cmd"] == "scan":
            for role, name in (("trainer", "Test trainer"), ("hr", "Test strap")):
                self.emit("device", id=role, roles=[role], name=name, capabilities=role)
            self.emit("scan_done")
        if cmd["cmd"] == "connect":
            role = cmd["role"]
            link = dict(role=role, seq=cmd["seq"])
            self.emit("state", **link, state="Connected", message="")
            if role == "trainer":
                self.emit("sample", **link, source="FTMS", power_w=214, cadence_rpm=92, speed_mps=8.5)
            else:
                self.emit("sample", **link, source="HR", heart_rate_bpm=135)

    async def close(self):
        pass


def wait_for(controller, ready):
    deadline = monotonic() + 5
    while not ready():
        if monotonic() > deadline:
            raise TimeoutError("The offline widget check timed out.")
        QApplication.processEvents()
        controller.tick()
        sleep(0.01)


def run(folder):
    folder.mkdir(exist_ok=True, parents=True)
    if any(folder.iterdir()):
        raise ValueError("Choose an empty output folder.")
    (folder / "version.txt").write_text(QApplication.applicationVersion(), encoding="ascii")
    now = 0
    controller = Controller(Settings(folder), Sensors(TestRadio), lambda: now)
    try:
        controller.home()
        setup = controller.setup
        bundled = setup.library.builtins[3:]
        if sorted(p.duration for p in bundled) != sorted([1200, 1800, 2400, 3600] * 3):
            raise RuntimeError("The bundled workouts are missing.")
        for plan in bundled:
            ride = Ride("training", plan=plan)
            if ride.duration != plan.duration or ride.goal()["target_w"] <= 0:
                raise RuntimeError("A bundled workout did not start.")
        setup.devices.scan.click()
        wait_for(controller, lambda: not controller.sensors.scanning)
        for device in setup.devices.devices.values():
            device.action.click()
        wait_for(controller, lambda: setup.start.isEnabled() and "heart_rate_bpm" in controller.sensors.readings())
        setup.start.click()
        now = 1.1
        controller.tick()
        overlay = controller.overlay
        if not overlay.isVisible() or overlay.value.power != 214 or overlay.value.pulse != 135:
            raise RuntimeError("The widget did not show the simulated devices.")
        if not overlay.grab().save(str(folder / "widget.png")):
            raise RuntimeError("Could not save the test capture.")
        overlay.pause_button.click()
        sleep(0.05)
        overlay.pause_button.click()
        now += 1.1
        controller.tick()
        controller.finish()
        if error := controller.session.log.save_fit(folder / "test.fit"):
            raise RuntimeError(error)
    finally:
        controller.shutdown()
    return 0
