import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "helpers"))
from ble import Radio, decode_cp, decode_ftms, decode_hr, uuid


class Measurements(unittest.TestCase):
    def test_examples(self):
        packet = bytes.fromhex("44 02 80 0C AF 00 F7 00 99")
        self.assertEqual(decode_ftms(packet), {"speed_mps": 3200 / 360, "cadence_rpm": 87.5, "power_w": 247, "heart_rate_bpm": 153})
        for end in range(len(packet)):
            self.assertEqual(decode_ftms(packet[:end]), {})

    def test_optional(self):
        self.assertEqual(decode_ftms(bytes.fromhex("41 00 00 00")), {"power_w": 0})
        self.assertEqual(decode_ftms(bytes.fromhex("05 00 01 00")), {"cadence_rpm": 0.5})
        self.assertEqual(decode_cp(bytes.fromhex("31 00") + bytes(13)), {"power_w": 0})
        self.assertEqual(decode_cp(bytes.fromhex("31 00") + bytes(12)), {})


    def test_hr(self):
        for packet, expected in (("00 55", 85), ("06 55", 85), ("04 55", None),
                                 ("00 00", None), ("1f 01 01 fe 00 20 03 10 03", 257)):
            self.assertEqual(decode_hr(bytes.fromhex(packet)), {"heart_rate_bpm": expected})
        for packet in ("", "01 11", "08 55 01", "10 55", "10 55 22", "00 55 ff", "04", "80 55"):
            self.assertEqual(decode_hr(bytes.fromhex(packet)), {})


class Recovery(unittest.IsolatedAsyncioTestCase):
    async def test_targeted_lookup(self):
        for address in ("selected", "other", None):
            with self.subTest(address=address), patch("ble.BleakScanner.find_device_by_address") as find, patch("ble.BleakClient") as client, patch("ble.emit"):
                device = SimpleNamespace(address=address) if address else None
                find.return_value = device
                client.side_effect = RuntimeError()
                await Radio().connect("selected", 2)
                find.assert_awaited_once_with("selected", timeout=6)
                if address == "selected":
                    self.assertIs(client.call_args.args[0], device)
                else:
                    client.assert_not_called()


    async def test_parallel_roles(self):
        radio = Radio()
        clients = {}
        closed = []
        scan_seen = asyncio.Event()

        class Scanner:
            def __init__(self, detection_callback):
                self.found = detection_callback

            async def __aenter__(self):
                for key, services in (("bike", ["1826"]), ("strap", ["180d"]), ("both", ["1818", "180d"])):
                    self.found(SimpleNamespace(address=key), SimpleNamespace(
                        local_name=key, service_uuids=[uuid(code) for code in services]))
                scan_seen.set()
                return self

            async def __aexit__(self, *args):
                pass

        class Client:
            def __init__(self, device, disconnected_callback, timeout):
                self.key = device.address
                self.timeout = timeout
                clients[self.key] = self
                self.notifications = {}
                self.services = SimpleNamespace(get_characteristic=lambda key: key)

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                closed.append(self.key)

            async def start_notify(self, char, callback):
                self.notifications[char] = callback

        with patch("ble.BleakScanner", Scanner), patch("ble.BleakClient", Client), patch("ble.emit") as events:
            await radio.command({"cmd": "scan"})
            await asyncio.wait_for(scan_seen.wait(), 1)
            roles = {args.kwargs["id"]: args.kwargs["roles"] for args in events.call_args_list}
            self.assertEqual(roles, {"bike": ["trainer"], "strap": ["hr"], "both": ["trainer", "hr"]})
            self.assertFalse(clients)
            await radio.command({"cmd": "connect", "id": "bike", "seq": 5})
            await radio.command({"cmd": "connect", "id": "strap", "role": "hr", "seq": 3})
            await asyncio.sleep(0)
            self.assertFalse(radio.scan_task.done())
            self.assertGreater(clients["strap"].timeout, 62)
            self.assertEqual(set(clients["strap"].notifications), {uuid("2a37")})
            notify = clients["strap"].notifications[uuid("2a37")]
            notify(None, bytes.fromhex("04 60"))
            events.assert_any_call("sample", role="hr", seq=3, source="HR", heart_rate_bpm=None)
            count = events.call_count
            notify(None, b"")
            self.assertEqual(events.call_count, count)
            await radio.command({"cmd": "disconnect", "role": "hr", "seq": 4})
            self.assertEqual(closed, ["strap"])
            self.assertFalse(radio.links["trainer"].done())
            clients["bike"].notifications[uuid("2a63")](None, bytes(4))
            events.assert_any_call("sample", role="trainer", seq=5, source="Cycling Power", power_w=0)
            await radio.close()
            self.assertTrue(radio.scan_task.done())
            self.assertFalse(radio.links)
            self.assertEqual(closed, ["strap", "bike"])


if __name__ == "__main__":
    unittest.main()
