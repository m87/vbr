import json
import os
from dataclasses import dataclass
from math import floor
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from PySide6.QtCore import QLockFile


ASSET = Path(__file__).with_name("assets") / "vbr-treningi.json"
ROLES = ("warmup", "work", "recovery", "cooldown")
DEFAULT_CUSTOM = ((180, 55), (120, 90), (60, 55), (120, 90), (120, 50))


def target(ftp, intensity, percent):
    scaled = floor(percent * intensity / 100 + 0.5)
    return scaled, floor(ftp * scaled / 100 + 0.5)


def integer(value, low, high):
    if type(value) not in (int, float) or not low <= value <= high or int(value) != value:
        raise ValueError(f"Enter a whole number from {low} to {high}.")
    return int(value)


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("A nonempty name or identifier is required.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("Invalid Unicode in workout text.") from None
    return value.strip()


@dataclass(frozen=True)
class Block:
    seconds: int
    percent: int
    role: str = ""

    def __post_init__(self):
        object.__setattr__(self, "seconds", integer(self.seconds, 15, 3600))
        object.__setattr__(self, "percent", integer(self.percent, 20, 180))
        if self.role not in ("", *ROLES):
            raise ValueError("Unknown block role.")


@dataclass(frozen=True)
class Plan:
    id: str
    name: str
    blocks: tuple[Block, ...]
    builtin: bool = False
    level: str = ""
    name_pl: str = ""

    def __post_init__(self):
        for key in ("id", "name"):
            object.__setattr__(self, key, text(getattr(self, key)))
        blocks = tuple(self.blocks)
        if not 1 <= len(blocks) <= 40 or not all(isinstance(b, Block) for b in blocks):
            raise ValueError("A workout needs 1 to 40 valid blocks.")
        object.__setattr__(self, "blocks", blocks)

    @property
    def duration(self):
        return sum(block.seconds for block in self.blocks)


def original(identifier, name, triples):
    return Plan(identifier, name, tuple(Block(*triple) for triple in triples), True)


ORIGINALS = (
    original("tempo", "Tempo", [(300, 55, "warmup"), (480, 80, "work"), (120, 55, "recovery"),
                                (480, 80, "work"), (180, 50, "cooldown")]),
    original("threshold", "Threshold", [(300, 55, "warmup"), (300, 95, "work"), (180, 55, "recovery"),
                                        (300, 95, "work"), (180, 50, "cooldown")]),
    original("short-intervals", "Short intervals", [(300, 55, "warmup"), (120, 115, "work"),
             (120, 55, "recovery"), (120, 115, "work"), (120, 55, "recovery"),
             (120, 115, "work"), (180, 50, "cooldown")]),
)


def decode(row, builtin):
    pairs, roles = row["blocks"], row["roles"]
    if not isinstance(pairs, list) or not isinstance(roles, list) or len(pairs) != len(roles):
        raise ValueError("Invalid workout blocks.")
    blocks = []
    for pair, role in zip(pairs, roles):
        if not isinstance(pair, list) or len(pair) != 2 or (builtin and role not in ROLES):
            raise ValueError("Invalid workout block.")
        blocks.append(Block(*pair, role))
    plan = Plan(row["id"], row["name"], tuple(blocks), builtin,
                row["level"] if builtin else "", row["name_pl"] if builtin else "")
    if builtin and (plan.level not in ("easy", "moderate", "hard") or not text(plan.name_pl)):
        raise ValueError("Invalid built-in workout.")
    if integer(row["duration_s"], 15, 144000) != plan.duration:
        raise ValueError("Workout duration does not match its blocks.")
    return plan


def encode(plan):
    return dict(id=plan.id, name=plan.name, duration_s=plan.duration,
                blocks=[[b.seconds, b.percent] for b in plan.blocks], roles=[b.role for b in plan.blocks])


class Library:
    def __init__(self, folder, custom=None):
        self.builtins = ORIGINALS
        self.mine = ()
        self.error = ""
        self._path = Path(folder) / "workouts.json"
        self._snapshot = None
        self._read(ASSET, True)
        try:
            self._snapshot = self._path.read_bytes()
        except FileNotFoundError:
            if not self.error:
                try:
                    pairs = DEFAULT_CUSTOM if custom is None else custom
                    blocks = tuple(Block(seconds, percent) for seconds, percent in pairs)
                    self._commit((Plan("custom", "Custom", blocks),))
                except (OSError, ValueError, TypeError):
                    self.error = "Could not migrate Custom."
        except OSError:
            self.error = "Could not read the workout library."
        else:
            self._read(self._path, False)

    def _read(self, path, builtin):
        try:
            data = json.loads(path.read_bytes() if builtin else self._snapshot)
            if type(data["schema_version"]) is not int or data["schema_version"] != 1 or not isinstance(data["workouts"], list):
                raise ValueError("Unsupported workout library.")
            for row in data["workouts"]:
                try:
                    plan = decode(row, builtin)
                    if self.get(plan.id) or self.suggest(plan.name) != plan.name:
                        raise ValueError("Duplicate workout.")
                    if builtin:
                        self.builtins += (plan,)
                    else:
                        self.mine += (plan,)
                except (TypeError, KeyError, ValueError):
                    self.error = "The workout library contains an invalid entry."
        except (OSError, TypeError, KeyError, ValueError, RecursionError):
            self.error = "Could not read the workout library."

    def get(self, plan_id):
        return next((p for p in self.builtins + self.mine if p.id == plan_id), None)

    def suggest(self, name, ignore_id=None):
        taken = {p.name.casefold() for p in self.builtins + self.mine if p.id != ignore_id}
        candidate = name
        number = 2
        while candidate.casefold() in taken:
            candidate = f"{name} ({number})"
            number += 1
        return candidate

    def _commit(self, plans):
        if self.error:
            raise ValueError(self.error)
        self._path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        lock = QLockFile(str(self._path) + ".lock")
        if not lock.tryLock(0):
            raise OSError("Workout library is busy.")
        try:
            try:
                current = self._path.read_bytes()
            except FileNotFoundError:
                current = None
            if current != self._snapshot:
                raise ValueError("Workouts changed on disk. Reopen the library.")
            data = dict(schema_version=1, workouts=[encode(p) for p in plans])
            raw = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
            output = NamedTemporaryFile(dir=self._path.parent, delete=False)
            try:
                with output:
                    output.write(raw)
                    output.flush()
                    os.fsync(output.fileno())
                if Path(output.name).read_bytes() != raw:
                    raise OSError("Could not verify the saved workout library.")
                os.replace(output.name, self._path)
            finally:
                Path(output.name).unlink(missing_ok=True)
            self._snapshot = raw
            self.mine = plans
        finally:
            lock.unlock()

    def save(self, name, blocks, plan_id=None):
        name = text(name)
        if self.suggest(name, plan_id) != name:
            raise ValueError("A workout with that name already exists.")
        if plan_id is not None and not any(p.id == plan_id for p in self.mine):
            raise ValueError("Choose a personal workout to edit.")
        if not isinstance(blocks, (tuple, list)):
            raise ValueError("A list of blocks is required.")
        plan = Plan(plan_id or uuid4().hex, name, tuple(blocks))
        plans = tuple(plan if p.id == plan.id else p for p in self.mine) if plan_id else self.mine + (plan,)
        self._commit(plans)
        return plan

    def delete(self, plan_id):
        if not any(p.id == plan_id for p in self.mine):
            raise ValueError("Choose a personal workout to delete.")
        self._commit(tuple(p for p in self.mine if p.id != plan_id))
