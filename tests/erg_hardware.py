import asyncio
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "helpers"))
from bleak import BleakClient, BleakScanner
from ble import decode_ftms, decode_cp
from ftms import Erg, uuid


def in_use():
    return "DIRETO XR" in subprocess.check_output(
        ["bluetoothctl", "devices", "Connected"], text=True, timeout=5
    )


async def probe():
    if in_use():
        raise SystemExit("Another connection is active. No write.")
    found = {}

    def detect(device, adv):
        if (adv.local_name or device.name) == "DIRETO XR" and uuid("1826") in adv.service_uuids:
            found[device.address] = device

    async with BleakScanner(detection_callback=detect):
        await asyncio.sleep(6)
    if len(found) != 1 or in_use():
        raise SystemExit("Expected one available DIRETO XR. No write.")
    readings = []

    def sensor(_, data):
        values = decode_ftms(data) if _.uuid == uuid("2ad2") else decode_cp(data)
        if "power_w" in values:
            readings.append((time.monotonic(), values["power_w"], values.get("cadence_rpm", 0)))

    events = []

    def event(kind, **data):
        if kind == "control":
            events.append(data["state"])
            print(data["state"], data["watts"], data["message"], flush=True)
            if data["state"] == "active":
                erg.request_release()

    async with BleakClient(next(iter(found.values())), timeout=30) as client:
        for code in ("2ad2", "2a63"):
            await client.start_notify(uuid(code), sensor)
        erg = Erg(client, 1, event)
        await erg.discover()
        await asyncio.sleep(3)
        if erg.point is None or (erg.minimum, erg.maximum, erg.step) != (0, 4000, 1):
            raise SystemExit("Unsupported target power range. No write.")
        if len(readings) < 3 or time.monotonic()-readings[-1][0]>1.8 or any(w or rpm for _,w,rpm in readings):
            raise SystemExit("No confirmed standstill. No write.")
        print("DIRETO XR at rest. Requesting 50 W and immediate reset.", flush=True)
        try:
            erg.update(50, activate=True)
            await erg.worker
        finally:
            await erg.close()
        if events != ["active", "released"]:
            raise SystemExit("Could not confirm both the target and reset.")
    print("Disconnected after confirmed reset.")


if __name__ == "__main__":
    if sys.argv[1:] != ["--confirm-50w-and-reset"]:
        raise SystemExit("Explicit authorization and an idle, unoccupied Direto XR-T are required.")
    asyncio.run(probe())
