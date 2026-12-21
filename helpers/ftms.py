import asyncio
import struct
from time import monotonic


def uuid(code):
    return f"0000{code}-0000-1000-8000-00805f9b34fb"


class Erg:
    acknowledgement_timeout = 2.0
    interval = 0.8
    heartbeat_timeout = 5.0

    def __init__(self, client, seq, emit):
        self.client = client
        self.seq = seq
        self.emit = emit
        self.point = None
        self.minimum = self.maximum = self.step = 0
        self.owned = False
        self.blocked = True
        self.uncertain = False
        self.release_pending = False
        self.failure = ""
        self.target = self.confirmed = None
        self.last_write = self.heartbeat = 0.0
        self.response = None
        self.wake = asyncio.Event()
        self.worker = None

    async def discover(self):
        try:
            async with asyncio.timeout(4):
                service = self.client.services.get_service(uuid("1826"))
                point = service.get_characteristic(uuid("2ad9"))
                if not {"write", "indicate"}.issubset(point.properties):
                    raise ValueError()
                feature = await self.client.read_gatt_char(service.get_characteristic(uuid("2acc")))
                _, settings = struct.unpack("<II", feature)
                if not settings & (1 << 3):
                    raise ValueError()
                limits = await self.client.read_gatt_char(service.get_characteristic(uuid("2ad8")))
                minimum, maximum, step = struct.unpack("<hhH", limits)
                if minimum > maximum or maximum <= 0 or step == 0:
                    raise ValueError()
                await self.client.start_notify(point, self.indication)
                self.point = point
                self.minimum, self.maximum, self.step = minimum, maximum, step
        except Exception:
            pass
        self.emit("capabilities", role="trainer", seq=self.seq, erg=self.point is not None,
                  min_w=self.minimum, max_w=self.maximum, step_w=self.step)

    def state(self, name, message):
        self.emit("control", role="trainer", seq=self.seq, state=name,
                  watts=self.confirmed or 0, message=message, reconnect=self.uncertain)

    def indication(self, _, data):
        if self.response is None or len(data) != 3:
            return
        opcode, future = self.response
        if data[0] == 0x80 and data[1] == opcode and not future.done():
            future.set_result(data[2])

    async def procedure(self, data):
        future = asyncio.get_running_loop().create_future()
        self.response = (data[0], future)
        try:
            async with asyncio.timeout(self.acknowledgement_timeout):
                await self.client.write_gatt_char(self.point, data, response=True)
                result = await future
        except Exception:
            self.uncertain = True
            raise RuntimeError("Unconfirmed procedure. Reconnect the trainer to use ERG again.") from None
        finally:
            self.response = None
        if result != 1:
            raise RuntimeError(f"Trainer rejected procedure 0x{data[0]:02x} (result {result}).")

    def release(self):
        self.blocked = True
        self.target = None
        self.release_pending = True
        self.wake.set()

    def update(self, watts, activate=False):
        if self.expired():
            self.failure = "ERG heartbeat lost. Activate ERG again to resume."
            self.release()
        if self.uncertain or self.release_pending or (self.blocked and not activate):
            return
        if self.point is None or type(watts) is not int or watts < max(0, self.minimum) or watts > self.maximum:
            self.release()
            self.failure = "ERG unavailable or requested power outside the supported range."
        else:
            self.failure = ""
            self.blocked = False
            self.heartbeat = monotonic()
            self.target = self.minimum + ((watts - self.minimum) // self.step) * self.step
            if self.target < 0:
                self.target += self.step
            self.wake.set()
        if self.worker is None or self.worker.done():
            self.worker = asyncio.create_task(self.run())

    def expired(self):
        return self.target is not None and monotonic() - self.heartbeat >= self.heartbeat_timeout

    async def reset(self):
        if self.uncertain:
            return
        had_control = self.owned
        if had_control:
            try:
                await self.procedure(b"\x01")
            except RuntimeError as error:
                self.uncertain = True
                self.state("error", str(error))
                return
        self.owned = False
        self.confirmed = None
        if had_control or not self.failure:
            self.state("released", self.failure or "ERG released.")

    async def run(self):
        try:
            while self.target is not None and not self.expired():
                self.wake.clear()
                if not self.owned:
                    await self.procedure(b"\x00")
                    self.owned = True
                    continue
                now = monotonic()
                delay = self.heartbeat + self.heartbeat_timeout - now
                if self.target != self.confirmed:
                    due = self.last_write + self.interval - now
                    if due <= 0:
                        watts = self.target
                        await self.procedure(struct.pack("<Bh", 5, watts))
                        self.confirmed = watts
                        self.last_write = monotonic()
                        if not self.release_pending and not self.expired():
                            self.state("active", "Target power confirmed.")
                        continue
                    delay = min(delay, due)
                try:
                    await asyncio.wait_for(self.wake.wait(), max(0, delay))
                except TimeoutError:
                    pass
        except RuntimeError as error:
            self.failure = str(error)
        finally:
            if self.expired():
                self.failure = "ERG heartbeat lost. Activate ERG again to resume."
            if self.failure:
                self.state("error", self.failure)
            self.release()
            await self.reset()
            self.release_pending = False

    def request_release(self):
        if self.uncertain:
            self.state("error", "Unable to confirm release. Reconnect the trainer.")
            return
        self.failure = ""
        self.release()
        if self.worker is None or self.worker.done():
            self.worker = asyncio.create_task(self.run())

    async def close(self):
        if self.worker is not None and not self.worker.done():
            self.release()
            await self.worker
