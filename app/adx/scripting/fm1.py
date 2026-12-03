"""`adx.fm1`: the FM-1 track's voice, its effects and its presets, from a script
(phase_20.5.md 4.6).

    fm1 = adx.fm1
    fm1.voice.algorithm = 5
    fm1.voice.op[3].ratio = 2.0
    fm1.voice.op[3].env.rate[1] = 80
    fm1.voice.op[3].env.level = [99, 80, 60, 0]
    fm1.fx[10] = 64
    fm1.mono = True
    fm1.save("My Bass"); fm1.load("My Bass"); fm1.load("bass.syx")
    fm1.morph("Bass A", "Bass B", 0.3)
    fm1.randomize(0.2, lock=["algorithm", "op1"])

The voice lives on a dx7 channel (named "FM-1" unless ``adx.fm1.use("other")``); it is
made on first use. Every edit is an ordinary undoable channel parameter change, so the
editor, automation and the FM-1 (through live edit) all follow it. Effects are adX's
state too: the device never reports them. Nothing here needs the device connected;
``push()`` and the effects reach it when it is.
"""

from __future__ import annotations

import json
import os
import random
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from adx import engine_bridge, paths
from adx.hardware import dx7
from adx.scripting.api import ScriptError, _Host, _require

if TYPE_CHECKING:
    from adx.fmbuild.graph import Graph
    from adx.hardware.fm1.manager import Fm1Manager
    from adx.hardware.fm1.profile import Caps, DeviceProfile

DEFAULT_CHANNEL = "FM-1"
#: Parameters a morph never blends (it takes A's below 0.5 and B's from there).
DISCRETE = {"algorithm", "osc.sync", "lfo.sync", "lfo.wave", "mono", "ops.on"}
DISCRETE_SUFFIX = (".mode", ".kls.lcurve", ".kls.rcurve")
#: Lock groups for randomize, by prefix.
LOCKS = {
    "algorithm": ("algorithm", "feedback"),
    "lfo": ("lfo.",),
    "pitch_env": ("peg.",),
    "name": ("name.",),
    "global": ("transpose", "osc.sync", "mono", "ops.on"),
    **{f"op{n}": (f"op{n}.",) for n in range(1, 7)},
}

_manager: Fm1Manager | None = None


def attach_manager(manager: Fm1Manager | None) -> None:
    """The app's FM-1 manager (mainwindow does this); push() and fx go through it."""
    global _manager
    _manager = manager


def library_dir() -> Path:
    """Where FM-1 presets are saved: <data>/presets/FM-1 (ADX_FM1_PRESETS overrides)."""
    forced = os.environ.get("ADX_FM1_PRESETS")
    folder = Path(forced) if forced else paths.data_dir() / "presets" / "FM-1"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _descriptors() -> dict[str, dict[str, Any]]:
    return {str(d["name"]): d for d in dx7._descriptors()}


class _Values:
    """The channel's dx7 parameters, read once per access, written as one undo step."""

    def __init__(self, owner: Fm1) -> None:
        self.owner = owner

    def read(self) -> dict[str, float]:
        info = self.owner._info()
        held = {str(p[0]): float(p[1]) for p in info["params"]}
        return {n: held.get(n, float(d["default"])) for n, d in _descriptors().items()}

    def write(self, values: dict[str, float], label: str) -> None:
        descriptors = _descriptors()
        current = self.read()
        host = self.owner._host()
        cid = int(self.owner._info()["id"])
        changed = {}
        for name, value in values.items():
            d = descriptors.get(name)
            if d is None:
                raise ScriptError(f"the FM-1 voice has no parameter {name!r}")
            clamped = float(min(float(d["max"]), max(float(d["min"]), round(float(value)))))
            if clamped != current[name]:
                changed[name] = clamped
        if not changed:
            return
        with host.group(label):
            for name, value in changed.items():
                host.execute(engine_bridge.commands.build("SetChannelParam", cid, name, value))


class _Indexed:
    """A list-like view: ``env.rate[1] = 80`` (1-based, as the device and DX7 count)."""

    def __init__(self, values: _Values, names: list[str], label: str) -> None:
        self._values = values
        self._names = names
        self._label = label

    def __getitem__(self, index: int) -> int:
        return int(self._values.read()[self._names[self._at(index)]])

    def __setitem__(self, index: int, value: float) -> None:
        self._values.write({self._names[self._at(index)]: value}, self._label)

    def __len__(self) -> int:
        return len(self._names)

    def __iter__(self) -> Iterator[int]:
        values = self._values.read()
        return iter(int(values[n]) for n in self._names)

    def __repr__(self) -> str:
        return repr(list(self))

    def set(self, values: Sequence[float]) -> None:
        if len(values) != len(self._names):
            raise ScriptError(f"expected {len(self._names)} values, got {len(values)}")
        self._values.write(dict(zip(self._names, values, strict=True)), self._label)

    def _at(self, index: int) -> int:
        if not 1 <= index <= len(self._names):
            raise ScriptError(f"index {index} is outside 1-{len(self._names)}")
        return index - 1


class Envelope:
    """Four rates and four levels (an operator's EG, or the pitch EG)."""

    def __init__(self, values: _Values, prefix: str, label: str) -> None:
        self._values = values
        self._prefix = prefix
        self._label = label

    @property
    def rate(self) -> _Indexed:
        return _Indexed(self._values, [f"{self._prefix}r{i}" for i in range(1, 5)], self._label)

    @rate.setter
    def rate(self, values: Sequence[float]) -> None:
        self.rate.set(values)

    @property
    def level(self) -> _Indexed:
        return _Indexed(self._values, [f"{self._prefix}l{i}" for i in range(1, 5)], self._label)

    @level.setter
    def level(self, values: Sequence[float]) -> None:
        self.level.set(values)

    def __repr__(self) -> str:
        return f"Envelope(rate={list(self.rate)}, level={list(self.level)})"


class _Fields:
    """Attribute access onto named parameters: ``obj.level = 90``."""

    _map: ClassVar[dict[str, str]] = {}
    _values: _Values
    _prefix: str
    _label: str
    number: int

    def __init__(self, values: _Values, prefix: str, label: str) -> None:
        object.__setattr__(self, "_values", values)
        object.__setattr__(self, "_prefix", prefix)
        object.__setattr__(self, "_label", label)

    def _name(self, attr: str) -> str:
        if attr not in self._map:
            raise AttributeError(attr)
        return self._prefix + self._map[attr]

    def __getattr__(self, attr: str) -> float:
        return self._values.read()[self._name(attr)]

    def __setattr__(self, attr: str, value: float) -> None:
        if attr.startswith("_") or isinstance(getattr(type(self), attr, None), property):
            object.__setattr__(self, attr, value)
            return
        self._values.write({self._name(attr): float(value)}, self._label)

    def __dir__(self) -> list[str]:
        return sorted(self._map)

    def values(self) -> dict[str, float]:
        current = self._values.read()
        return {a: current[self._prefix + n] for a, n in self._map.items()}

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.values()})"


class Operator(_Fields):
    """One of the six operators (1-6)."""

    _map: ClassVar[dict[str, str]] = {
        "level": "level", "coarse": "coarse", "fine": "fine", "detune": "detune",
        "fixed": "mode", "velocity": "kvs", "rate_scaling": "krs", "amp_mod": "ams",
        "break_point": "kls.break", "left_depth": "kls.ldepth", "right_depth": "kls.rdepth",
        "left_curve": "kls.lcurve", "right_curve": "kls.rcurve",
    }  # fmt: skip

    def __init__(self, values: _Values, number: int) -> None:
        super().__init__(values, f"op{number}.", f"FM-1 op {number}")
        object.__setattr__(self, "number", number)

    @property
    def env(self) -> Envelope:
        return Envelope(self._values, f"op{self.number}.eg.", f"FM-1 op {self.number} EG")

    @property
    def ratio(self) -> float:
        """Coarse x (1 + fine/100), coarse 0 meaning 0.5 - the DX7's ratio mode."""
        v = self._values.read()
        coarse = v[f"op{self.number}.coarse"]
        return (0.5 if coarse == 0 else coarse) * (1.0 + v[f"op{self.number}.fine"] / 100.0)

    @ratio.setter
    def ratio(self, ratio: float) -> None:
        coarse, fine = ratio_to_coarse_fine(ratio)
        self._values.write(
            {f"op{self.number}.coarse": coarse, f"op{self.number}.fine": fine,
             f"op{self.number}.mode": 0},
            f"FM-1 op {self.number} ratio",
        )  # fmt: skip

    @property
    def on(self) -> bool:
        return bool(int(self._values.read()["ops.on"]) & (1 << (6 - self.number)))

    @on.setter
    def on(self, on: bool) -> None:
        mask = int(self._values.read()["ops.on"])
        bit = 1 << (6 - self.number)
        self._values.write(
            {"ops.on": (mask | bit) if on else (mask & ~bit)}, f"FM-1 op {self.number} on"
        )


def ratio_to_coarse_fine(ratio: float) -> tuple[int, int]:
    """The DX7 coarse/fine pair nearest ``ratio`` (0.5 to 61.69)."""
    best: tuple[float, int, int] | None = None
    for coarse in range(32):
        base = 0.5 if coarse == 0 else float(coarse)
        fine = round((ratio / base - 1.0) * 100.0)
        if not 0 <= fine <= 99:
            continue
        error = abs(base * (1 + fine / 100.0) - ratio)
        if best is None or error < best[0] - 1e-12:
            best = (error, coarse, fine)
    if best is None:
        raise ScriptError(f"ratio {ratio} is outside the DX7's 0.5-61.69")
    return best[1], best[2]


class Lfo(_Fields):
    _map: ClassVar[dict[str, str]] = {
        "speed": "speed", "delay": "delay", "pitch_depth": "pmd", "amp_depth": "amd",
        "sync": "sync", "wave": "wave", "pitch_sensitivity": "pms",
    }  # fmt: skip


class Voice:
    """The FM-1 track's DX7 voice."""

    WAVES = ("triangle", "saw down", "saw up", "square", "sine", "sample & hold")

    def __init__(self, values: _Values) -> None:
        self._values = values
        self.op = _Ops(values)
        self.lfo = Lfo(values, "lfo.", "FM-1 LFO")
        self.pitch_env = Envelope(values, "peg.", "FM-1 pitch EG")

    def _get(self, name: str) -> int:
        return int(self._values.read()[name])

    def _set(self, name: str, value: float, label: str) -> None:
        self._values.write({name: value}, label)

    algorithm = property(
        lambda s: s._get("algorithm"), lambda s, v: s._set("algorithm", v, "FM-1 algorithm")
    )
    feedback = property(
        lambda s: s._get("feedback"), lambda s, v: s._set("feedback", v, "FM-1 feedback")
    )
    transpose = property(
        lambda s: s._get("transpose"), lambda s, v: s._set("transpose", v, "FM-1 transpose")
    )
    osc_sync = property(
        lambda s: bool(s._get("osc.sync")),
        lambda s, v: s._set("osc.sync", int(bool(v)), "FM-1 osc sync"),
    )

    @property
    def name(self) -> str:
        v = self._values.read()
        return "".join(chr(int(v[f"name.{i}"])) for i in range(1, 11)).rstrip()

    @name.setter
    def name(self, text: str) -> None:
        raw = text.encode("ascii", "replace")[:10].ljust(10, b" ")
        self._values.write({f"name.{i + 1}": b for i, b in enumerate(raw)}, "FM-1 name")

    def bytes(self) -> list[int]:
        """The 156-byte voice (VCED + operator enable), as the device gets it."""
        v = self._values.read()
        return engine_bridge.dx7_params_to_voice([v[n] for n in dx7.param_names()[:156]])

    def set_bytes(self, voice: list[int], label: str = "FM-1 voice") -> None:
        params = engine_bridge.dx7_voice_to_params(voice)
        self._values.write(dict(zip(dx7.param_names()[:156], params, strict=False)), label)

    def params(self) -> dict[str, float]:
        return self._values.read()

    def __repr__(self) -> str:
        return f"Voice({self.name!r}, algorithm={self.algorithm})"


class _Ops:
    def __init__(self, values: _Values) -> None:
        self._values = values

    def __getitem__(self, number: int) -> Operator:
        if not 1 <= number <= 6:
            raise ScriptError(f"operator {number}: the FM-1 has operators 1-6")
        return Operator(self._values, number)

    def __iter__(self) -> Iterator[Operator]:
        return iter(Operator(self._values, n) for n in range(1, 7))

    def __len__(self) -> int:
        return 6


class Effects:
    """The FM-1's effect CCs, by number (0-23 in the profile's CC order) or by a
    confirmed name (``fx.reverb_mix``). adX's state: sent when the device is there."""

    def __init__(self, owner: Fm1) -> None:
        self._owner = owner

    def _names(self) -> list[str]:
        return self._owner._profile_fx_names()

    def __getitem__(self, index: int) -> int:
        return self._owner._fx_state()[self._name_at(index)]

    def __setitem__(self, index: int, value: int) -> None:
        self._owner._set_fx(self._name_at(index), value)

    def __getattr__(self, attr: str) -> int:
        if attr.startswith("_"):
            raise AttributeError(attr)
        return self._owner._fx_state()[self._name_of(attr)]

    def __setattr__(self, attr: str, value: int) -> None:
        if attr.startswith("_"):
            object.__setattr__(self, attr, value)
            return
        self._owner._set_fx(self._name_of(attr), value)

    def __len__(self) -> int:
        return len(self._names())

    def labels(self) -> list[str]:
        """One label per CC: the confirmed name, or "FX n"."""
        return self._owner._fx_labels()

    def values(self) -> dict[str, int]:
        return dict(self._owner._fx_state())

    def _name_at(self, index: int) -> str:
        names = self._names()
        if not 0 <= index < len(names):
            raise ScriptError(f"effect {index} is outside 0-{len(names) - 1}")
        return names[index]

    def _name_of(self, attr: str) -> str:
        key = attr.upper()
        if key in self._names():
            return key
        raise AttributeError(f"no effect named {attr!r}; use fx[n] or one of {self._names()}")


class Fm1:
    """``adx.fm1``."""

    def __init__(self) -> None:
        self.channel = DEFAULT_CHANNEL
        self._fx: dict[str, int] = {}
        #: The last builder graph played in device mode; save() keeps it with the preset.
        self._graph_json: dict[str, Any] | None = None

    # --- where the voice lives -------------------------------------------------------

    def use(self, channel: str) -> Fm1:
        """Edit another dx7 channel's voice."""
        self.channel = channel
        return self

    def _host(self) -> _Host:
        return _require()

    def _info(self) -> dict[str, Any]:
        host = self._host()
        for info in host.project.channels_info():
            if info["name"] == self.channel:
                if info["instrument"] != "dx7":
                    raise ScriptError(f"{self.channel!r} is not a dx7 channel")
                return info
        host.execute(engine_bridge.commands.build("AddChannelNew", self.channel, "dx7", 0, ""))
        host.changed()
        for info in host.project.channels_info():
            if info["name"] == self.channel:
                return info
        raise ScriptError(f"could not make the {self.channel!r} channel")

    @property
    def channel_id(self) -> int:
        return int(self._info()["id"])

    @property
    def voice(self) -> Voice:
        return Voice(_Values(self))

    @property
    def mono(self) -> bool:
        return bool(_Values(self).read()["mono"])

    @mono.setter
    def mono(self, on: bool) -> None:
        _Values(self).write({"mono": int(bool(on))}, "FM-1 mono")

    @property
    def glide(self) -> float:
        return _Values(self).read()["porta.time"]

    @glide.setter
    def glide(self, time: float) -> None:
        self._need("glide")
        _Values(self).write({"porta.time": time}, "FM-1 glide")

    # --- the device ------------------------------------------------------------------

    @property
    def connected(self) -> bool:
        return _manager is not None and _manager.device is not None

    @property
    def caps(self) -> Caps:
        """The connected firmware's capabilities (stock V15's when none is connected)."""
        from adx.hardware.fm1 import profile

        if _manager is not None and _manager.profile is not None:
            return _manager.profile.caps
        return profile.Caps()

    def _need(self, capability: str) -> None:
        if not self.caps.has(capability):
            raise ScriptError(
                f"the FM-1's firmware has no {capability!r} (its profile's [CAPS]); "
                "stock firmware lacks it"
            )

    def live(self, on: bool = True) -> None:
        """Send every edit of this channel to the device as it happens."""
        if _manager is None:
            raise ScriptError("the FM-1 is only reachable from inside the app")
        _manager.set_live_edit(self.channel_id if on else None)

    def push(self) -> bool:
        """Send the whole voice to the device now; False when it is not connected."""
        if _manager is None or _manager.device is None:
            return False
        if _manager.live_channel != self.channel_id:
            _manager.set_live_edit(self.channel_id)
        return _manager.push_voice()

    # --- effects ---------------------------------------------------------------------

    @property
    def fx(self) -> Effects:
        return Effects(self)

    def _profile(self) -> DeviceProfile:
        from adx.hardware.fm1 import profile

        if _manager is not None and _manager.profile is not None:
            return _manager.profile
        found = profile.for_model("FM-1_015")
        assert found is not None
        return found

    def _profile_fx_names(self) -> list[str]:
        return list(self._profile().fx_names())

    def _fx_labels(self) -> list[str]:
        p = self._profile()
        return [p.fx_labels.get(p.fx_cc[n], f"FX {i}") for i, n in enumerate(p.fx_names())]

    def _fx_state(self) -> dict[str, int]:
        if _manager is not None and _manager.device is not None:
            return _manager.device.fx
        from adx.hardware.fm1.device import FX_DEFAULTS

        for name in self._profile_fx_names():
            self._fx.setdefault(name, FX_DEFAULTS.get(name, 0))
        return self._fx

    def _set_fx(self, name: str, value: int) -> None:
        value = max(0, min(127, int(value)))
        if _manager is not None and _manager.device is not None:
            _manager.device.set_fx(name, value)
        self._fx_state()[name] = value

    # --- presets ---------------------------------------------------------------------

    def presets(self) -> list[str]:
        """The FM-1 library's preset names."""
        return sorted(p.stem for p in library_dir().glob("*.adxpreset"))

    def save(self, name: str) -> Path:
        """The voice, mono and effects as a preset in the FM-1 library."""
        path = library_dir() / f"{_safe(name)}.adxpreset"
        project = self._host().project
        project.save_channel_preset(self.channel_id, str(path), name, "FM-1")
        side = {"fx": self._fx_state(), "graph": getattr(self, "_graph_json", None)}
        path.with_suffix(".fm1.json").write_text(json.dumps(side, indent=1), encoding="utf-8")
        return path

    def load(self, what: str) -> None:
        """A library preset by name, an .adxpreset path, or a .syx file (its first voice;
        ``fm1.load("bank.syx#5")`` for the fifth)."""
        source, _, number = what.partition("#")
        path = Path(source)
        if path.suffix.lower() == ".syx":
            voices = dx7.read_file(path)["voices"]
            index = int(number or 1) - 1
            if not 0 <= index < len(voices):
                raise ScriptError(f"{path.name} has {len(voices)} voices")
            self.voice.set_bytes(voices[index], f"Load {path.name}")
            return
        if path.suffix.lower() != ".adxpreset":
            path = library_dir() / f"{_safe(what)}.adxpreset"
        if not path.exists():
            raise ScriptError(f"no FM-1 preset {what!r}")
        host = self._host()
        host.project.apply_preset(self.channel_id, str(path))
        host.changed()
        side = path.with_suffix(".fm1.json")
        if side.exists():
            data = json.loads(side.read_text(encoding="utf-8"))
            for name, value in (data.get("fx") or {}).items():
                if name in self._profile_fx_names():
                    self._set_fx(name, int(value))

    def export_syx(self, path: str) -> Path:
        return dx7.write_voice(path, self.voice.bytes())

    def _preset_params(self, name: str) -> dict[str, float]:
        """A preset's (or a .syx voice's) parameters, without touching the channel."""
        if name.lower().endswith(".syx") or ".syx#" in name.lower():
            source, _, number = name.partition("#")
            voice = dx7.read_file(source)["voices"][int(number or 1) - 1]
            params = engine_bridge.dx7_voice_to_params(voice)
            base = _Values(self).read()
            base.update(dict(zip(dx7.param_names()[:156], params, strict=False)))
            return base
        path = (
            Path(name)
            if name.endswith(".adxpreset")
            else library_dir() / f"{_safe(name)}.adxpreset"
        )
        if not path.exists():
            raise ScriptError(f"no FM-1 preset {name!r}")
        held = read_preset_params(path)
        if not held:
            raise ScriptError(f"{path.name} holds no parameters adX can read")
        # A preset leaves out parameters at their default.
        values = {n: float(d["default"]) for n, d in _descriptors().items()}
        values.update({k: v for k, v in held.items() if k in values})
        return values

    # --- morph and randomize ---------------------------------------------------------

    def morph(self, a: str | dict[str, float], b: str | dict[str, float], amount: float) -> None:
        """Between two presets (or parameter dicts): 0 is A, 1 is B. One undo step."""
        pa = a if isinstance(a, dict) else self._preset_params(a)
        pb = b if isinstance(b, dict) else self._preset_params(b)
        _Values(self).write(morph_params(pa, pb, amount), f"Morph {amount:.2f}")

    def randomize(
        self, amount: float = 0.2, lock: Sequence[str] = (), seed: int | None = None
    ) -> None:
        """Move every unlocked voice parameter by up to ``amount`` of its range. Locks:
        algorithm, lfo, pitch_env, name, global, op1..op6. One undo step."""
        for group in lock:
            if group not in LOCKS:
                raise ScriptError(f"unknown lock {group!r}; one of {sorted(LOCKS)}")
        values = _Values(self)
        _Values.write(values, randomize_params(values.read(), amount, lock, seed), "Randomize FM-1")

    # --- the builder (phase_20.5.md 4.3) ---------------------------------------------

    def build(self) -> Graph:
        """A patch builder graph bound to this voice (adx.fmbuild.Graph)."""
        from adx.fmbuild.graph import Graph

        return Graph(owner=self)

    def __repr__(self) -> str:
        state = "connected" if self.connected else "not connected"
        return f"<adx.fm1 on channel {self.channel!r}, device {state}>"


def read_preset_params(path: Path) -> dict[str, float]:
    """The [PARAMS] section of an .adxpreset (name=value lines)."""
    out: dict[str, float] = {}
    section = ""
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].upper()
            continue
        if section == "PARAMS" and "=" in line:
            key, _, value = line.partition("=")
            try:
                out[key.strip()] = float(value.split(";", 1)[0].strip())
            except ValueError:
                continue
    return out


def _safe(name: str) -> str:
    return "".join(c if c.isalnum() or c in " -_." else "_" for c in name).strip() or "preset"


def _locked(name: str, lock: Sequence[str]) -> bool:
    return any(name.startswith(prefix) or name == prefix for g in lock for prefix in LOCKS[g])


def morph_params(a: dict[str, float], b: dict[str, float], amount: float) -> dict[str, float]:
    t = max(0.0, min(1.0, float(amount)))
    out = {}
    voice_names = [*dx7.param_names()[:156], "mono"]
    for name in voice_names:
        if name not in a or name not in b or name.startswith("name."):
            continue
        if name in DISCRETE or name.endswith(DISCRETE_SUFFIX):
            out[name] = a[name] if t < 0.5 else b[name]
        else:
            out[name] = round(a[name] + (b[name] - a[name]) * t)
    return out


def randomize_params(
    values: dict[str, float], amount: float, lock: Sequence[str] = (), seed: int | None = None
) -> dict[str, float]:
    rng = random.Random(seed)
    descriptors = _descriptors()
    out = {}
    for name in dx7.param_names()[:156]:
        if name.startswith("name.") or name == "ops.on" or _locked(name, lock):
            continue
        d = descriptors[name]
        lo, hi = float(d["min"]), float(d["max"])
        span = (hi - lo) * max(0.0, min(1.0, amount))
        moved = values[name] + rng.uniform(-span, span)
        out[name] = float(min(hi, max(lo, round(moved))))
    return out
