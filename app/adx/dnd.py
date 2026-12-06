"""Drag-and-drop: payload types, declared once, and what each target does with them
(phase_6.md 4.6).

| Payload     | Valid drop targets                                                  |
|-------------|---------------------------------------------------------------------|
| sample file | playlist (an audio clip), channel rack (a sampler channel),          |
|             | sampler zone editor (one more zone), session cell (an audio cell)   |
| preset      | channel (replaces its instrument), effect slot                      |
| pattern     | playlist, session cell                                              |
| effect type | mixer slot                                                          |

A playlist item dragged out of the playlist travels as its pattern or sample, with its
length; so does a session cell. That is all the playlist <-> session drag is (P11-9).

Every drop is one command - or one group, which is one undo step - through the session.
:func:`perform` returns the name of what it did, which is what ``browser_drag_creates_
command`` asserts for every payload x target pair.
"""

from __future__ import annotations

import copy
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

if TYPE_CHECKING:
    from adx.engine_bridge import Project

from PySide6.QtCore import QByteArray, QMimeData

from adx.session import Session

#: The MIME type every adX payload travels under.
MIME = "application/x-adx-payload"


@dataclass(frozen=True, slots=True)
class SampleFile:
    """An audio file; ``length`` in ticks when it comes from a placement or a cell."""

    path: str
    length: int = 0


@dataclass(frozen=True, slots=True)
class Preset:
    """A preset file; ``kind`` is "instrument" or "effect"."""

    path: str
    kind: str


@dataclass(frozen=True, slots=True)
class PatternRef:
    """A pattern of the open project; ``length`` as for SampleFile."""

    pattern: int
    length: int = 0


@dataclass(frozen=True, slots=True)
class EffectType:
    """An effect, by catalog name."""

    name: str


@dataclass(frozen=True, slots=True)
class RackFile:
    """An .adxrack: layered channels, a chain, sends and macros (phase_12.md 4.1)."""

    path: str


Payload = SampleFile | Preset | PatternRef | EffectType | RackFile

_TYPES: dict[
    str,
    type[SampleFile] | type[Preset] | type[PatternRef] | type[EffectType] | type[RackFile],
] = {
    "sample": SampleFile,
    "preset": Preset,
    "pattern": PatternRef,
    "effect": EffectType,
    "rack": RackFile,
}


@dataclass(frozen=True, slots=True)
class PlaylistTarget:
    """A tick on a playlist track."""

    track: int
    tick: int


@dataclass(frozen=True, slots=True)
class RackTarget:
    """The channel rack's empty space: a new channel."""


@dataclass(frozen=True, slots=True)
class ChannelTarget:
    """An existing channel."""

    channel: int


@dataclass(frozen=True, slots=True)
class ZoneTarget:
    """A sampler channel's zone editor."""

    channel: int


@dataclass(frozen=True, slots=True)
class SlotTarget:
    """A mixer slot; ``slot`` 0 is the empty slot at the end of the insert's chain."""

    insert: int
    slot: int


@dataclass(frozen=True, slots=True)
class SessionTarget:
    """A cell of the session grid."""

    track: int
    row: int


Target = PlaylistTarget | RackTarget | ChannelTarget | ZoneTarget | SlotTarget | SessionTarget


def encode(payload: Payload) -> QMimeData:
    """A payload as MIME data (plus a URL for a file, so other apps understand it)."""
    name = next(key for key, kind in _TYPES.items() if isinstance(payload, kind))
    data = QMimeData()
    data.setData(MIME, QByteArray(json.dumps({"type": name, **asdict(payload)}).encode()))
    if isinstance(payload, SampleFile | Preset | RackFile):
        from PySide6.QtCore import QUrl

        data.setUrls([QUrl.fromLocalFile(payload.path)])
    return data


def decode(data: QMimeData) -> Payload | None:
    """The payload in MIME data: ours, or a dropped audio/preset file from outside."""
    if data.hasFormat(MIME):
        fields = json.loads(bytes(data.data(MIME).data()).decode())
        kind = _TYPES.get(str(fields.pop("type", "")))
        return kind(**fields) if kind is not None else None
    if data.hasUrls():
        from adx.panels.browser.model import AUDIO_SUFFIXES

        for url in data.urls():
            path = url.toLocalFile()
            suffix = Path(path).suffix.lower()
            if suffix in AUDIO_SUFFIXES:
                return SampleFile(path)
            if suffix == ".adxpreset":
                return Preset(path, "instrument")
            if suffix == ".adxrack":
                return RackFile(path)
    return None


def accepts(payload: Payload, target: Target) -> bool:
    """Whether ``target`` takes ``payload`` (the table above)."""
    if isinstance(payload, SampleFile):
        return isinstance(target, PlaylistTarget | RackTarget | ZoneTarget | SessionTarget)
    if isinstance(payload, Preset):
        if payload.kind == "effect":
            return isinstance(target, SlotTarget)
        return isinstance(target, ChannelTarget | RackTarget)
    if isinstance(payload, PatternRef):
        return isinstance(target, PlaylistTarget | SessionTarget)
    if isinstance(payload, RackFile):
        return isinstance(target, RackTarget | ChannelTarget)
    return isinstance(target, SlotTarget)


def perform(session: Session, payload: Payload, target: Target) -> str:
    """Drop ``payload`` on ``target``: one undo step. Returns what was done, or "" when
    the target does not take it."""
    if not accepts(payload, target):
        return ""
    project = session.require()
    if isinstance(target, SessionTarget):
        assert isinstance(payload, SampleFile | PatternRef)
        cell: dict[str, Any]
        if isinstance(payload, SampleFile):
            cell = {"audio": payload.path}
        else:
            names = {int(p["id"]): str(p["name"]) for p in project.patterns_info()}
            cell = {"pattern": names[payload.pattern]}
        if payload.length > 0:
            cell["length"] = payload.length
        set_session_cell(session, target.track, target.row, cell)
        return "set_session"
    if isinstance(payload, SampleFile):
        if isinstance(target, PlaylistTarget):
            if payload.length > 0:
                with session.group("Add audio"):
                    session.call(project.add_audio_item, target.track, payload.path, target.tick)
                    _set_last_item_length(session, target.track, payload.length)
            else:
                session.call(project.add_audio_item, target.track, payload.path, target.tick)
            return "add_audio_item"
        if isinstance(target, ZoneTarget):
            session.call(project.add_zone, target.channel, payload.path)
            return "add_zone"
        session.call(
            project.add_sampler_channel, _channel_name(session, payload.path), payload.path
        )
        return "add_sampler_channel"
    if isinstance(payload, Preset):
        if isinstance(target, SlotTarget):
            session.call(project.apply_effect_preset, target.insert, target.slot, payload.path)
            return "apply_effect_preset"
        if isinstance(target, RackTarget):
            name = _channel_name(session, Path(payload.path).stem)
            with session.group(f"Add {name}"):
                session.build_and_execute("AddChannelNew", name, "additive", 0, "")
                channel = int(project.channels_info()[-1]["id"])
                _apply_preset(session, project, channel, payload.path)
            return "apply_preset"
        assert isinstance(target, ChannelTarget)
        with session.group(f"Apply {Path(payload.path).stem}"):
            _apply_preset(session, project, target.channel, payload.path)
        return "apply_preset"
    if isinstance(payload, PatternRef):
        assert isinstance(target, PlaylistTarget)
        session.build_and_execute(
            "AddPatternItem", target.track, payload.pattern, target.tick, payload.length
        )
        return "AddPatternItem"
    if isinstance(payload, RackFile):
        # A rack is new channels wherever it is dropped: it never replaces one.
        from adx.panels.browser.panel import PACKS

        session.call(project.insert_rack, payload.path, [str(PACKS)])
        return "insert_rack"
    assert isinstance(target, SlotTarget)
    if target.slot:
        session.call(project.set_slot_effect, target.slot, payload.name)
        return "set_slot_effect"
    session.build_and_execute("AddSlot", target.insert, payload.name)
    return "AddSlot"


def set_session_cell(session: Session, track: int, row: int, cell: dict[str, Any] | None) -> None:
    """Put a clip (or nothing) in a session cell, as one undoable edit."""
    project = session.require()
    info = copy.deepcopy(dict(project.session_info()))
    slots = info["tracks"][track]["slots"]
    while len(slots) <= row:
        slots.append(None)
    slots[row] = cell
    session.call(project.set_session, info)


def payload_of_cell(cell: dict[str, Any], project: Project) -> Payload:
    """A session cell as what dragging it carries."""
    length = int(cell.get("length", 0))
    if "audio" in cell:
        return SampleFile(str(cell["audio"]), length)
    ids = {str(p["name"]): int(p["id"]) for p in project.patterns_info()}
    return PatternRef(ids[str(cell["pattern"])], length)


def payload_of_item(row: np.void, project: Project) -> Payload | None:
    """A playlist placement (a playlist_items row) as what dragging it carries: its
    pattern or its sample, at its length. None for an automation clip."""
    kind, ref, length = int(row["kind"]), int(row["ref"]), int(row["length"])
    if kind == 0:
        return PatternRef(ref, length)
    if kind == 1:
        paths = {int(i): str(path) for i, path, _full in project.samples()}
        return SampleFile(paths[ref], length) if ref in paths else None
    return None


def _set_last_item_length(session: Session, track: int, length: int) -> None:
    """The placement just added to ``track`` (the highest id) at ``length`` ticks."""
    items = session.require().playlist_items()
    rows = items[items["track"] == track]
    if len(rows):
        last = rows[rows["item"].argmax()]
        session.build_and_execute("SetPlaylistItem", track, int(last["item"]), {"length": length})


def _channel_name(session: Session, source: str) -> str:
    """A unique channel name from a file name: letters, digits and underscores."""
    stem = "".join(c if c.isalnum() else "_" for c in Path(source).stem).strip("_") or "Sample"
    if not stem[0].isalpha():
        stem = "S_" + stem
    taken = {str(c["name"]) for c in session.require().channels_info()}
    name, n = stem, 2
    while name in taken:
        name, n = f"{stem}_{n}", n + 1
    return name


def _apply_preset(session: Session, project: Project, channel: int, path: str) -> None:
    """A preset onto a channel; a Voice preset gets the default voicebank in the same
    step (adx.voicebank), or stays silent with its one diagnostic."""
    from adx import voicebank

    session.call(voicebank.apply_preset, project, channel, path, session.build_and_execute)
