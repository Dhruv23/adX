"""What the pack builders of Phases 14-19 share: the recipe types, the writers, the
checks run before anything is written, loudness calibration, and a small song builder
for templates and demos.

A pack builder (tools/packs/build_<pack>.py) is a module of tables - Preset, Rack,
Chain, Sampled, Pattern and Song values - handed to `Pack.build()`. Like build_core.py,
the tables are the pack's source and the files under engine/preset/packs/<pack>/ are
their output, committed so the browser and a reader need no build step.

Every parameter name and value, every slot's effect type, every rack layer's preset and
every macro target is checked against the engine's own type catalogue before a file is
written, so a typo fails the build instead of turning into a silent ADX1004 in the app.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from adx.engine_bridge import Project

import numpy as np

REPO = Path(__file__).resolve().parents[2]
PACKS = REPO / "engine" / "preset" / "packs"
sys.path.insert(0, str(REPO / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

BAR = 3840 * 4  # ticks in a 4/4 bar
STEP = 960  # a sixteenth
KEY_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# --- recipes ------------------------------------------------------------------------------


@dataclass
class Preset:
    """One instrument (or effect) with its parameters."""

    name: str
    type: str
    category: str
    tags: str
    params: dict[str, float] = field(default_factory=dict)
    folder: str = ""
    root: str = ""
    tempo: int = 0
    fallback: str = ""  # pack/name
    mix: float | None = None
    zones: list[str] = field(default_factory=list)
    note: str = ""


@dataclass
class Layer:
    name: str
    preset: str = ""  # pack/name
    type: str = ""
    keys: str = "0..127"
    gain: float = 0.0
    pan: float = 0.0
    pitch: float = 0.0  # cents
    velocity: str = ""
    params: dict[str, float] = field(default_factory=dict)
    slots: list[str] = field(default_factory=list)


@dataclass
class Rack:
    name: str
    category: str
    tags: str
    layers: list[Layer] = field(default_factory=list)
    chain: list[str] = field(default_factory=list)
    sends: dict[str, tuple[float, list[str]]] = field(default_factory=dict)
    macros: dict[str, list[str]] = field(default_factory=dict)
    fallback: str = ""
    tempo: int = 0
    root: str = ""
    folder: str = ""
    note: str = ""


@dataclass
class Chain:
    """An effect-only rack: a bus, master or vocal chain."""

    name: str
    category: str
    slots: list[str]
    tags: str = "chain"
    sends: dict[str, tuple[float, list[str]]] = field(default_factory=dict)
    macros: dict[str, list[str]] = field(default_factory=dict)
    note: str = ""


@dataclass
class Sampled:
    """A sampler preset imported from a library's SFZ, with a synthesized fallback."""

    name: str
    category: str
    tags: str
    library: str  # fetch_libraries id
    sfz: str  # path inside the library
    fallback: str  # pack/name
    extra: dict[str, float] = field(default_factory=dict)
    folder: str = ""
    root: str = ""
    gm_key: int = 0  # move the modal key here (a drum on its GM key)
    note: str = ""


@dataclass
class Pattern:
    """A pattern fragment on a kit's General MIDI keys (16 steps a bar)."""

    name: str
    tempo: int
    bars: int
    rows: dict[int, str]
    note: str = ""


# --- notes ---------------------------------------------------------------------------------

Note = tuple[int, int, int, int]  # start ticks, length ticks, key, velocity


def note_name(key: int) -> str:
    return f"{KEY_NAMES[key % 12]}{key // 12 - 1}"


def midi(name: str) -> int:
    m = re.fullmatch(r"([A-G])([#b]?)(-?\d+)", name)
    if m is None:
        raise ValueError(name)
    base = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}[m.group(1)]
    base += {"#": 1, "b": -1, "": 0}[m.group(2)]
    return base + (int(m.group(3)) + 1) * 12


def drums(rows: dict[int, str], bars: int = 0, steps_per_bar: int = 16) -> list[Note]:
    """Step strings ("x" hit, "X" accent, "g" ghost) per key, tiled to `bars`."""
    out: list[Note] = []
    length = max(len(r) for r in rows.values())
    span = length // steps_per_bar if length >= steps_per_bar else 1
    repeats = max(1, bars // span) if bars else 1
    tick = BAR // steps_per_bar
    for rep in range(repeats):
        for key, row in rows.items():
            for i, c in enumerate(row):
                if c not in "xXg":
                    continue
                vel = {"x": 100, "X": 122, "g": 52}[c]
                out.append((rep * span * BAR + i * tick, tick * 3 // 4, key, vel))
    return sorted(out)


def line(text: str, root: int, bars: int = 0, step: int = STEP, velocity: int = 104) -> list[Note]:
    """A melody or chord line: tokens `deg[,deg...][:len]` in semitones from `root`,
    `-` a rest of one step (or `-:n`). Lengths are in steps; the line is tiled to `bars`."""
    out: list[Note] = []
    pos = 0
    for token in text.split():
        body, _, n = token.partition(":")
        steps = int(n) if n else 1
        if body != "-":
            for deg in body.split(","):
                out.append((pos, steps * step - step // 8, root + int(deg), velocity))
        pos += steps * step
    span = max(1, -(-pos // BAR))
    if bars and bars > span:
        out = [(s + r * span * BAR, ln, k, v) for r in range(bars // span) for s, ln, k, v in out]
    return out


@dataclass
class Track:
    sound: str  # pack/relative/path.adxrack or .adxpreset (relative to packs/)
    clips: list[tuple[int, int, list[Note]]]  # (first bar, bars, notes)
    name: str = ""


@dataclass
class Song:
    """A project made only from pack sounds, through the same calls the app makes."""

    name: str
    tempo: int
    tracks: list[Track]
    meter: tuple[int, int] = (4, 4)
    note: str = ""

    def project(self) -> Project:
        from adx import engine_bridge
        from adx.engine_bridge import Project

        num, den = self.meter
        bar = 3840 * 4 * num // den
        presets = [t for t in self.tracks if t.sound.endswith(".adxpreset")]
        channels = "".join(
            f"[CHANNEL {t.name or Path(t.sound).stem.replace('-', ' ').title()}]\n"
            "INSTRUMENT=sampler\nOUTPUT=insert.1\n\n"
            for t in presets
        )
        text = (
            f"[PROJECT]\nADX_VERSION=2\n\n[TEMPO]\n0:0:0 {self.tempo}\n\n"
            f"[METER]\n0:0:0 {num}/{den}\n\n{channels}"
            '[MIXER]\nINSERT 1 name="Master"\n'
        )
        project, diagnostics = Project.loads(text)
        if diagnostics:
            raise RuntimeError(f"{self.name}: {diagnostics}")
        ids = [int(c["id"]) for c in project.channels_info()]
        by_track: dict[int, list[str]] = {}
        for i, track in enumerate(presets):
            found = project.apply_preset(ids[i], str(PACKS / track.sound))
            # A Voice preset with no bank is silent and says so (ADX3008): the demo of
            # the vocal pack is written that way on purpose, for any user's bank.
            found = [d for d in found if d.get("code") != "ADX3008"]
            if found:
                raise RuntimeError(f"{self.name}/{track.sound}: {found}")
            by_track[id(track)] = [project.channels()[i]]
        for track in self.tracks:
            if track in presets:
                continue
            before = set(project.channels())
            result = project.insert_rack(str(PACKS / track.sound), [str(PACKS)])
            if result.get("diagnostics") or result.get("unresolved"):
                raise RuntimeError(f"{self.name}/{track.sound}: {result}")
            by_track[id(track)] = [c for c in project.channels() if c not in before]
        for n, track in enumerate(self.tracks):
            for c, (first, bars, notes) in enumerate(track.clips):
                label = track.name or Path(track.sound).stem.replace("-", " ").title()
                pattern = f"{label} {n + 1}{chr(97 + c)}"
                project.apply(
                    engine_bridge.commands.build("AddPatternNew", pattern, bars * bar, "")
                )
                rows = np.zeros(len(notes), dtype=engine_bridge.empty_notes().dtype)
                for i, (start, length, key, vel) in enumerate(notes):
                    rows[i]["start"] = start
                    rows[i]["length"] = max(1, length)
                    rows[i]["pitch"] = key
                    rows[i]["velocity"] = vel
                    rows[i]["release"] = 64
                for channel in by_track[id(track)]:
                    project.apply(
                        engine_bridge.commands.edit_notes(
                            pattern,
                            channel,
                            np.zeros(0, dtype=np.uint32),
                            engine_bridge.empty_notes(),
                            rows,
                            "Notes",
                        )
                    )
                before = {int(t["id"]) for t in project.playlist_info()["tracks"]}
                project.apply(engine_bridge.commands.build("AddPlaylistTrackNew", pattern))
                after = {int(t["id"]) for t in project.playlist_info()["tracks"]}
                pid = next(int(p["id"]) for p in project.patterns_info() if p["name"] == pattern)
                project.apply(
                    engine_bridge.commands.build(
                        "AddPatternItem", sorted(after - before)[0], pid, first * bar, 0
                    )
                )
        return project

    def write(self, path: Path, comment: str) -> Path:
        project = self.project()
        path.parent.mkdir(parents=True, exist_ok=True)
        head = "".join(f"# {ln}\n" for ln in comment.splitlines())
        path.write_text(head + project.dumps(), encoding="utf-8", newline="\n")
        return path


# --- the type catalogue, and checks against it ----------------------------------------------


@cache
def catalog() -> dict[str, dict[str, tuple[float, float]]]:
    from adx import engine_bridge

    return {
        t["name"]: {p["name"]: (float(p["min"]), float(p["max"])) for p in t["params"]}
        for t in engine_bridge.type_catalog()
    }


def instrument_types() -> set[str]:
    from adx import engine_bridge

    return {t["name"] for t in engine_bridge.type_catalog() if t["kind"] == "instrument"}


class BuildError(RuntimeError):
    pass


def check_params(where: str, type_: str, params: dict[str, float]) -> None:
    table = catalog().get(type_)
    if table is None:
        raise BuildError(f"{where}: no type {type_!r}")
    for k, v in params.items():
        if k not in table:
            raise BuildError(f"{where}: {type_} has no parameter {k!r}")
        lo, hi = table[k]
        if not lo - 1e-9 <= float(v) <= hi + 1e-9:
            raise BuildError(f"{where}: {type_}.{k}={v} outside {lo:g}..{hi:g}")


def parse_slot(slot: str) -> tuple[str, dict[str, float]]:
    parts = re.sub(r'"[^"]*"', '""', slot).split()
    params: dict[str, float] = {}
    for kv in parts[1:]:
        k, _, v = kv.partition("=")
        if k in ("key", "ir"):  # key=rack: a ducked return; ir="file": an impulse
            continue
        params[k] = float(v)
    return parts[0], params


def check_slot(where: str, slot: str) -> str:
    if re.search(r"key=(?!rack)", slot):
        # A rack slot's key= is the sidechain key (key=rack); a parameter named key
        # (PitchCorrect's) cannot be written there and is left at its default.
        raise BuildError(f"{where} [{slot}]: key= on a slot means key=rack")
    type_, params = parse_slot(slot)
    params.pop("mix", None)
    check_params(f"{where} [{slot}]", type_, params)
    return type_


# --- writing --------------------------------------------------------------------------------


def fmt(v: float) -> str:
    v = float(v)
    return str(int(v)) if v.is_integer() else f"{v:.6g}"


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


FOLDERS = {
    "Drums/Kit": "kits",
    "Drums/Break": "breaks",
    "Drums": "drums",
    "Bass": "bass",
    "Lead": "leads",
    "Pluck": "plucks",
    "Keys": "keys",
    "Pad": "pads",
    "Strings": "strings",
    "Brass": "brass",
    "Woodwind": "woodwinds",
    "Guitar": "guitars",
    "Choir": "choir",
    "FX": "fx",
    "Chain": "chains",
}


def folder_of(category: str, given: str = "") -> str:
    if given:
        return given
    return FOLDERS.get(category, FOLDERS.get(category.split("/")[0], "misc"))


@dataclass
class Pack:
    id: str
    name: str
    plan: str  # e.g. "phase_14.md"
    description: str
    requires: list[str] = field(default_factory=lambda: ["core"])
    libraries: list[str] = field(default_factory=list)
    licence: str = "CC0-1.0"
    assets: list[str] = field(default_factory=list)
    presets: list[Preset] = field(default_factory=list)
    racks: list[Rack] = field(default_factory=list)
    chains: list[Chain] = field(default_factory=list)
    sampled: list[Sampled] = field(default_factory=list)
    patterns: list[Pattern] = field(default_factory=list)
    templates: list[Song] = field(default_factory=list)
    demo: Song | None = None
    readme: str = ""
    #: Applied to each written file's text before it is saved (a builder's last word).
    post: Callable[[Path, str], str] | None = None

    @property
    def root(self) -> Path:
        return PACKS / self.id

    # -- checks ---------------------------------------------------------------------------

    def known_presets(self) -> dict[str, str]:
        """pack/name -> type, over the shipped packs and this one's tables."""
        from adx import engine_bridge

        out: dict[str, str] = {}
        for p in engine_bridge.scan_presets([str(PACKS)]):
            out[f"{p['pack']}/{p['name']}"] = str(p["type"])
        for p in self.presets:
            out[f"{self.id}/{p.name}"] = p.type
        for s in self.sampled:
            out[f"{self.id}/{s.name}"] = "sampler"
        return out

    def known_racks(self) -> set[str]:
        from adx import engine_bridge

        names = {f"{r['pack']}/{r['name']}" for r in engine_bridge.scan_racks([str(PACKS)])}
        return names | {f"{self.id}/{r.name}" for r in self.racks}

    def check(self) -> None:
        names = [p.name for p in self.presets] + [s.name for s in self.sampled]
        names += [r.name for r in self.racks] + [c.name for c in self.chains]
        dupes = {n for n in names if names.count(n) > 1}
        if dupes:
            raise BuildError(f"{self.id}: names used twice: {sorted(dupes)}")
        slugs = [slug(n) for n in names]
        if len(set(slugs)) != len(slugs):
            raise BuildError(f"{self.id}: two names share a file name")
        from adx import taxonomy

        known = self.known_presets()
        for p in self.presets:
            taxonomy.category(p.category)
            check_params(f"{self.id}/{p.name}", p.type, p.params)
            if p.fallback and p.fallback not in known:
                raise BuildError(f"{p.name}: fallback {p.fallback} is not a preset")
        for s in self.sampled:
            taxonomy.category(s.category)
            if s.fallback not in known or known[s.fallback] == "sampler":
                raise BuildError(f"{s.name}: fallback {s.fallback} is not a synthesized preset")
        for item in [*self.presets, *self.sampled, *self.racks, *self.chains]:
            if not taxonomy.category(item.category).known:
                raise BuildError(f"{item.name}: no category {item.category!r}")
        for r in self.racks:
            self._check_rack(r, known)
            bad = taxonomy.macro_names_ok(r.category, list(r.macros))
            if bad:
                raise BuildError(f"{r.name}: macros {bad} are not {r.category}'s, in order")
        for c in self.chains:
            bad = taxonomy.macro_names_ok(c.category, list(c.macros))
            if bad:
                raise BuildError(f"{c.name}: macros {bad} are not {c.category}'s, in order")
            types = [check_slot(f"{self.id}/{c.name}", s) for s in c.slots]
            for send, (_, slots) in c.sends.items():
                for s in slots:
                    check_slot(f"{c.name}/send {send}", s)
            self._check_macros(c.name, c.macros, {}, types, c.sends)

    def _check_rack(self, r: Rack, known: dict[str, str]) -> None:
        where = f"{self.id}/{r.name}"
        layer_types: dict[str, str] = {}
        for layer in r.layers:
            if layer.preset:
                if layer.preset not in known:
                    raise BuildError(f"{where}: layer {layer.name} names {layer.preset}")
                type_ = known[layer.preset]
            else:
                type_ = layer.type
            if type_ not in instrument_types():
                raise BuildError(f"{where}: layer {layer.name} is not an instrument ({type_})")
            layer_types[layer.name] = type_
            check_params(f"{where}/{layer.name}", type_, layer.params)
            for s in layer.slots:
                check_slot(f"{where}/{layer.name}", s)
        chain = [check_slot(where, s) for s in r.chain]
        for send, (_, slots) in r.sends.items():
            for s in slots:
                check_slot(f"{where}/send {send}", s)
        if r.fallback and r.fallback not in known and r.fallback not in self.known_racks():
            raise BuildError(f"{where}: fallback {r.fallback} not found")
        self._check_macros(r.name, r.macros, layer_types, chain, r.sends, r.layers)
        if len(r.macros) > 8:
            raise BuildError(f"{where}: more than eight macros")

    def _check_macros(
        self,
        name: str,
        macros: dict[str, list[str]],
        layer_types: dict[str, str],
        chain: list[str],
        sends: dict[str, tuple[float, list[str]]],
        layers: Sequence[Layer] = (),
    ) -> None:
        from adx import taxonomy

        for macro, targets in macros.items():
            for target in targets:
                path, *rest = target.split()
                if not any(r.startswith("range=") for r in rest):
                    raise BuildError(f"{name}/{macro}: {target} has no range")
                bits = path.split(".")
                if bits[0] == "layer":
                    layer = bits[1]
                    if layer not in layer_types:
                        raise BuildError(f"{name}/{macro}: no layer {layer}")
                    if bits[2] == "chain":
                        lay = next(x for x in layers if x.name == layer)
                        slot_type = parse_slot(lay.slots[int(bits[3]) - 1])[0]
                        param = ".".join(bits[4:])
                        if param != "mix" and param not in catalog()[slot_type]:
                            raise BuildError(f"{name}/{macro}: {slot_type} has no {param}")
                    else:
                        param = ".".join(bits[2:])
                        if (
                            param not in ("volume", "pan", "pitch")
                            and param not in catalog()[layer_types[layer]]
                        ):
                            raise BuildError(f"{name}/{macro}: {layer_types[layer]} has no {param}")
                elif bits[0] == "chain":
                    n = int(bits[1])
                    if not 1 <= n <= len(chain):
                        raise BuildError(f"{name}/{macro}: no chain slot {n}")
                    param = ".".join(bits[2:])
                    if param != "mix" and param not in catalog()[chain[n - 1]]:
                        raise BuildError(f"{name}/{macro}: {chain[n - 1]} has no {param}")
                elif bits[0] == "send":
                    if bits[1] not in sends:
                        raise BuildError(f"{name}/{macro}: no send {bits[1]}")
                    if bits[2] != "level":
                        slot_type = parse_slot(sends[bits[1]][1][int(bits[2]) - 1])[0]
                        param = ".".join(bits[3:])
                        if param != "mix" and param not in catalog()[slot_type]:
                            raise BuildError(f"{name}/{macro}: {slot_type} has no {param}")
                else:
                    raise BuildError(f"{name}/{macro}: {path}")
            _ = taxonomy  # macro names are free text in a chain; racks are checked below

    # -- writing ----------------------------------------------------------------------------

    def _write(self, path: Path, lines: list[str]) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        text = "\n".join(lines) + "\n"
        if self.post is not None:
            text = self.post(path, text)
        path.write_text(text, encoding="utf-8", newline="\n")
        return path

    def _head(self, kind: str, name: str, category: str, tags: str, note: str) -> list[str]:
        comment = f"# {self.plan}: {name}." + (f" {note}" if note else "")
        return [
            comment,
            f"[{kind}]",
            f'NAME="{name}"',
            f"PACK={self.id}",
            f"CATEGORY={category}",
            f"TAGS={tags}",
        ]

    def write_preset(self, p: Preset) -> Path:
        lines = self._head("PRESET", p.name, p.category, p.tags, p.note)
        lines.insert(3, f"TYPE={p.type}")
        if p.root:
            lines.append(f"ROOT_HINT={p.root}")
        if p.tempo:
            lines.append(f"TEMPO_HINT={p.tempo}")
        if p.fallback:
            lines.append(f'FALLBACK="{p.fallback}"')
        if p.mix is not None:
            lines.append(f"MIX={fmt(p.mix)}")
        lines += ["", "[PARAMS]"] + [f"{k}={fmt(v)}" for k, v in p.params.items()]
        if p.zones:
            lines += ["", "[ZONES]", *p.zones]
        return self._write(
            self.root / folder_of(p.category, p.folder) / f"{slug(p.name)}.adxpreset", lines
        )

    def write_rack(self, r: Rack) -> Path:
        lines = self._head("RACK", r.name, r.category, r.tags, r.note)
        if r.tempo:
            lines.append(f"TEMPO_HINT={r.tempo}")
        if r.root:
            lines.append(f"ROOT_HINT={r.root}")
        if r.fallback:
            lines.append(f'FALLBACK="{r.fallback}"')
        lines.append("VERSION=1")
        for layer in r.layers:
            lines += ["", f"[LAYER {layer.name}]"]
            lines.append(f'PRESET="{layer.preset}"' if layer.preset else f"TYPE={layer.type}")
            lines.append(f"KEYS={layer.keys}")
            if layer.velocity:
                lines.append(f"VELOCITY={layer.velocity}")
            if layer.gain:
                lines.append(f"GAIN={fmt(layer.gain)}")
            if layer.pan:
                lines.append(f"PAN={fmt(layer.pan)}")
            if layer.pitch:
                lines.append(f"PITCH={fmt(layer.pitch)}")
            lines += [f"PARAM {k}={fmt(v)}" for k, v in layer.params.items()]
            lines += [f"SLOT {s}" for s in layer.slots]
        chain = list(r.chain)
        if needs_trim(chain):
            chain.append(TRIM)
        if chain:
            lines += ["", "[CHAIN]"] + [f"SLOT {s}" for s in chain]
        lines += _sends_and_macros(r.sends, r.macros)
        return self._write(
            self.root / folder_of(r.category, r.folder) / f"{slug(r.name)}.adxrack", lines
        )

    def write_chain(self, c: Chain) -> Path:
        lines = self._head("RACK", c.name, c.category, c.tags, c.note or "An effect-only rack.")
        lines += ["VERSION=1", "", "[CHAIN]"] + [f"SLOT {s}" for s in c.slots]
        lines += _sends_and_macros(c.sends, c.macros)
        return self._write(self.root / "chains" / f"{slug(c.name)}.adxrack", lines)

    def write_pattern(self, pat: Pattern) -> Path:
        steps = max(len(r) for r in pat.rows.values())
        per_bar = steps // pat.bars
        lines = [
            f"# {self.plan}: {pat.name}. Paste it onto a kit channel; the keys are General MIDI's."
            + (f" {pat.note}" if pat.note else ""),
            "[PROJECT]",
            "ADX_VERSION=2",
            "",
            "[TEMPO]",
            f"0:0:0 {pat.tempo}",
            "",
            "[CHANNEL Drums]",
            "INSTRUMENT=drumsynth",
            "PARAM model=5",
            "OUTPUT=insert.1",
            "",
            f"[PATTERN {pat.name}]",
            f"LENGTH={pat.bars}:0:0",
            "NOTES Drums",
        ]
        for key, row in sorted(pat.rows.items()):
            for i, c in enumerate(row):
                if c not in "xXg":
                    continue
                bar, step = divmod(i, per_bar)
                beat, sixteenth = divmod(step * 16 // per_bar, 4)
                velocity = {"x": 100, "X": 120, "g": 55}[c]
                lines.append(
                    f"  {note_name(key)} {bar}:{beat}:{sixteenth * 960} 0:0:480 {velocity}"
                )
        lines += ["", "[MIXER]", 'INSERT 1 name="Master"']
        return self._write(self.root / "patterns" / f"{pat.name}.adx", lines)

    def write_manifest(self) -> Path:
        requires = ", ".join(["adx>=0.1", *self.requires])
        lines = [
            f"# {self.plan}: {self.description}",
            "[PACK]",
            f"ID={self.id}",
            f'NAME="{self.name}"',
            "VERSION=1",
            f"REQUIRES={requires}",
        ]
        if self.libraries:
            lines.append(f"LIBRARIES={', '.join(self.libraries)}")
        lines.append(f"LICENCE={self.licence}")
        if self.assets:
            lines += ["", "[ASSETS]", *self.assets]
        return self._write(self.root / "pack.adxpack", lines)

    def import_sampled(self, s: Sampled) -> Path | None:
        """The library's SFZ through tools/packs/import_sfz.py, named, hinted and given its
        fallback. Skipped (None) where the library is not installed: the committed file
        stays as it was."""
        import subprocess

        from fetch_libraries import LIBRARIES, store_root

        source = store_root() / LIBRARIES[s.library].folder / s.sfz
        target = self.root / folder_of(s.category, s.folder) / f"{slug(s.name)}.adxpreset"
        if not source.is_file():
            print(f"  kept {s.name}: no {source}")
            return target if target.is_file() else None
        out = target.parent
        out.mkdir(parents=True, exist_ok=True)
        tool = REPO / "tools" / "packs" / "import_sfz.py"
        args = [sys.executable, str(tool), str(source), "--pack", self.id]
        args += ["--category", s.category, "--out", str(out)]
        done = subprocess.run(args, capture_output=True, text=True, check=False)
        made = out / (source.stem + ".adxpreset")
        if not made.is_file():
            raise BuildError(f"import failed for {s.name}: {done.stdout}{done.stderr}")
        text = made.read_text(encoding="utf-8")
        made.unlink()
        text = re.sub(r'NAME="[^"]*"', f'NAME="{s.name}"', text, count=1)
        lib = LIBRARIES[s.library]
        comment = f"# {self.plan}: {s.name}, {lib.title}'s {source.stem}."
        if s.note:
            comment += f" {s.note}"
        text = text.replace("[PRESET]\n", f"{comment}\n[PRESET]\n", 1)
        extra_head = f"TAGS={s.tags}\n"
        if s.root:
            extra_head = f"ROOT_HINT={s.root}\n" + extra_head
        extra_head += f'FALLBACK="{s.fallback}"\n'
        text = text.replace(f"CATEGORY={s.category}\n", f"CATEGORY={s.category}\n{extra_head}", 1)
        if s.extra:
            body = "".join(f"{k}={fmt(v)}\n" for k, v in s.extra.items())
            # Keys the import already wrote are replaced, not duplicated.
            for k in s.extra:
                text = re.sub(rf"^{re.escape(k)}=.*\n", "", text, flags=re.M)
            text = text.replace("[PARAMS]\n", "[PARAMS]\n" + body, 1)
        if s.gm_key:
            import build_core

            text = build_core.move_to_gm_key(text, s.gm_key)
        report = made.with_suffix(".import.txt")
        if report.is_file():
            report.replace(target.with_suffix(".import.txt"))
        target.write_text(text, encoding="utf-8", newline="\n")
        return target

    def build(self, clean: bool = True) -> list[Path]:
        """Checks every table, then writes the pack. `clean` first removes the files a
        previous build wrote (a renamed preset leaves no orphan); a sampled preset whose
        library is missing here is kept as committed."""
        self.check()
        keep: dict[Path, str] = {}
        if clean and self.root.is_dir():
            for s in self.sampled:
                old = self.root / folder_of(s.category, s.folder) / f"{slug(s.name)}.adxpreset"
                if old.is_file():
                    keep[old] = old.read_text(encoding="utf-8")
            for path in sorted(self.root.rglob("*")):
                if path.is_file() and path.suffix in (".adxpreset", ".adxrack", ".adxpack", ".adx"):
                    path.unlink()
        written = [self.write_manifest()]
        written += [self.write_preset(p) for p in self.presets]
        for s in self.sampled:
            target = self.root / folder_of(s.category, s.folder) / f"{slug(s.name)}.adxpreset"
            made = self.import_sampled(s)
            if made is None and target in keep:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(keep[target], encoding="utf-8", newline="\n")
                made = target
            if made is not None:
                written.append(made)
        written += [self.write_rack(r) for r in self.racks]
        written += [self.write_chain(c) for c in self.chains]
        written += [self.write_pattern(p) for p in self.patterns]
        if self.readme:
            (self.root / "README.md").write_text(self.readme, encoding="utf-8", newline="\n")
        return written

    def write_songs(self) -> list[Path]:
        """Templates under the pack, and the demo under docs/examples. After build():
        they insert the pack's own files."""
        out = []
        for song in self.templates:
            path = self.root / "templates" / f"{song.name}.adx"
            note = song.note or f"A {song.tempo} BPM template from the {self.id} pack."
            out.append(song.write(path, f"{self.plan} 5: {song.name}. {note}"))
        if self.demo is not None:
            path = REPO / "docs" / "examples" / f"{self.id}_demo.adx"
            note = self.demo.note or f"Made only from the {self.id} pack and core."
            out.append(
                self.demo.write(path, f"{self.plan}: {note}\n(tools/packs/build_{self.id}.py)")
            )
        return out


#: The last slot of a rack whose chain saturates: a ParametricEq with every band off,
#: so only its output gain does anything. Calibration moves it - a layer's gain into a
#: clipper barely moves the loudness.
TRIM = "ParametricEq output=0"
NONLINEAR = (
    "Clipper",
    "Overdrive",
    "Distortion",
    "Saturation",
    "Shaper",
    "Limiter",
    "OTT",
    "Compressor",
    "MultibandComp",
    "Bitcrush",
    "Tape",
    "Gate",
    "SpectralFreeze",
)
CHAIN_BLOCK = re.compile(r"^\[CHAIN\]\n((?:(?!^\[).*\n?)*)", re.M)


def needs_trim(chain: list[str]) -> bool:
    return any(s.split()[0] in NONLINEAR for s in chain)


def trim_of(text: str) -> tuple[int, int, float] | None:
    """The rack's trim (start, end, dB): the last SLOT of its [CHAIN], a bare
    ParametricEq output."""
    m = CHAIN_BLOCK.search(text)
    if m is None:
        return None
    slots = list(re.finditer(r"^SLOT .*$", m.group(1), re.M))
    if not slots:
        return None
    last = slots[-1]
    found = re.fullmatch(r"SLOT ParametricEq output=(\S+)", last.group(0))
    if found is None:
        return None
    return m.start(1) + last.start(), m.start(1) + last.end(), float(found.group(1))


def adjust(path: Path, db: float) -> None:
    """Move a sound's level by `db`: its trim slot when it has one, else as core does
    (a preset's level, or every layer's gain)."""
    import build_core

    text = path.read_text(encoding="utf-8")
    m = trim_of(text) if path.suffix == ".adxrack" else None
    if m is not None:
        new = max(-24.0, min(24.0, m[2] + db))
        text = text[: m[0]] + f"SLOT ParametricEq output={new:.2f}" + text[m[1] :]
        path.write_text(text, encoding="utf-8", newline="\n")
        return
    build_core.adjust(path, db)


def _sends_and_macros(
    sends: dict[str, tuple[float, list[str]]], macros: dict[str, list[str]]
) -> list[str]:
    lines: list[str] = []
    for send, (level, slots) in sends.items():
        lines += ["", f"[SEND {send}]", f"LEVEL={fmt(level)}"] + [f"SLOT {s}" for s in slots]
    for macro, targets in macros.items():
        targets = [t for t in targets if t]
        if targets:
            lines += ["", f"[MACRO {macro}]", "VALUE=0.5"] + [f"TARGET {t}" for t in targets]
    return lines


# --- calibration ----------------------------------------------------------------------------


def sounds(paths: Iterable[Path]) -> list[Path]:
    """The auditionable files: presets and racks with layers (not chains)."""
    return [
        p
        for p in paths
        if p.suffix in (".adxpreset", ".adxrack")
        and p.parent.name != "chains"
        and ("[LAYER" in p.read_text(encoding="utf-8") or p.suffix == ".adxpreset")
        and not _is_effect_preset(p)
    ]


def _is_effect_preset(path: Path) -> bool:
    if path.suffix != ".adxpreset":
        return False
    m = re.search(r"^TYPE=(\S+)", path.read_text(encoding="utf-8"), re.M)
    return bool(m) and m.group(1) not in instrument_types()


def calibrate(
    pack: str, paths: list[Path], passes: int = 5, only: set[str] | None = None
) -> dict[str, float]:
    """Each sound's level moved until its audition sits on its category's target. A
    Voice sound sings through ADX_TETO_DIR, the reference bank; without it the sound is
    left as it is, since leveling silence only drives the gain to its clamp (phase_19.md
    correction 8)."""
    import audition

    from adx import taxonomy

    bank = os.environ.get("ADX_TETO_DIR", "") or None
    out: dict[str, float] = {}
    for path in sounds(paths):
        if only and path.stem not in only:
            continue
        text = path.read_text(encoding="utf-8")
        if bank is None and re.search(r"^TYPE=voice$|^PRESET=\"vocal/", text, re.M | re.I):
            print(f"  {path.stem}: a Voice sound, not leveled without ADX_TETO_DIR")
            continue
        for _ in range(passes):
            result = audition.audition(
                path, out=REPO / "build" / f"{pack}-audition", voicebank=bank
            )
            target = taxonomy.category(result["category"]).loudness_target
            lufs = float(result["lufs"])
            out[path.name] = lufs
            # The meter reads -200 for digital silence: finite, but nothing to level.
            if not np.isfinite(lufs) or lufs <= -150:
                print(f"  {path.stem}: silent audition")
                break
            error = target - lufs
            if abs(error) <= 0.5:
                break
            adjust(path, max(-24.0, min(24.0, error)))
    return out


def main(
    pack: Pack,
    argv: list[str] | None = None,
    after: Callable[[], None] | None = None,
    prepare: Callable[[], None] | None = None,
) -> int:
    """`prepare` runs once the tables are written and before any level is measured;
    `after`, once the levels are set."""
    parser = argparse.ArgumentParser(description=f"Writes the {pack.id} pack ({pack.plan}).")
    parser.add_argument("--calibrate", action="store_true", help="level every sound")
    parser.add_argument("--only", nargs="*", help="calibrate only these file stems")
    parser.add_argument("--no-songs", action="store_true", help="skip templates and demo")
    parser.add_argument("--check", action="store_true", help="check the tables, write nothing")
    args = parser.parse_args(argv)
    if args.check:
        pack.check()
        print(f"{pack.id}: tables check out")
        return 0
    written = pack.build()
    print(f"wrote {len(written)} files under {pack.root.relative_to(REPO)}")
    if prepare is not None:
        prepare()
    levels_path = REPO / "tools" / "packs" / f"{pack.id}_levels.json"
    if args.calibrate:
        if levels_path.is_file() and args.only:
            reapply_levels(pack, written)
        lufs = calibrate(pack.id, written, only=set(args.only) if args.only else None)
        readings = REPO / "build" / f"{pack.id}-levels.json"
        readings.parent.mkdir(parents=True, exist_ok=True)
        readings.write_text(json.dumps(lufs, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        save_levels(pack)
        print(f"calibrated {len(lufs)} sounds")
    elif levels_path.is_file():
        reapply_levels(pack, written)
    if after is not None:
        after()
    if not args.no_songs:
        for path in pack.write_songs():
            print(f"wrote {path.relative_to(REPO)}")
    return 0


# Calibration moves levels in the written files; a rebuild without --calibrate would lose
# them. The calibrated values are kept beside the builder and laid back on.

LEVELS_KEYS = re.compile(r"^(level|gain)=(\S+)$", re.M)


def snapshot_levels(pack: Pack) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for path in sounds(pack.root.rglob("*.adx*")):
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".adxpreset":
            m = LEVELS_KEYS.search(text.split("[PARAMS]", 1)[-1])
            if m:
                entry_p: dict[str, Any] = {m.group(1): float(m.group(2))}
                # A sampler past +12 dB keeps the rest in its zones (adjust's spill).
                if m.group(1) == "gain" and float(m.group(2)) >= 12.0:
                    entry_p["@zones"] = [
                        float(g.group(1)) if (g := re.search(r" gain=(\S+)", z)) else 0.0
                        for z in re.findall(r"^ZONE .*$", text, re.M)
                    ]
                out[str(path.relative_to(pack.root).as_posix())] = entry_p
        else:
            gains = re.findall(r"^\[LAYER ([^\]]+)\]\n(?:(?!^\[).*\n)*?GAIN=(\S+)", text, re.M)
            entry: dict[str, float] = {k: float(v) for k, v in gains}
            trim = trim_of(text)
            if trim is not None:
                entry["@trim"] = trim[2]
            out[str(path.relative_to(pack.root).as_posix())] = entry
    return out


def save_levels(pack: Pack) -> None:
    path = REPO / "tools" / "packs" / f"{pack.id}_levels.json"
    path.write_text(
        json.dumps(snapshot_levels(pack), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def _zone_gains(text: str, gains: list[float]) -> str:
    """Each ZONE line's gain= set from `gains`, in order, where the counts agree."""
    lines = text.split("\n")
    zones = [i for i, ln in enumerate(lines) if ln.startswith("ZONE ")]
    if len(zones) != len(gains):
        return text
    for i, gain in zip(zones, gains, strict=True):
        line = re.sub(r" gain=\S+", "", lines[i])
        lines[i] = line + f" gain={gain:.2f}" if gain else line
    return "\n".join(lines)


def reapply_levels(pack: Pack, written: list[Path]) -> None:
    path = REPO / "tools" / "packs" / f"{pack.id}_levels.json"
    try:
        levels = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not all(isinstance(v, dict) for v in levels.values()):
        return  # an older file of LUFS readings, not levels
    for file in written:
        rel = file.relative_to(pack.root).as_posix() if file.is_relative_to(pack.root) else ""
        if rel not in levels:
            continue
        text = file.read_text(encoding="utf-8")
        if file.suffix == ".adxpreset":
            if "[PARAMS]\n" not in text:  # an imported sampler can have none
                text = text.replace("[ZONES]\n", "[PARAMS]\n\n[ZONES]\n", 1)
            for key, value in levels[rel].items():
                if key == "@zones":
                    text = _zone_gains(text, value)
                    continue
                line = f"{key}={value:.2f}"
                if re.search(rf"^{key}=\S+$", text, re.M):
                    text = re.sub(rf"^{key}=\S+$", line, text, count=1, flags=re.M)
                else:
                    text = text.replace("[PARAMS]\n", f"[PARAMS]\n{line}\n", 1)
        else:
            for layer, gain in levels[rel].items():
                if layer == "@trim":
                    m = trim_of(text)
                    if m is not None:
                        text = text[: m[0]] + f"SLOT ParametricEq output={gain:.2f}" + text[m[1] :]
                    continue
                pattern = rf"(^\[LAYER {re.escape(layer)}\]\n(?:(?!^\[).*\n)*?)GAIN=\S+"
                if re.search(pattern, text, re.M):
                    text = re.sub(pattern, rf"\g<1>GAIN={gain:.2f}", text, count=1, flags=re.M)
                else:
                    text = re.sub(
                        rf"(^\[LAYER {re.escape(layer)}\]\n(?:(?!^\[).*\n)*?KEYS=\S+\n)",
                        rf"\g<1>GAIN={gain:.2f}\n",
                        text,
                        count=1,
                        flags=re.M,
                    )
        file.write_text(text, encoding="utf-8", newline="\n")


def copy_tree(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
