import asyncio
import struct
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "helpers"))
from ble import Radio
from ftms import Erg, uuid


class Trainer:
    def __init__(self):
        self.features = struct.pack("<II", 0x5086, 0xe00c)
        self.limits = struct.pack("<hhH", 0, 4000, 1)
        self.properties = ["write", "indicate"]
        self.services = self
        self.writes = asyncio.Queue()
        self.indicate = None

    def get_service(self, key):
        assert key == uuid("1826")
        return self

    def get_characteristic(self, key):
        return SimpleNamespace(properties=self.properties) if key == uuid("2ad9") else key

    async def read_gatt_char(self, key):
        return {uuid("2acc"): self.features, uuid("2ad8"): self.limits}[key]

    async def start_notify(self, point, callback):
        self.indicate = callback

    async def write_gatt_char(self, point, data, response):
        assert response
        self.writes.put_nowait(data)

    def ack(self, opcode, result=1):
        self.indicate(None, bytes((0x80, opcode, result)))


class Control(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = Trainer()
        self.events = Mock()
        self.erg = Erg(self.client, 7, self.events)
        self.erg.interval = 0.02
        self.erg.acknowledgement_timeout = 0.2
        self.radio = Radio()
        self.radio.erg = self.erg
        await self.erg.discover()
        self.events.assert_called_once_with("capabilities", role="trainer", seq=7, erg=True,
                                            min_w=0, max_w=4000, step_w=1)
        self.assertTrue(self.client.writes.empty())

    async def write(self, expected):
        self.assertEqual(await asyncio.wait_for(self.client.writes.get(), 0.5), expected)

    async def test_control(self):
        for role, seq in (("trainer", 6), ("hr", 7)):
            await self.radio.command(dict(cmd="target", role=role, seq=seq, watts=10))
        self.assertIsNone(self.erg.worker)
        self.erg.update(100)
        self.assertIsNone(self.erg.worker)
        self.erg.update(100, activate=True)
        await self.write(b"\x00")
        self.erg.update(200)
        self.client.ack(5)
        await asyncio.sleep(0)
        self.assertTrue(self.client.writes.empty())
        self.client.ack(0)
        await self.write(bytes.fromhex("05 c8 00"))
        self.client.ack(5)
        self.erg.update(250)
        self.erg.update(300)
        await self.write(bytes.fromhex("05 2c 01"))
        self.erg.request_release()
        self.erg.update(400)
        self.client.ack(5)
        await self.write(b"\x01")
        self.client.ack(1)
        await self.erg.close()
        self.assertIsNone(self.erg.confirmed)
        self.erg.update(400)
        self.assertTrue(self.client.writes.empty())
        self.erg.update(100, activate=True)
        await self.write(b"\x00")
        self.client.ack(0, 5)
        await self.erg.worker
        self.assertTrue(self.erg.blocked)

    async def test_expiry_and_denial(self):
        self.erg.heartbeat_timeout = 0.05
        self.erg.update(150, activate=True)
        await self.write(b"\x00")
        self.client.ack(0)
        await self.write(bytes.fromhex("05 96 00"))
        self.client.ack(5)
        await self.write(b"\x01")
        self.client.ack(1, 4)
        await self.erg.worker
        self.assertTrue(self.erg.uncertain)
        self.erg.update(170, activate=True)
        self.assertTrue(self.client.writes.empty())

    async def test_timeout(self):
        self.erg.update(200, activate=True)
        await self.write(b"\x00")
        await self.erg.worker
        self.client.ack(0)
        self.erg.update(200, activate=True)
        self.assertTrue(self.erg.uncertain)
        self.assertTrue(self.client.writes.empty())

    async def test_capability_gate(self):
        for attr, value in (("properties", ["write"]), ("features", bytes(8)), ("limits", bytes(6))):
            trainer = Trainer()
            setattr(trainer, attr, value)
            erg = Erg(trainer, 2, self.events)
            await erg.discover()
            self.assertIsNone(erg.point)
            erg.update(100, activate=True)
            await erg.worker
            self.assertTrue(trainer.writes.empty())

    async def test_outside_range(self):
        self.erg.update(4001, activate=True)
        await self.erg.worker
        self.assertTrue(self.client.writes.empty())
        self.assertTrue(self.erg.blocked)

    async def test_close_during_acquisition(self):
        self.erg.update(120, activate=True)
        await self.write(b"\x00")
        closing = asyncio.create_task(self.erg.close())
        await asyncio.sleep(0)
        self.client.ack(0)
        await self.write(b"\x01")
        self.client.ack(1)
        await closing
        self.assertTrue(self.client.writes.empty())
        self.assertTrue(self.erg.worker.done())


if __name__ == "__main__":
    unittest.main()
