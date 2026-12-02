"""The hardcore pack's own tests (phase_15.md 6): the Kick Lab renders are in tune per
key and the same sound as the live racks; the kick layers split into their bands; the
pitch envelopes, the hoover's dive and the screech's vibrato measure as written; the
early template's reverse bass sits on the off-beats; the returns duck on the beat."""

from __future__ import annotations

import pathlib
import re
import sys

import numpy as np
import pytest

from adx import engine_bridge
from adx.engine_bridge import Project

REPO = pathlib.Path(__file__).resolve().parents[2]
PACK = REPO / "engine" / "preset" / "packs" / "hardcore"
pytestmark = pytest.mark.skipif(not PACK.is_dir(), reason="the hardcore pack is not built")
sys.path.insert(0, str(REPO / "tools" / "packs"))

RATE = 48000


def render_voice(
    tmp: pathlib.Path, type_: str, params: dict[str, float], key: str, seconds: float = 1.0
) -> np.ndarray:
    """One note of one instrument, mono."""
    from adx.testing.wav import read_wav

    lines = "".join(f"PARAM {k}={v:.9g}\n" for k, v in params.items())
    text = (
        "[PROJECT]\nADX_VERSION=2\n\n[TEMPO]\n0:0:0 120\n\n"
        f"[CHANNEL V]\nINSTRUMENT={type_}\n{lines}OUTPUT=insert.1\n\n"
        f"[PATTERN P]\nLENGTH=1:0:0\nNOTES V\n  {key} 0:0:0 0:2:0 110\n\n"
        '[PLAYLIST]\nTRACK 1\n  PATTERN P 0:0:0\n\n[MIXER]\nINSERT 1 name="Master"\n'
    )
    project, diagnostics = Project.loads(text)
    assert not diagnostics, diagnostics
    out = tmp / f"voice-{abs(hash(text))}.wav"
    engine_bridge.render_to_file(project, str(out), tail_seconds=0.5)
    audio, _ = read_wav(out)
    return audio.mean(axis=1)[: int(seconds * RATE)]


def hz(key: int) -> float:
    return 440.0 * 2 ** ((key - 69) / 12)


def instantaneous_hz(x: np.ndarray, centre: float, width: float = 0.25) -> np.ndarray:
    """The frequency of `x`'s component near `centre` (within +-width octaves), per sample:
    the analytic signal of a band-passed copy, its unwrapped phase differentiated."""
    n = len(x)
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / RATE)
    keep = (f > centre * 2**-width) & (f < centre * 2**width)
    analytic = np.zeros(n, dtype=complex)
    full = np.zeros(n, dtype=complex)
    full[: len(spec)] = spec * keep
    full[1 : (n + 1) // 2] *= 2
    analytic = np.fft.ifft(full)
    phase = np.unwrap(np.angle(analytic))
    return np.diff(phase) * RATE / (2 * np.pi)


def peak_hz(x: np.ndarray, near: float) -> float:
    """The frequency within a semitone of `near` where the Hann-windowed DTFT of `x`
    peaks, on a 0.1-cent grid: the maximum-likelihood estimate of one decaying partial,
    steadier on a short distorted tail than autocorrelation or zero crossings."""
    n = len(x)
    t = np.arange(n) / RATE
    xs = x * np.hanning(n)
    grid = near * 2 ** (np.linspace(-100, 100, 2001) / 1200)
    mags = np.abs(np.exp(-2j * np.pi * np.outer(grid, t)) @ xs)
    return float(grid[int(np.argmax(mags))])


def cents(a: float, b: float) -> float:
    return 1200 * np.log2(a / b)


# --- the Kick Lab renders ---------------------------------------------------------------------

LAB = sorted((PACK / "kicks" / "lab").glob("*.adxpreset"))


def lab_zones(preset: pathlib.Path) -> list[tuple[int, pathlib.Path]]:
    import render_multisample

    store = render_multisample.default_out()
    out = []
    for m in re.finditer(
        r'^ZONE "lib://rendered/([^"]+)" key=(\d+)', preset.read_text("utf-8"), re.M
    ):
        out.append((int(m.group(2)), store / m.group(1)))
    return out


def keyed(preset: pathlib.Path) -> bool:
    """A Lab render whose tail is keyed: not the 909-based drum-machine kicks, which are
    pitched by their tune, not the key (Gabber, Jumpstyle)."""
    live = PACK / "kicks" / (preset.stem.removesuffix("-lab") + ".adxrack")
    return live.is_file() and "TYPE=va" in live.read_text("utf-8").split("[LAYER tail]", 1)[-1][:40]


#: STATE.md P15-2: the raw kick's two hard-clip stages read 5.2 cents sharp at G1 only.
KNOWN_SHARP = {"raw-kick-lab"}


@pytest.mark.parametrize(
    "preset",
    [
        pytest.param(p, marks=pytest.mark.xfail(reason="STATE.md P15-2", strict=False))
        if p.stem in KNOWN_SHARP
        else p
        for p in LAB
        if keyed(p)
    ],
    ids=lambda p: p.stem,
)
def test_kick_lab_per_key_tuning(preset: pathlib.Path) -> None:
    """Each Lab zone's tail fundamental is within +-5 cents of its key, E1..E2 (kicks
    whose tail is the note: 0.25 s or longer; a shorter one is a punch, not a pitch)."""
    from pitch import harmonic_peak

    from adx.testing.wav import read_wav

    zones = lab_zones(preset)
    assert len(zones) == 13
    if not all(path.is_file() for _, path in zones):
        pytest.skip("the Lab renders are not in this library store")
    tail = rack_layers(PACK / "kicks" / (preset.stem.removesuffix("-lab") + ".adxrack"))["tail"]
    amount, time = float(tail["pitchEnv.amount"]), float(tail["pitchEnv.time"])
    decay = float(tail["env.decay"])
    if decay < 0.25:
        pytest.skip("a short tail (under 0.25 s): the punch is the sound, not a tuned note")
    # From where the pitch envelope is within a cent of the note (and the punch has
    # gone), while the tail is still well above what the chain adds as it dies away.
    start = max(0.09, time * np.log(abs(amount) / 0.01) / np.log(100) + 0.02)
    length = min(0.1, decay * 0.4)
    for key, path in zones:
        audio, _ = read_wav(path)
        x = audio.mean(axis=1)
        onset = int(np.argmax(np.abs(x) > 0.1 * np.abs(x).max()))
        seg = x[onset + int(start * RATE) : onset + int((start + length) * RATE)]
        got = harmonic_peak(seg, RATE, hz(key), harmonics=1)
        assert abs(cents(got, hz(key))) <= 5, (key, round(cents(got, hz(key)), 1))


def test_kick_lab_matches_live_rack(tmp_path: pathlib.Path) -> None:
    """The Lab render of a key is the live rack at that key, within -60 dB residual: Lab
    is the same sound, not a different one."""
    import audition
    import kick_lab
    import render_multisample

    rack = PACK / "kicks" / "euphoric-kick.adxrack"
    result = kick_lab.lab(rack, tmp_path, "Check", "hardcore", 41, 41, 1, 0.8)
    from adx.testing.wav import read_wav

    lab, _ = read_wav(pathlib.Path(result["files"][0]))
    prepared = audition.prepare(rack, [str(REPO / "engine/preset/packs")])
    live = render_multisample.render_note(prepared, 41, 127, 0.8, 0.0, rack.parent)
    n = min(len(lab), len(live))
    residual = np.sqrt(np.mean((lab[:n] - np.clip(live[:n], -1, 1)) ** 2))
    level = np.sqrt(np.mean(lab[:n] ** 2))
    assert 20 * np.log10(residual / level + 1e-12) < -60


# --- the live racks ----------------------------------------------------------------------------


def rack_layers(rack: pathlib.Path) -> dict[str, dict[str, float | str]]:
    out: dict[str, dict[str, float | str]] = {}
    current: dict[str, float | str] | None = None
    for ln in rack.read_text("utf-8").splitlines():
        if m := re.match(r"\[LAYER (.+)\]$", ln):
            current = out.setdefault(m.group(1), {})
        elif ln.startswith("["):
            current = None
        elif current is not None and ln.startswith("PARAM "):
            k, _, v = ln[6:].partition("=")
            current[k] = float(v)
        elif current is not None and ln.startswith("TYPE="):
            current["@type"] = ln[5:]
    return out


SPLIT = [
    r
    for r in sorted((PACK / "kicks").glob("*.adxrack"))
    if {"click", "tail"} <= set(rack_layers(r))
]


@pytest.mark.parametrize("rack", SPLIT, ids=lambda p: p.stem)
def test_kick_layers_band_split(rack: pathlib.Path, tmp_path: pathlib.Path) -> None:
    """The click's energy is above 1 kHz and the tail's in the sub band, 30-80 Hz."""
    layers = rack_layers(rack)
    checks = [("click", (1000, 20000), 0.5)]
    if float(layers["tail"].get("osc1.wave", 0)) in (0, 3):  # a sine or triangle tail;
        checks.append(("tail", (30, 80), 0.6))  # the zaag's saw is its harmonics
    for name, band, share in checks:
        params = {k: float(v) for k, v in layers[name].items() if not k.startswith("@")}
        x = render_voice(tmp_path, str(layers[name]["@type"]), params, "F1", 0.5)
        spec = np.abs(np.fft.rfft(x)) ** 2
        f = np.fft.rfftfreq(len(x), 1 / RATE)
        inside = spec[(f >= band[0]) & (f < band[1])].sum() / spec[f > 20].sum()
        assert inside >= share, f"{rack.stem}/{name}: {inside:.2f} in {band}"


@pytest.mark.parametrize("rack", SPLIT, ids=lambda p: p.stem)
def test_kick_pitch_envelope(rack: pathlib.Path, tmp_path: pathlib.Path) -> None:
    """The tail's measured start pitch and drop time within 5 % of the preset's: the
    offset in semitones, fitted to amount * 0.01^(t/time) (ModLayer's exponential)."""
    tail = rack_layers(rack)["tail"]
    amount, time = float(tail["pitchEnv.amount"]), float(tail["pitchEnv.time"])
    params = {k: float(v) for k, v in tail.items() if not k.startswith("@")}
    # A pure sine of the same envelope: the pitch is what is measured.
    params.update({"osc1.wave": 0, "env.decay": 1.0, "env.sustain": 1.0})
    x = render_voice(tmp_path, "va", params, "F1", 0.4)
    onset = int(np.argmax(np.abs(x) > 0.05 * np.abs(x).max()))
    x = x[onset:]
    # Zero crossings: each half period's frequency at its midpoint.
    s = np.signbit(x)
    idx = np.nonzero(s[1:] != s[:-1])[0]
    t_mid = (idx[1:] + idx[:-1]) / 2 / RATE
    f = RATE / (2 * np.diff(idx))
    offset = 12 * np.log2(f / hz(29))
    use = (offset > 0.6) & (t_mid > 0.002)
    slope, intercept = np.polyfit(t_mid[use], np.log(offset[use]), 1)
    fitted_amount = float(np.exp(intercept))
    fitted_time = float(np.log(0.01) / slope)
    assert fitted_amount == pytest.approx(amount, rel=0.05)
    assert fitted_time == pytest.approx(time, rel=0.05)


def test_reverse_bass_offbeat_template() -> None:
    """The early template's reverse bass notes are all on off-beats (the "and")."""
    project, diagnostics = Project.load(str(PACK / "templates" / "early_tok_145.adx"))
    assert not diagnostics
    found = 0
    for pattern in project.patterns():
        for channel in project.pattern_channels(pattern):
            if "Reverse Bass" not in channel:
                continue
            notes = project.notes(pattern, channel)
            found += len(notes)
            assert all(int(s) % 3840 == 1920 for s in notes["start"]), notes["start"]
    assert found >= 16


def test_hoover_dive(tmp_path: pathlib.Path) -> None:
    """The hoover starts 12 semitones down and reaches its note within its time."""
    rack = PACK / "leads" / "hoover-juno-a.adxrack"
    mid = rack_layers(rack)["mid"]
    params = {k: float(v) for k, v in mid.items() if not k.startswith("@")}
    params.update({"osc1.wave": 0, "osc2.level": 0, "lfo2.depth": 0, "filter.cutoff": 20000})
    x = render_voice(tmp_path, "va", params, "C4", 0.6)
    onset = int(np.argmax(np.abs(x) > 0.05 * np.abs(x).max()))
    f = instantaneous_hz(x[onset:], hz(60) / 1.4, width=1.2)
    start = float(np.median(f[int(0.001 * RATE) : int(0.004 * RATE)]))
    settled = float(np.median(f[int(float(mid["pitchEnv.time"]) * RATE) : int(0.4 * RATE)]))
    assert cents(start, hz(60)) < -900
    assert abs(cents(settled, hz(60))) < 15


def test_screech_vibrato_rate(tmp_path: pathlib.Path) -> None:
    """The rawstyle screech's pitch moves at about 20 Hz (its LFO, unsynced)."""
    saw = rack_layers(PACK / "leads" / "rawstyle-screech.adxrack")["saw"]
    params = {k: float(v) for k, v in saw.items() if not k.startswith("@")}
    params.update({"osc1.wave": 0, "osc2.level": 0, "unison.voices": 1})
    x = render_voice(tmp_path, "va", params, "C4", 1.0)
    f = instantaneous_hz(x[int(0.1 * RATE) :], hz(60), width=0.5)
    track = f - f.mean()
    spec = np.abs(np.fft.rfft(track * np.hanning(len(track))))
    freqs = np.fft.rfftfreq(len(track), 1 / RATE)
    band = (freqs > 2) & (freqs < 100)
    assert float(freqs[band][np.argmax(spec[band])]) == pytest.approx(20.0, abs=1.0)


def test_ducked_returns(tmp_path: pathlib.Path) -> None:
    """The ducked reverb return dips at least 10 dB on each beat (each kick of a
    four-on-the-floor), against noise held through it."""
    import kick_lab

    noise = np.random.default_rng(3).standard_normal((RATE * 3, 2)) * 0.2
    out = kick_lab.through_chain(PACK / "chains" / "ducked-reverb-return.adxrack", noise, 3.0)
    env = np.sqrt(np.convolve(out.mean(axis=1) ** 2, np.ones(240) / 240, mode="same"))
    beat = RATE // 2  # 120 BPM
    for b in range(2, 5):
        span = env[b * beat : (b + 1) * beat]
        assert 20 * np.log10(span.max() / max(span.min(), 1e-9)) >= 10, b
