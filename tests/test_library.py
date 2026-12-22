import json
import tempfile
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path
from unittest.mock import patch

from vbr.library import Block, Library, target


class LibraryTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.folder / "workouts.json"

    def test_migration_and_edits(self):
        library = Library(self.folder, [[17.0, 81.0]])
        custom, = library.mine
        self.assertEqual(custom.blocks, (Block(17, 81),))
        self.assertIs(type(custom.blocks[0].seconds), int)
        self.assertEqual(Library(self.folder).mine, (custom,))
        blocks = [Block(15, 20, "work"), Block(3600, 180, "cooldown")]
        saved = library.save(" Ride ", blocks)
        blocks.clear()
        renamed = library.save("Środowe tempo", saved.blocks, saved.id)
        self.assertEqual(renamed.duration, 3615)
        self.assertEqual(library.suggest(renamed.name, renamed.id), renamed.name)
        self.assertEqual(library.suggest("Środowe tempo"), "Środowe tempo (2)")
        copied = library.save("Copy", renamed.blocks)
        self.assertNotEqual(copied.id, renamed.id)
        for plan in (renamed, library.builtins[0]):
            with self.assertRaises(ValueError):
                library.save(plan.name.lower(), plan.blocks)
        with self.assertRaises(ValueError):
            library.delete("tempo")
        with self.assertRaises(ValueError):
            library.save("Edit", renamed.blocks, "tempo")
        library.delete(custom.id)
        self.assertEqual(Library(self.folder, [[17, 81]]).mine, (renamed, copied))
        self.assertIsNone(library.get(custom.id))

    def test_atomic_failure_and_concurrent_edit(self):
        library = Library(self.folder)
        previous = library.mine
        stale = Library(self.folder)
        with patch("vbr.library.os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                library.delete("custom")
        self.assertEqual(library.mine, previous)
        self.assertEqual(Library(self.folder).mine, previous)
        library.delete("custom")
        with self.assertRaises(ValueError):
            stale.delete("custom")
        self.assertEqual(Library(self.folder).mine, ())

    def test_migration_retry(self):
        with patch("vbr.library.os.replace", side_effect=OSError("disk full")):
            self.assertTrue(Library(self.folder).error)
        self.assertFalse(self.path.exists())
        self.assertEqual(Library(self.folder).mine[0].name, "Custom")

    def test_corrupt_file_and_invalid_record(self):
        library = Library(self.folder)
        data = json.loads(self.path.read_bytes())
        data["workouts"].insert(0, {"blocks": 4})
        for raw in (json.dumps(data).encode(), b"broken json", b'{"schema_version":2}', b'null'):
            self.path.write_bytes(raw)
            loaded = Library(self.folder)
            self.assertTrue(loaded.error)
            self.assertEqual(loaded.builtins, library.builtins)
            if raw.startswith(b'{"schema_version": 1'):
                self.assertEqual(loaded.mine, library.mine)
            with self.assertRaises(ValueError):
                loaded.save("New", [Block(30, 95, "work")])
            self.assertEqual(self.path.read_bytes(), raw)

    def test_temp_file_verification(self):
        library = Library(self.folder)
        previous = self.path.read_bytes()
        with patch.object(Path, "read_bytes", side_effect=[previous, b"truncated"]):
            with self.assertRaisesRegex(OSError, "verify"):
                library.delete("custom")
        self.assertEqual(self.path.read_bytes(), previous)
        self.assertEqual(Library(self.folder).mine, library.mine)

    def test_invalid_unicode_and_unrelated_files(self):
        library = Library(self.folder)
        previous = self.path.read_bytes()
        bad_name = "Ride" + chr(0xD800)
        with self.assertRaises(ValueError):
            library.save(bad_name, library.mine[0].blocks)
        self.assertEqual(self.path.read_bytes(), previous)
        (self.folder / "private-workout.json").write_bytes(previous)
        data = json.loads(previous)
        data["workouts"].insert(0, dict(data["workouts"][0], name=bad_name, id="invalid"))
        raw = json.dumps(data).encode()
        self.path.write_bytes(raw)
        loaded = Library(self.folder)
        self.assertTrue(loaded.error)
        self.assertEqual(loaded.mine, library.mine)
        self.assertEqual(self.path.read_bytes(), raw)

    def test_validation(self):
        library = Library(self.folder)
        for value in (True, "60", 14, 3601, 25.5, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                Block(value, 50)
        for value in (19, 181, False, 50.5):
            with self.assertRaises(ValueError):
                Block(30, value)
        with self.assertRaises(ValueError):
            Block(30, 95, "unknown")
        block = Block(30, 80, "work")
        for name, blocks in (("x", []), (" ", [block]), ("x", [block] * 41)):
            with self.assertRaises(ValueError):
                library.save(name, blocks)
        self.assertEqual(library.save("Forty", [block] * 40).duration, 1200)
        with self.assertRaises(FrozenInstanceError):
            block.percent = 110
        self.assertEqual(target(240, 95, 110), (105, 252))
