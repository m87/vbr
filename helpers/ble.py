import asyncio
import json
import os
import stat
import sys
from contextlib import suppress

if __package__:
    from .ftms import Erg
else:
    from ftms import Erg

from bleak import BleakClient, BleakScanner
from bleak.backends.client import get_platform_client_backend_type
from bleak.backends.scanner import get_platform_scanner_backend_type


def uuid(code):
    return f"0000{code}-0000-1000-8000-00805f9b34fb"


def decode_ftms(data):
    if len(data) < 2:
        return {}
    flags = int.from_bytes(data[:2], "little")
    offset = 2 if flags & 1 else 4
    result = {}
    if not flags & 1 and len(data) >= 4:
        result["speed_mps"] = int.from_bytes(data[2:4], "little") / 360
    for bit, size, field in (
        (1, 2, ""), (2, 2, "cadence_rpm"), (3, 2, ""), (4, 3, ""),
        (5, 2, ""), (6, 2, "power_w"), (7, 2, ""), (8, 5, ""),
        (9, 1, "heart_rate_bpm"), (10, 1, ""), (11, 2, ""), (12, 2, ""),
    ):
        if flags & (1 << bit):
            if field:
                value = int.from_bytes(data[offset:offset + size], "little", signed=bit == 6)
                result[field] = value / 2 if bit == 2 else value
            offset += size
    return result if offset <= len(data) else {}


def decode_cp(data):
    if len(data) < 4:
        return {}
    flags = int.from_bytes(data[:2], "little")
    size = 4 + sum(width for bit, width in ((0, 1), (2, 2), (4, 6), (5, 4), (6, 4),
                                            (7, 4), (8, 3), (9, 2), (10, 2), (11, 2))
                   if flags & (1 << bit))
    if len(data) < size:
        return {}
    return {"power_w": int.from_bytes(data[2:4], "little", signed=True)}


def decode_hr(data):
    if not data:
        return {}
    flags = data[0]
    width = 2 if flags & 1 else 1
    base = 1 + width + (2 if flags & 8 else 0)
    remaining = len(data) - base
    if flags & 0xe0 or remaining < 0:
        return {}
    if flags & 16:
        if remaining < 2 or remaining % 2:
            return {}
    elif remaining:
        return {}
    bpm = int.from_bytes(data[1:1 + width], "little")
    return {"heart_rate_bpm": None if flags & 6 == 4 or bpm == 0 else bpm}


CHANNELS = {
    "trainer": (("2ad2", "FTMS", decode_ftms), ("2a63", "Cycling Power", decode_cp)),
    "hr": (("2a37", "HR", decode_hr),),
}


def emit(kind, **fields):
    print(json.dumps({"type": kind, **fields}), flush=True)


class Radio:
    def __init__(self, sink=None):
        self.sink = sink
        self.devices = {}
        self.scan_task = None
        self.links = {}
        self.erg = None

    def emit(self, kind, **fields):
        (self.sink or emit)(kind, **fields)

    async def cancel(self, task):
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    async def scan(self):
        def found(device, adv):
            services = set(adv.service_uuids)
            caps = [name for code, name in (("1826", "FTMS"), ("1818", "Cycling Power"))
                    if uuid(code) in services]
            roles = ["trainer"] if caps else []
            if uuid("180d") in services:
                roles.append("hr")
                caps.append("Heart rate")
            if caps:
                self.devices[device.address] = device
                self.emit("device", id=device.address, name=adv.local_name or device.name or "Bluetooth device", roles=roles,
                     capabilities=" + ".join(caps))

        try:
            async with BleakScanner(detection_callback=found):
                await asyncio.sleep(6)
        except Exception:
            self.emit("error", message="Check Bluetooth and permissions. Scan again or try the demo.")
        self.emit("scan_done")

    async def connect(self, key, seq, role="trainer"):
        lost = asyncio.Event()
        device = self.devices.get(key)
        try:
            if device is None:
                device = await BleakScanner.find_device_by_address(key, timeout=6)
                if device is None or device.address != key:
                    self.emit("error", role=role, seq=seq, message="Could not find the selected device.")
                    return
            timeout = 75 if role == "hr" else 30
            async with asyncio.timeout(timeout + 35) as deadline, BleakClient(
                device, disconnected_callback=lambda _: lost.set(), timeout=timeout
            ) as client:
                active = []
                for code, source, decode in CHANNELS[role]:
                    char = client.services.get_characteristic(uuid(code))
                    if char:
                        def notify(_, data, parser=decode, label=source):
                            fields = parser(data)
                            if fields:
                                self.emit("sample", role=role, seq=seq, source=label, **fields)
                        try:
                            await client.start_notify(char, notify)
                            active.append(source)
                        except Exception:
                            continue
                if not active:
                    raise RuntimeError()
                deadline.reschedule(None)
                self.emit("state", role=role, seq=seq, state="Connected", message=" + ".join(active))
                erg = Erg(client, seq, self.emit) if role == "trainer" else None
                try:
                    if erg:
                        await erg.discover()
                        self.erg = erg
                    await lost.wait()
                finally:
                    if erg:
                        self.erg = None
                        await erg.close()
                self.emit("state", role=role, seq=seq, state="Disconnected", message="Connection lost. Reconnecting…")
        except Exception:
            self.emit("error", role=role, seq=seq, message="Check that the device is in range and available. Retry or try the demo.")
        finally:
            if self.devices.get(key) is device:
                self.devices.pop(key, None)

    async def command(self, cmd):
        action = cmd.get("cmd")
        role = cmd.get("role", "trainer")
        if action in ("target", "release"):
            if role == "trainer" and self.erg and cmd.get("seq") == self.erg.seq:
                if action == "target":
                    self.erg.update(cmd.get("watts"), cmd.get("activate") is True)
                else:
                    self.erg.request_release()
            return
        if action == "scan":
            await self.cancel(self.scan_task)
            self.scan_task = asyncio.create_task(self.scan())
        elif action in ("connect", "disconnect") and role in CHANNELS:
            await self.cancel(self.links.pop(role, None))
            if action == "connect":
                self.links[role] = asyncio.create_task(self.connect(cmd["id"], cmd["seq"], role))
            else:
                self.emit("state", role=role, seq=cmd["seq"], state="Disconnected", message="Device disconnected.")

    async def close(self):
        await asyncio.gather(*(self.cancel(task) for task in (self.scan_task, *self.links.values())))
        self.links.clear()


async def commands():
    if sys.platform == "win32":
        while line := await asyncio.to_thread(sys.stdin.buffer.readline):
            yield line
        return
    if stat.S_ISCHR(os.fstat(sys.stdin.fileno()).st_mode) and not sys.stdin.isatty():
        return
    reader = asyncio.StreamReader()
    transport, _ = await asyncio.get_running_loop().connect_read_pipe(
        lambda: asyncio.StreamReaderProtocol(reader), sys.stdin.buffer)
    try:
        async for line in reader:
            yield line
    finally:
        transport.close()


async def main():
    get_platform_client_backend_type()
    get_platform_scanner_backend_type()
    radio = Radio()
    try:
        async for line in commands():
            try:
                cmd = json.loads(line)
            except ValueError:
                continue
            if not isinstance(cmd, dict):
                continue
            if cmd.get("cmd") == "stop":
                break
            await radio.command(cmd)
    finally:
        await radio.close()


if __name__ == "__main__":
    asyncio.run(main())
