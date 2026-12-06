"""Writes the `classical` pack (phase_16.md): every instrument of the orchestra, the
concert and marching band and the rock/jazz band, from one instrument matrix (MATRIX).

    python tools/packs/build_classical.py [--calibrate] [--check]

For each row: a synthesized `<Instrument> (Synth)` preset, always - the fallback, and
the primary for the gap instruments no CC0 library records; one sampler preset per
recorded articulation (`<Instrument> <Articulation>`); and, where there are several,
`<Instrument>` with them all on keyswitches. The switch keys are the same in every
preset (ARTICULATION_KEYS, phase_16.md 3). Sustains crossfade on `dynamics` (CC1)
between their velocity layers; shorts keep velocity.

Sampled rows need the libraries (fetch_libraries.py fetch vsco2ce vcsl salamander):
the builder is run where they are; the output is committed, and on a machine without
them every sampled preset plays its (Synth) fallback.
"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from packlib import (
    REPO,
    Chain,
    Layer,
    Pack,
    Preset,
    Rack,
    Song,
    Track,
    drums,
    line,
    main,
    midi,
    slug,
)

ID = "classical"
PLAN = "phase_16.md"
C = f"{ID}/"

#: The same articulation on the same key in every multi-articulation preset (C0 = 12).
ARTICULATION_KEYS: dict[str, int] = {
    "Sustain": 12,
    "Staccato": 13,
    "Pizzicato": 14,
    "Tremolo": 15,
    "Mute": 16,
    "Non-Vibrato": 17,
    "Spiccato": 18,
    "Vibrato": 19,
    "Harmon Mute": 20,
    "Straight Mute": 21,
    "Expressive": 22,
    "Roll": 23,
}
SWITCHES = f"{min(ARTICULATION_KEYS.values())}..{max(ARTICULATION_KEYS.values())}"
SUSTAINS = {"Sustain", "Non-Vibrato", "Vibrato", "Expressive", "Tremolo"}

V, VC, S, IM = "vsco2ce", "vcsl", "salamander", "iowamis"
VCSL = {
    "edge": "Aerophones/Edge-blown Aerophones/",
    "free": "Aerophones/Free Aerophones/",
    "reed": "Aerophones/Reed Aerophones/",
    "harp": "Chordophones/Composite Chordophones/",
    "zither": "Chordophones/Zithers/",
    "elec": "Electrophones/",
    "struck": "Idiophones/Struck Idiophones/",
    "mem": "Membranophones/Struck Membranophones/",
}


def vc(kind: str, name: str) -> tuple[str, str]:
    return VC, VCSL[kind] + name + ".sfz"


def vs(name: str) -> tuple[str, str]:
    return V, name + ".sfz"


def im(name: str) -> tuple[str, str]:
    """An Iowa MIS articulation (iowa_mis.py writes one SFZ per zip)."""
    return IM, name + ".sfz"


# --- the synthesized voices (fallbacks and gap-fillers) ---------------------------------------


def strings_synth(octave: int = 0, bright: float = 4000) -> tuple[str, dict[str, float]]:
    return "va", {
        "osc1.wave": 1,
        "osc1.octave": octave,
        "osc2.wave": 1,
        "osc2.octave": octave,
        "osc2.level": 1,
        "osc2.fine": 9,
        "unison.voices": 4,
        "unison.detune": 14,
        "filter.type": 1,
        "filter.cutoff": bright,
        "env.attack": 0.18,
        "env.sustain": 1,
        "env.release": 0.5,
        "lfo1.target": 1,
        "lfo1.rate": 5.5,
        "lfo1.delay": 0.3,
        "lfo1.depth": 0.008,
        "mod.1.source": 5,
        "mod.1.dest": 5,
        "mod.1.amount": 0.15,
    }


def bow(pressure: float = 0.5, body: int = 2) -> tuple[str, dict[str, float]]:
    return "physical", {
        "model": 1,
        "bow.pressure": pressure,
        "bow.speed": 0.6,
        "body.type": body,
        "body.mix": 0.5,
        "env.attack": 0.08,
        "env.sustain": 1,
        "env.release": 0.4,
        "lfo1.rate": 5.5,
        "lfo1.delay": 0.35,
        "mod.1.source": 3,
        "mod.1.dest": 1,
        "mod.1.amount": 0.0025,
    }


def pluck(
    brightness: float = 0.6,
    decay: float = 3.0,
    body: int = 0,
    hardness: float = 0.5,
    **extra: float,
) -> tuple[str, dict[str, float]]:
    return "physical", {
        "model": 0,
        "string.brightness": brightness,
        "string.decay": decay,
        "exciter.hardness": hardness,
        "body.type": body,
        "body.mix": 0.5 if body else 0.0,
        **extra,
    }


def tube(
    kind: int, breath: float = 0.85, noise: float = 0.1, stiffness: float = 0.5, jet: float = 0.32
) -> tuple[str, dict[str, float]]:
    # Below these the model does not speak (measured 2026-11-21: a flute's jet wants
    # about 0.95, a reed 0.85); the plan's softer values are a matter of level.
    breath = max(breath, 0.95 if kind == 0 else 0.85)
    return "physical", {
        "model": 3,
        "tube.kind": kind,
        "breath.pressure": breath,
        "breath.noise": noise,
        "reed.stiffness": stiffness,
        "jet.ratio": jet,
        "env.attack": 0.04,
        "env.sustain": 1,
        "env.release": 0.15,
        "lfo1.rate": 5,
        "lfo1.delay": 0.4,
        "mod.1.source": 3,
        "mod.1.dest": 1,
        "mod.1.amount": 0.002,
    }


def brass(
    index: float = 0.6, cutoff_ratio: float = 1.0, dark: bool = False
) -> tuple[str, dict[str, float]]:
    """Chowning's FM brass: the modulation index follows the envelope and the velocity
    (Risset: brass bandwidth roughly proportional to amplitude)."""
    return "fm", {
        "algorithm": 1,
        "feedback": 0.15,
        "op1.ratio": 1,
        "op1.attack": 0.03,
        "op1.sustain": 0.85,
        "op1.release": 0.15,
        "op2.ratio": cutoff_ratio,
        "op2.level": index * (0.7 if dark else 1.0),
        "op2.attack": 0.05,
        "op2.sustain": 0.6,
        "op2.release": 0.1,
        "mod.1.source": 1,
        "mod.1.dest": 14,
        "mod.1.amount": 0.25,
        "modEnv1.attack": 0.04,
        "modEnv1.decay": 0.3,
        "modEnv1.sustain": 0.4,
        "mod.2.source": 5,
        "mod.2.dest": 14,
        "mod.2.amount": 0.35,
    }


def modal(
    table: int, hardness: float = 0.6, decay: float = 2.0, tilt: float = 1.0
) -> tuple[str, dict[str, float]]:
    return "physical", {
        "model": 2,
        "modes.table": table,
        "exciter.hardness": hardness,
        "modes.decay": decay,
        "modes.decayTilt": tilt,
        "env.release": min(decay, 2.0),
    }


def drum(model: int, **params: float) -> tuple[str, dict[str, float]]:
    return "drumsynth", {"model": model, **params}


def organ(drawbars: str) -> tuple[str, dict[str, float]]:
    """A Hammond registration (16', 5 1/3', 8', 4', 2 2/3', 2', 1 3/5', 1 1/3', 1') onto
    the additive voice's harmonics (0.5, 1.5, 1, 2, 3, 4, 5, 6, 8 of the 8' foot)."""
    feet = [1, 3, 2, 4, 6, 8, 10, 12, 16]  # harmonics of the 16' fundamental
    params: dict[str, float] = {f"harmonic.{n}": 0 for n in range(1, 25)}
    for bar, harmonic in zip(drawbars, feet, strict=True):
        if harmonic <= 24:
            params[f"harmonic.{harmonic}"] = int(bar) / 8
    params.update({"env.attack": 0.005, "env.sustain": 1, "env.release": 0.05})
    return "additive", params


def choir(vowel: int = 0) -> tuple[str, dict[str, float]]:
    return "additive", {
        "formant.vowelA": vowel,
        "formant.vowelB": (vowel + 1) % 5,
        "formant.amount": 0.9,
        "formant.morph": 0.0,
        "env.attack": 0.25,
        "env.sustain": 1,
        "env.release": 0.8,
        "vibrato.rate": 5,
        "vibrato.depthCents": 10,
        "vibrato.delayMs": 300,
        "osc.unison": 3,
        "osc.detuneCents": 10,
    }


# --- the matrix --------------------------------------------------------------------------------


@dataclass
class Row:
    name: str
    category: str
    section: str  # strings, woodwinds, brass, percussion, keys, band
    synth: tuple[str, dict[str, float]]
    arts: dict[str, tuple[str, str]] = field(default_factory=dict)
    lo: str = "C2"
    hi: str = "C6"
    pan: float = 0.0
    pitched: bool = True
    tune_synth: float = 0.0  # semitones the (Synth) voice is moved (e.g. -12 for a bass)
    note: str = ""
    known_weak: bool = False  # a gap instrument, synthesized only
    layers: int = 0  # velocity layers kept, evenly spaced (0: all); the memory budget


S_ = "Strings"
MATRIX: list[Row] = [
    # 4.1 strings
    Row(
        "Violin Section",
        S_,
        "strings",
        strings_synth(),
        {
            "Sustain": vs("ViolinEnsSusVib"),
            "Spiccato": vs("ViolinEnsSpic"),
            "Pizzicato": vs("ViolinEnsPizz"),
            "Tremolo": vs("ViolinEnsTrem"),
        },
        "G3",
        "C7",
        -40,
    ),
    Row(
        "Violin Solo",
        S_,
        "strings",
        bow(0.5, 2),
        {
            "Vibrato": vs("SViolinVib"),
            "Spiccato": vs("SViolinSpic"),
            "Pizzicato": vs("SViolinPizz"),
            "Tremolo": vs("SViolinTrem"),
        },
        "G3",
        "C7",
        -30,
    ),
    Row(
        "Viola Section",
        S_,
        "strings",
        strings_synth(0, 3200),
        {
            "Sustain": vs("ViolaEnsSusVib"),
            "Spiccato": vs("ViolaEnsSpic"),
            "Pizzicato": vs("ViolaEnsPizz"),
            "Tremolo": vs("ViolaEnsTrem"),
        },
        "C3",
        "E6",
        15,
    ),
    Row(
        "Cello Section",
        S_,
        "strings",
        strings_synth(-1, 2600),
        {
            "Sustain": vs("CelloEnsSusVib"),
            "Spiccato": vs("CelloEnsSpic"),
            "Pizzicato": vs("CelloEnsPizz"),
            "Tremolo": vs("CelloEnsTrem"),
        },
        "C2",
        "C5",
        35,
    ),
    Row(
        "Cello Solo",
        S_,
        "strings",
        bow(0.55, 3),
        {},
        "C2",
        "A5",
        30,
        note="No solo cello in VSCO or VCSL: the bow model (P12-2's cello, retuned).",
        known_weak=True,
    ),
    Row(
        "Contrabass Solo",
        S_,
        "strings",
        strings_synth(-2, 1800),
        {
            "Vibrato": vs("ContrabassSusVB"),
            "Non-Vibrato": vs("ContrabassSusNV"),
            "Spiccato": vs("ContrabassSpic"),
            "Pizzicato": vs("ContrabassPizz"),
            "Tremolo": vs("ContrabassTrem"),
        },
        "E1",
        "G4",
        45,
    ),
    Row(
        "Concert Harp",
        S_,
        "strings",
        pluck(0.7, 4.0, 0, 0.4),
        {"Sustain": vc("harp", "Concert Harp")},
        "C1",
        "G7",
        -45,
        note="Pluck: the keyswitch is its sustain key.",
    ),
    Row(
        "Folk Harp",
        S_,
        "strings",
        pluck(0.75, 3.0, 0, 0.5),
        {"Sustain": vc("harp", "Folk Harp")},
        "C2",
        "C7",
        -45,
    ),
    # 4.2 woodwinds
    Row(
        "Piccolo",
        "Woodwind",
        "woodwinds",
        tube(0, 1.0, 0.2),
        {"Sustain": vs("PiccoloSus"), "Staccato": vs("PiccoloStac")},
        "D5",
        "C8",
        -5,
    ),
    Row(
        "Flute",
        "Woodwind",
        "woodwinds",
        tube(0),
        {
            "Non-Vibrato": vs("FluteSusNV"),
            "Vibrato": vs("FluteSusVib"),
            "Expressive": vs("FluteExpVib"),
            "Staccato": vs("FluteStac"),
        },
        "C4",
        "D7",
        -10,
    ),
    Row(
        "Alto Flute",
        "Woodwind",
        "woodwinds",
        tube(0, 0.65, 0.14),
        {"Vibrato": im("Alto Flute/Vibrato")},
        "G3",
        "G6",
        -10,
        tune_synth=-5,
    ),
    Row(
        "Oboe",
        "Woodwind",
        "woodwinds",
        tube(2, 0.75, 0.06, 0.7),
        {"Non-Vibrato": vs("OboeSusNV"), "Vibrato": vs("OboeSusVib"), "Staccato": vs("OboeStac")},
        "Bb3",
        "A6",
        5,
    ),
    Row(
        "English Horn",
        "Woodwind",
        "woodwinds",
        tube(2, 0.7, 0.06, 0.6),
        {},
        "E3",
        "C6",
        5,
        tune_synth=-7,
        note="No CC0 recording: the conical tube, tuned in F.",
        known_weak=True,
    ),
    Row(
        "Clarinet",
        "Woodwind",
        "woodwinds",
        tube(1),
        {"Sustain": vs("ClarinetSus"), "Staccato": vs("ClarinetStac")},
        "D3",
        "Bb6",
        10,
    ),
    Row(
        "Clarinet Eb",
        "Woodwind",
        "woodwinds",
        tube(1, 0.75, 0.08, 0.6),
        {"Sustain": im("Eb Clarinet/Sustain")},
        "G3",
        "C7",
        10,
        tune_synth=5,
    ),
    Row(
        "Bass Clarinet",
        "Woodwind",
        "woodwinds",
        tube(1, 0.7, 0.08, 0.4),
        {"Sustain": im("Bass Clarinet/Sustain")},
        "Bb1",
        "F5",
        10,
        tune_synth=-12,
    ),
    Row(
        "Bassoon",
        "Woodwind",
        "woodwinds",
        tube(2, 0.7, 0.05, 0.45),
        {"Sustain": vs("BassoonSus"), "Vibrato": vs("BassoonVib"), "Staccato": vs("BassoonStac")},
        "Bb1",
        "E5",
        15,
    ),
    Row(
        "Contrabassoon",
        "Woodwind",
        "woodwinds",
        tube(1, 1.0, 0.08, 0.45),
        {},
        "Bb0",
        "Bb3",
        15,
        tune_synth=-12,
        note="Synthesized (gap); blend with Bassoon an octave down.",
        known_weak=True,
    ),
    Row(
        "Soprano Recorder",
        "Woodwind",
        "woodwinds",
        tube(0, 0.6, 0.2),
        {
            "Sustain": vc("edge", "Baroque Soprano Recorder - Sustain"),
            "Staccato": vc("edge", "Baroque Soprano Recorder - Staccato"),
        },
        "C5",
        "D7",
    ),
    Row(
        "Alto Recorder",
        "Woodwind",
        "woodwinds",
        tube(0, 0.6, 0.2),
        {
            "Sustain": vc("edge", "Baroque Alto Recorder - Sustain"),
            "Vibrato": vc("edge", "Baroque Alto Recorder - SusVib"),
            "Staccato": vc("edge", "Baroque Alto Recorder - Staccato"),
        },
        "F4",
        "G6",
    ),
    Row(
        "Tenor Recorder",
        "Woodwind",
        "woodwinds",
        tube(0, 0.6, 0.2),
        {
            "Sustain": vc("edge", "Baroque Tenor Recorder - Sustain"),
            "Vibrato": vc("edge", "Baroque Tenor Recorder - SusVib"),
            "Staccato": vc("edge", "Baroque Tenor Recorder - Staccato"),
        },
        "C4",
        "D6",
    ),
    Row(
        "Bass Recorder",
        "Woodwind",
        "woodwinds",
        tube(0, 0.6, 0.2),
        {
            "Sustain": vc("edge", "Baroque Bass Recorder - Sustain"),
            "Vibrato": vc("edge", "Baroque Bass Recorder - SusVib"),
            "Staccato": vc("edge", "Baroque Bass Recorder - Staccato"),
        },
        "F3",
        "G5",
    ),
    Row(
        "Ocarina",
        "Woodwind",
        "woodwinds",
        tube(0, 0.6, 0.3),
        {
            "Sustain": vc("edge", "Ocarina, Typical - Sus"),
            "Vibrato": vc("edge", "Ocarina, Typical - SusVib"),
        },
        "C4",
        "F6",
    ),
    # 4.3 brass
    Row(
        "Trumpet",
        "Brass",
        "brass",
        brass(0.7, 1.0),
        {
            "Sustain": vs("TrumpetSus"),
            "Vibrato": vs("TrumpetSusVib"),
            "Staccato": vs("TrumpetStac"),
            "Harmon Mute": vs("TrumpetHarmonMuteSus"),
            "Straight Mute": vs("TrumpetStraightMuteSus"),
        },
        "F#3",
        "D6",
        15,
    ),
    Row(
        "Cornet",
        "Brass",
        "brass",
        brass(0.55, 1.0, dark=True),
        {},
        "F#3",
        "C6",
        15,
        note="Synthesized (gap): the trumpet's FM brass, darker.",
        known_weak=True,
    ),
    Row(
        "Flugelhorn",
        "Brass",
        "brass",
        brass(0.4, 1.0, dark=True),
        {},
        "E3",
        "C6",
        15,
        known_weak=True,
    ),
    Row(
        "French Horn",
        "Brass",
        "brass",
        brass(0.5, 1.0, dark=True),
        {"Sustain": vs("FHornSus"), "Staccato": vs("FHornStac"), "Mute": vs("FHornMute")},
        "B1",
        "F5",
        -25,
    ),
    Row(
        "Tenor Trombone",
        "Brass",
        "brass",
        brass(0.6),
        {
            "Sustain": vs("TromboneSus"),
            "Vibrato": vs("TromboneVib"),
            "Staccato": vs("TromboneStac"),
        },
        "E2",
        "F5",
        35,
    ),
    Row(
        "Bass Trombone",
        "Brass",
        "brass",
        brass(0.6),
        {"Sustain": im("Bass Trombone/Sustain")},
        "Bb1",
        "Bb4",
        35,
        tune_synth=-5,
    ),
    Row(
        "Euphonium",
        "Brass",
        "brass",
        brass(0.4, 1.0, dark=True),
        {},
        "Bb1",
        "Bb4",
        30,
        note="Synthesized (gap): mellow FM brass.",
        known_weak=True,
    ),
    Row(
        "Tuba",
        "Brass",
        "brass",
        brass(0.5),
        {"Sustain": vs("TubaSus"), "Staccato": vs("TubaStac")},
        "D1",
        "F4",
        35,
        tune_synth=-12,
    ),
    Row(
        "Mellophone",
        "Brass",
        "brass",
        brass(0.55),
        {},
        "F#3",
        "C6",
        -20,
        note="Synthesized (gap): between horn and trumpet.",
        known_weak=True,
    ),
    # 4.4 percussion
    Row(
        "Timpani",
        "Drums/Perc",
        "percussion",
        modal(7, 0.4, 2.5),
        {"Sustain": vs("Timpani"), "Roll": vs("TimpaniRolls")},
        "D2",
        "C4",
    ),
    Row(
        "Timpani (VCSL)",
        "Drums/Perc",
        "percussion",
        modal(7, 0.4, 2.5),
        {"Sustain": vc("mem", "Timpani 2 - All Samples")},
        "D2",
        "C4",
        note="VCSL's 204-sample set.",
    ),
    Row(
        "Orchestral Bass Drum",
        "Drums/Perc",
        "percussion",
        drum(0, character=0, decay=1.8, tune=-12, click=0.2),
        {"Sustain": vc("mem", "Bass Drum 1")},
        pitched=False,
    ),
    Row(
        "Concert Snare",
        "Drums/Perc",
        "percussion",
        drum(1, character=0, decay=0.25),
        {"Sustain": vc("mem", "Snare Drum, Modern 2")},
        pitched=False,
    ),
    Row(
        "Clash Cymbals",
        "Drums/Cymbal",
        "percussion",
        drum(7, decay=3.0),
        {"Sustain": vc("struck", "Clash Cymbals 2")},
        pitched=False,
    ),
    Row(
        "Suspended Cymbal",
        "Drums/Cymbal",
        "percussion",
        drum(7, decay=3.5, tone=0.6),
        {"Sustain": vc("struck", "Suspended Cymbal 2")},
        pitched=False,
    ),
    Row(
        "Tam-tam",
        "Drums/Perc",
        "percussion",
        modal(13, 0.3, 8.0, 0.5),
        {"Sustain": vc("struck", "Gong 1")},
        pitched=False,
    ),
    Row(
        "Orchestral Triangle",
        "Drums/Perc",
        "percussion",
        modal(1, 0.9, 3.0),
        {"Sustain": vc("struck", "Triangles")},
        pitched=False,
    ),
    Row(
        "Orchestral Tambourine",
        "Drums/Perc",
        "percussion",
        drum(10, tone=0.8),
        {"Sustain": vc("struck", "Tambourine 2")},
        pitched=False,
    ),
    Row(
        "Glockenspiel",
        "Keys/Mallet",
        "percussion",
        modal(5, 0.8, 2.0),
        {"Sustain": vs("Glockenspiel")},
        "G5",
        "C8",
    ),
    Row(
        "Xylophone",
        "Keys/Mallet",
        "percussion",
        modal(3, 0.8, 0.8),
        {"Sustain": vs("Xylophone")},
        "F4",
        "C8",
    ),
    Row(
        "Marimba",
        "Keys/Mallet",
        "percussion",
        modal(2, 0.5, 1.5),
        {"Sustain": vs("Marimba")},
        "C2",
        "C7",
    ),
    Row(
        "Vibraphone",
        "Keys/Mallet",
        "percussion",
        modal(4, 0.6, 4.0),
        {
            "Sustain": vc("struck", "Vibraphone - Soft Mallets"),
            "Staccato": vc("struck", "Vibraphone - Hard Mallets"),
            "Expressive": vc("struck", "Vibraphone - Bowed"),
        },
        "F3",
        "F6",
    ),
    Row(
        "Tubular Bells",
        "Keys/Mallet",
        "percussion",
        modal(6, 0.7, 5.0),
        {"Sustain": vs("TubularBells")},
        "C4",
        "F5",
    ),
    Row(
        "Crotales",
        "Keys/Mallet",
        "percussion",
        modal(1, 0.9, 4.0),
        {"Sustain": im("Crotales/Hit")},
        "C6",
        "C8",
    ),
    Row(
        "Celesta",
        "Keys/Mallet",
        "keys",
        modal(5, 0.4, 1.4, 1.5),
        {},
        "C4",
        "C8",
        note="No CC0 celesta: the modal glockenspiel table, softer.",
        known_weak=True,
    ),
    Row(
        "Temple Blocks",
        "Drums/Perc",
        "percussion",
        drum(9, tune=0),
        {"Sustain": vc("struck", "Woodblock")},
        pitched=False,
    ),
    Row(
        "Orchestral FX Perc",
        "Drums/Perc",
        "percussion",
        drum(3, decay=0.05, tone=0.9),
        {
            "Sustain": vc("struck", "Ratchet"),
            "Staccato": vc("struck", "Slapstick"),
            "Pizzicato": vc("struck", "Anvil"),
            "Tremolo": vc("struck", "Sleigh Bells"),
            "Mute": vc("struck", "Mark Trees"),
            "Non-Vibrato": vc("struck", "Bell Tree - Stroke"),
            "Spiccato": vc("struck", "Flexatone"),
            "Vibrato": vc("struck", "Vibraslap"),
        },
        pitched=False,
        note="One kit of the one-shots; castanets are the short clap fallback (gap).",
    ),
    # 4.5 keyboards and choir
    Row(
        "Concert Grand",
        "Keys/Piano",
        "keys",
        pluck(0.65, 6.0, 0, 0.8),
        {"Sustain": (S, "Salamander Grand Piano V3.sfz")},
        "A0",
        "C8",
        layers=4,
        note="Salamander Grand V3 (credit Alexander Holm).",
    ),
    Row(
        "Steinway B",
        "Keys/Piano",
        "keys",
        pluck(0.65, 6.0, 0, 0.8),
        {"Sustain": vc("zither", "Grand Piano, Steinway B")},
        "A0",
        "C8",
        layers=2,
    ),
    Row(
        "Kawai Grand",
        "Keys/Piano",
        "keys",
        pluck(0.6, 6.0, 0, 0.75),
        {"Sustain": vc("zither", "Grand Piano, Kawai")},
        "A0",
        "C8",
    ),
    Row(
        "Upright Knight",
        "Keys/Piano",
        "keys",
        pluck(0.55, 5.0, 0, 0.7),
        {"Sustain": vc("zither", "Upright Piano, Knight")},
        "A0",
        "C8",
    ),
    Row(
        "Upright Yamaha",
        "Keys/Piano",
        "keys",
        pluck(0.55, 5.0, 0, 0.7),
        {"Sustain": vc("zither", "Upright Piano, Yamaha")},
        "A0",
        "C8",
    ),
    Row(
        "Upright",
        "Keys/Piano",
        "keys",
        pluck(0.55, 5.0, 0, 0.7),
        {"Sustain": vs("UprightPiano")},
        "A0",
        "C8",
    ),
    Row(
        "Harpsichord English",
        "Keys/Piano",
        "keys",
        pluck(0.95, 2.5, 0, 0.9),
        {
            "Sustain": vc("zither", "Harpsichord, English - Normal"),
            "Mute": vc("zither", "Harpsichord, English - Lute"),
        },
        "F1",
        "F6",
    ),
    Row(
        "Harpsichord Flemish",
        "Keys/Piano",
        "keys",
        pluck(0.95, 2.5, 0, 0.9),
        {
            "Sustain": vc("zither", "Harpsichord, Flemish - Full"),
            "Mute": vc("zither", "Harpsichord, Flemish - 8'"),
            "Staccato": vc("zither", "Harpsichord, Flemish - 4'"),
        },
        "F1",
        "F6",
    ),
    Row(
        "Harpsichord French",
        "Keys/Piano",
        "keys",
        pluck(0.95, 2.5, 0, 0.9),
        {"Sustain": vc("zither", "Harpsichord, French")},
        "F1",
        "F6",
    ),
    Row(
        "Harpsichord Italian",
        "Keys/Piano",
        "keys",
        pluck(0.95, 2.5, 0, 0.9),
        {"Sustain": vc("zither", "Harpsichord, Italian")},
        "C2",
        "C6",
    ),
    Row(
        "Pipe Organ",
        "Keys/Organ",
        "keys",
        organ("008800000"),
        {"Sustain": vc("edge", "Pipe Organ - Loud"), "Mute": vc("edge", "Pipe Organ - Quiet")},
        "C2",
        "C7",
    ),
    Row(
        "Renaissance Organ",
        "Keys/Organ",
        "keys",
        organ("008800000"),
        {
            "Sustain": vc("edge", "Renaissance Organ - Full"),
            "Mute": vc("edge", "Renaissance Organ - 8'"),
        },
        "C2",
        "C6",
    ),
    Row(
        "Chamber Organ",
        "Keys/Organ",
        "keys",
        organ("008800000"),
        {"Sustain": vs("OrganLoud"), "Mute": vs("OrganQuiet")},
        "C2",
        "C6",
    ),
    Row(
        "Rank Organ",
        "Keys/Organ",
        "keys",
        organ("008866000"),
        {},
        "C2",
        "C7",
        note="Additive registration: principal 8', 4' and a mixture.",
    ),
    Row(
        "Harmonium",
        "Keys/Organ",
        "keys",
        organ("004844000"),
        {},
        "C2",
        "C6",
        note="Synthesized (gap): a reed-organ registration.",
        known_weak=True,
    ),
    Row(
        "Synth Choir",
        "Choir/Vocal",
        "keys",
        choir(0),
        {},
        "C3",
        "C6",
        note="Formant choir: ah; the morph macro walks oh, ee, oo, mm.",
    ),
    # 4.6 concert and marching band
    Row(
        "Soprano Sax",
        "Woodwind",
        "band",
        tube(2, 0.75, 0.08, 0.55),
        {
            "Vibrato": im("Soprano Sax/Vibrato"),
            "Non-Vibrato": im("Soprano Sax/Non-Vibrato"),
        },
        "Ab3",
        "E6",
        tune_synth=0,
    ),
    Row(
        "Alto Sax",
        "Woodwind",
        "band",
        tube(2, 0.75, 0.08, 0.5),
        {
            "Vibrato": im("Alto Sax/Vibrato"),
            "Non-Vibrato": im("Alto Sax/Non-Vibrato"),
        },
        "Db3",
        "A5",
        tune_synth=-5,
    ),
    Row(
        "Tenor Sax",
        "Woodwind",
        "band",
        tube(2, 0.75, 0.08, 0.45),
        {
            "Vibrato": vc("reed", "Tenor Saxophone - Vibrato"),
            "Non-Vibrato": vc("reed", "Tenor Saxophone - Non-Vibrato"),
            "Staccato": vc("reed", "Tenor Saxophone - Staccato"),
        },
        "Ab2",
        "E5",
    ),
    Row(
        "Baritone Sax",
        "Woodwind",
        "band",
        tube(2, 0.7, 0.08, 0.4),
        {},
        "Db2",
        "A4",
        tune_synth=-12,
        known_weak=True,
    ),
    Row(
        "Saxello",
        "Woodwind",
        "band",
        tube(2, 0.75, 0.08, 0.55),
        {
            "Vibrato": vc("reed", "Saxello - Vibrato"),
            "Non-Vibrato": vc("reed", "Saxello - Non-Vibrato"),
            "Staccato": vc("reed", "Saxello - Staccato"),
        },
        "Ab3",
        "E6",
    ),
    Row(
        "Sousaphone",
        "Brass",
        "band",
        brass(0.6),
        {"Sustain": vs("TubaSus"), "Staccato": vs("TubaStac")},
        "D1",
        "F4",
        tune_synth=-12,
        note="VSCO's tuba, brighter EQ in the band templates.",
    ),
    Row(
        "Marching Snare",
        "Drums/Snare",
        "band",
        drum(1, character=1, decay=0.2, tone=0.7),
        {"Sustain": vc("mem", "Legacy Snares - drum3_marching")},
        pitched=False,
    ),
    Row(
        "Marching Tenors",
        "Drums/Perc",
        "band",
        drum(4, decay=0.4),
        {"Sustain": vc("mem", "Tom 1")},
        pitched=False,
    ),
    Row(
        "Marching Bass Drum",
        "Drums/Kick",
        "band",
        drum(0, character=0, decay=0.9, tune=-7),
        {"Sustain": vc("mem", "Bass Drum 2")},
        pitched=False,
    ),
    Row(
        "Bell Lyre",
        "Keys/Mallet",
        "band",
        modal(5, 0.85, 1.5),
        {"Sustain": vc("struck", "Glockenspiel")},
        "A5",
        "C8",
    ),
    Row(
        "Harmonica",
        "Woodwind",
        "band",
        tube(2, 0.95, 0.15, 0.6),
        {
            "Sustain": vc("free", "Harmonica-Hohner-Special20-C - Normal"),
            "Vibrato": vc("free", "Harmonica-Hohner-Special20-C - Vib"),
        },
        "C4",
        "C7",
    ),
    Row(
        "Chromatic Harmonica",
        "Woodwind",
        "band",
        tube(2, 0.95, 0.15, 0.6),
        {
            "Sustain": vc("free", "Harmonica-Hohner-Super64 - Normal"),
            "Vibrato": vc("free", "Harmonica-Hohner-Super64 - Vib"),
        },
        "C3",
        "C7",
    ),
    # 4.7 rock / jazz band
    Row(
        "Upright Jazz Bass",
        "Bass/Acoustic",
        "band",
        pluck(0.4, 2.0, 0, 0.4),
        {"Sustain": vs("ContrabassPizz")},
        "E1",
        "G4",
        tune_synth=-24,
    ),
    Row(
        "Clavinet",
        "Keys/EP",
        "band",
        pluck(0.95, 1.2, 0, 0.9),
        {"Sustain": vc("elec", "TX81Z - Clavisynth")},
        "F1",
        "E6",
    ),
    Row(
        "TX81Z FM Piano",
        "Keys/EP",
        "band",
        pluck(0.7, 3.0, 0, 0.8),
        {"Sustain": vc("elec", "TX81Z - FM Piano")},
        "A0",
        "C8",
    ),
    Row(
        "Vibes Jazz",
        "Keys/Mallet",
        "band",
        modal(4, 0.5, 4.0),
        {"Sustain": vc("struck", "Vibraphone - Soft Mallets")},
        "F3",
        "F6",
    ),
]


# --- the band's synthesized instruments and racks (4.7, 5) ---------------------------------------

BAND_PRESETS: list[Preset] = [
    Preset(
        "Electric Guitar Clean",
        "physical",
        "Guitar",
        "guitar, electric, clean",
        {
            "model": 0,
            "string.decay": 3,
            "string.brightness": 0.7,
            "exciter.position": 0.15,
            "body.type": 0,
        },
        root="E3",
    ),
    Preset(
        "Acoustic Guitar Steel",
        "physical",
        "Guitar",
        "guitar, acoustic, steel",
        {
            "model": 0,
            "string.decay": 3.5,
            "string.brightness": 0.75,
            "body.type": 1,
            "body.mix": 0.8,
        },
        root="E3",
    ),
    Preset(
        "Acoustic Guitar Nylon",
        "physical",
        "Guitar",
        "guitar, acoustic, nylon",
        {
            "model": 0,
            "string.decay": 3,
            "string.brightness": 0.5,
            "string.damping": 0.45,
            "body.type": 1,
            "body.mix": 0.8,
        },
        root="E3",
    ),
    Preset(
        "Bass Guitar Finger",
        "physical",
        "Bass/Acoustic",
        "bass guitar, finger",
        {"model": 0, "string.decay": 2.5, "string.damping": 0.6, "string.brightness": 0.5},
        root="E1",
    ),
    Preset(
        "Bass Guitar Pick",
        "physical",
        "Bass/Acoustic",
        "bass guitar, pick",
        {"model": 0, "string.decay": 2.2, "string.brightness": 0.8, "exciter.hardness": 0.9},
        root="E1",
    ),
    Preset(
        "Bass Guitar Slap",
        "physical",
        "Bass/Acoustic",
        "bass guitar, slap",
        {
            "model": 0,
            "string.decay": 1.8,
            "string.brightness": 0.9,
            "exciter.hardness": 1,
            "exciter.position": 0.05,
            "pitchEnv.amount": 0.3,
            "pitchEnv.time": 0.01,
        },
        root="E1",
        note="The exciter hammered near the bridge: the slap; pop it with velocity.",
    ),
    Preset(
        "Hammond 888",
        "additive",
        "Keys/Organ",
        "hammond, drawbars, organ",
        organ("888000000")[1],
        root="C4",
    ),
    Preset(
        "Hammond 838",
        "additive",
        "Keys/Organ",
        "hammond, drawbars, organ",
        organ("838000000")[1],
        root="C4",
    ),
    Preset(
        "Hammond 886",
        "additive",
        "Keys/Organ",
        "hammond, drawbars, organ",
        organ("886000000")[1],
        root="C4",
    ),
]
BAND_RACKS: list[Rack] = [
    Rack(
        "Electric Guitar Crunch",
        "Guitar",
        "guitar, crunch, rock",
        [Layer("gtr", f"{C}Electric Guitar Clean")],
        [
            "Overdrive drive=14 tone=3500 tightness=120 mode=1 level=-14",
            'Convolution ir="../irs/cab-2x12.wav" gain=0',
        ],
        macros={"Drive": ["chain.1.drive range=4..30"]},
        root="E2",
        folder="guitars",
    ),
    Rack(
        "Electric Guitar Lead",
        "Guitar",
        "guitar, lead, rock",
        [Layer("gtr", f"{C}Electric Guitar Clean", params={"string.decay": 5})],
        [
            "Overdrive drive=26 tone=4000 tightness=150 mode=1 level=-18",
            'Convolution ir="../irs/cab-4x12.wav" gain=0',
            "Delay sync=5 feedback=0.3 mix=0.2",
        ],
        {"space": (-14.0, ["Hall size=0.6 decay=2"])},
        {"Drive": ["chain.1.drive range=12..40"]},
        root="E3",
        folder="guitars",
    ),
    Rack(
        "Rhodes",
        "Keys/EP",
        "rhodes, ep, tine",
        [
            Layer(
                "tine",
                type="fm",
                params={
                    "algorithm": 5,
                    "op1.decay": 2.5,
                    "op1.sustain": 0.15,
                    "op2.ratio": 14,
                    "op2.level": 0.2,
                    "op2.decay": 0.1,
                    "op2.sustain": 0,
                    "op3.ratio": 1,
                    "op3.level": 0.6,
                    "op3.decay": 2,
                    "op3.sustain": 0.1,
                    "op4.ratio": 1,
                    "op4.level": 0.25,
                    "op4.decay": 1,
                    "op4.sustain": 0,
                    "mod.1.source": 5,
                    "mod.1.dest": 14,
                    "mod.1.amount": 0.4,
                },
            ),
            Layer("bar", type="physical", gain=-10, params=modal(11, 0.5, 2.5)[1]),
        ],
        ["Tremolo rate=4 depth=0.25 stereo=0.5"],
        root="C4",
        folder="keys",
    ),
    Rack(
        "Wurlitzer",
        "Keys/EP",
        "wurlitzer, ep, reed",
        [
            Layer(
                "reed",
                type="physical",
                params={
                    **modal(12, 0.6, 2.0)[1],
                    "mod.1.source": 5,
                    "mod.1.dest": 20,
                    "mod.1.amount": 0.4,
                },
            )
        ],
        ["Overdrive drive=6 tone=5000 level=-12", "Tremolo rate=5 depth=0.35"],
        root="C4",
        folder="keys",
    ),
    Rack(
        "Hammond",
        "Keys/Organ",
        "hammond, rotary, organ",
        [
            Layer("organ", f"{C}Hammond 888"),
            Layer(
                "click",
                type="va",
                gain=-24,
                params={
                    "osc1.level": 0,
                    "osc2.level": 0,
                    "noise.level": 1,
                    "env.attack": 0.001,
                    "env.decay": 0.01,
                    "env.sustain": 0,
                    "env.release": 0.01,
                },
            ),
        ],
        ["Rotary speed=0 drive=3"],
        root="C4",
        folder="keys",
        note="888000000 with key click; Rotary slow.",
    ),
    Rack(
        "Vibes Motor",
        "Keys/Mallet",
        "vibraphone, tremolo, jazz",
        [Layer("vibes", f"{C}Vibes Jazz")],
        ["Tremolo rate=5 depth=0.4 stereo=0.3"],
        fallback=f"{C}Vibes Jazz (Synth)",
        root="C4",
        folder="percussion",
    ),
    Rack(
        "Contrabass Section",
        "Strings",
        "contrabass, section",
        [
            Layer("a", f"{C}Contrabass Solo Vibrato", pitch=-5, pan=-0.2),
            Layer("b", f"{C}Contrabass Solo Vibrato", pitch=5, pan=0.2),
            Layer("c", f"{C}Contrabass Solo Non-Vibrato", gain=-3),
        ],
        fallback=f"{C}Contrabass Solo (Synth)",
        root="E2",
        folder="strings",
        note="The solo bass three times, detuned +-5 cents.",
    ),
    Rack(
        "Horn Section a4",
        "Brass",
        "horns, section",
        [
            Layer(
                f"h{i}",
                f"{C}French Horn Sustain",
                pitch=(-4, 3, -2, 5)[i],
                pan=(-0.35, -0.25, -0.15, -0.05)[i],
                gain=-4,
            )
            for i in range(4)
        ],
        fallback=f"{C}French Horn (Synth)",
        root="F3",
        folder="brass",
    ),
]
STAGE = {
    "Stage Front": "stage-front.wav",
    "Stage Mid": "stage-mid.wav",
    "Stage Back": "stage-back.wav",
}
CHAINS: list[Chain] = [
    *[
        Chain(
            n,
            "Chain/Space",
            [
                f'Convolution ir="../irs/{ir}" gain=0',
                "Hall size=0.9 decay=2.4 predelay=25 mix=0.35",
            ],
            "stage, seating, hall",
            note="Early reflections for the section's place, into the shared hall.",
        )
        for n, ir in STAGE.items()
    ],
    Chain(
        "Concert Hall",
        "Chain/Space",
        ["Hall size=0.9 decay=2.4 predelay=25 damping=0.35"],
        "hall, concert",
    ),
    Chain(
        "Cathedral",
        "Chain/Space",
        ["Hall size=1 decay=6 predelay=40 damping=0.25"],
        "cathedral, long",
    ),
    Chain(
        "Studio Room",
        "Chain/Space",
        ['Convolution ir="../irs/room-small.wav" gain=0'],
        "room, studio",
    ),
    Chain(
        "Orchestral Master",
        "Chain/Master",
        ["Compressor threshold=-12 ratio=1.5 attack=30 release=300", "Limiter ceiling=-1"],
        "master, orchestral, gentle",
        note="No clipping.",
    ),
]


# --- building the sampled presets --------------------------------------------------------------


def import_zones(library: str, sfz: str) -> tuple[dict[str, float], list[str]]:
    """The SFZ through import_sfz.py: its parameters and ZONE lines."""
    from fetch_libraries import LIBRARIES, store_root

    source = store_root() / LIBRARIES[library].folder / sfz
    if not source.is_file():
        raise FileNotFoundError(source)
    with tempfile.TemporaryDirectory() as scratch:
        tool = REPO / "tools" / "packs" / "import_sfz.py"
        subprocess.run(
            [sys.executable, str(tool), str(source), "--pack", ID, "--out", scratch],
            capture_output=True,
            check=False,
        )
        made = Path(scratch) / (source.stem + ".adxpreset")
        text = made.read_text(encoding="utf-8")
    body = text.split("[PARAMS]", 1)[1].split("[ZONES]", 1)[0] if "[PARAMS]" in text else ""
    params = dict(re.findall(r"^([\w.]+)=(\S+)$", body, re.M))
    zones = [ln for ln in text.splitlines() if ln.startswith("ZONE ")]
    return {k: float(v) for k, v in params.items()}, zones


def field_of(zone: str, key: str) -> str | None:
    m = re.search(rf" {key}=(\S+)", zone)
    return m.group(1) if m else None


def set_field(zone: str, key: str, value: str) -> str:
    if field_of(zone, key) is None:
        return f"{zone} {key}={value}"
    return re.sub(rf" {key}=\S+", f" {key}={value}", zone, count=1)


def crossfaded(zones: list[str]) -> list[str]:
    """A sustain's velocity layers as crossfades on `dynamics` (CC1): each layer plays at
    every velocity, fading in and out over 16 steps around its old boundaries."""
    groups: dict[tuple[str, str, str], list[tuple[int, int, int]]] = {}
    for i, z in enumerate(zones):
        vel = field_of(z, "vel") or "0..127"
        lo, _, hi = vel.partition("..")
        k = (field_of(z, "key") or "", field_of(z, "rr") or "", field_of(z, "sw") or "")
        groups.setdefault(k, []).append((int(lo), int(hi or lo), i))
    out = list(zones)
    for layers in groups.values():
        if len(layers) < 2:
            continue
        layers.sort()
        for n, (lo, hi, i) in enumerate(layers):
            z = set_field(out[i], "vel", "0..127")
            if n > 0:
                z = set_field(z, "xfin", f"{max(0, lo - 8)}..{min(127, lo + 8)}")
            if n < len(layers) - 1:
                z = set_field(z, "xfout", f"{max(0, hi - 8)}..{min(127, hi + 8)}")
            out[i] = z
    return out


def thinned(zones: list[str], keep: int) -> list[str]:
    """Only `keep` of each key's velocity layers, evenly spaced from the loudest down,
    each kept one widened over the velocities of the layers dropped beneath it."""
    if keep <= 0:
        return zones
    groups: dict[tuple[str, ...], list[tuple[int, int, int]]] = {}
    for i, z in enumerate(zones):
        lo, _, hi = (field_of(z, "vel") or "0..127").partition("..")
        k = tuple(field_of(z, f) or "" for f in ("key", "rr", "sw", "trigger"))
        groups.setdefault(k, []).append((int(lo), int(hi or lo), i))
    out: dict[int, str] = {}
    for layers in groups.values():
        layers.sort()
        if len(layers) <= keep:
            out.update({i: zones[i] for _, _, i in layers})
            continue
        n = len(layers)
        picks = sorted(
            {n - 1 - round(j * (n - 1) / (keep - 1)) for j in range(keep)} if keep > 1 else {n - 1}
        )
        floor = 0
        for j in picks:
            _lo, hi, i = layers[j]
            out[i] = set_field(zones[i], "vel", f"{floor}..{hi}")
            floor = hi + 1
    return [out[i] for i in sorted(out)]


TUNING: dict[str, float] = {}


def tuned(zones: list[str]) -> list[str]:
    """Zone tunes corrected from tools/packs/classical_tuning.json, where the measured
    pitch of a sample (tools/packs/measure_tuning.py) differs from its root."""
    out = []
    for z in zones:
        path = z.split('"')[1]
        cents = TUNING.get(path)
        if cents is not None and abs(cents) < 60.0:
            # The sample's own deviation from its root, measured raw: the zone's tune
            # becomes its opposite (the SFZ's tune, if any, was a guess at the same), and
            # a sample within 3 cents keeps none.
            if abs(cents) > 3.0:
                z = set_field(z, "tune", f"{-cents:.1f}")
            else:
                z = re.sub(r" tune=\S+", "", z)
        out.append(z)
    return out


def audition_root(row: Row, zones: list[str] | None = None) -> str:
    """Where the browser auditions a row: the middle of its range (at the bottom a tube
    may not speak, and a library's lowest samples are its quietest); an unpitched one on
    the key most of its zones answer (VCSL maps percussion near C4, not on C3)."""
    from packlib import note_name

    keys = [int((field_of(z, "key") or "60").split("..")[0]) for z in zones or []]
    if not row.pitched:
        return note_name(max(set(keys), key=keys.count)) if keys else "C3"
    if keys:  # where the library actually maps it (VCSL's timpani sit at 60..93)
        return note_name((min(keys) + max(keys)) // 2)
    return note_name((midi(row.lo) + midi(row.hi)) // 2)


def sampled_presets() -> tuple[list[Preset], list[str]]:
    import json

    tuning = Path(__file__).resolve().with_name("classical_tuning.json")
    if tuning.is_file():
        TUNING.update(json.loads(tuning.read_text(encoding="utf-8")))
    presets: list[Preset] = []
    missing: list[str] = []
    for row in MATRIX:
        type_, params = row.synth
        synth_params = dict(params)
        fallback = f"{C}{row.name} (Synth)"
        presets.append(
            Preset(
                f"{row.name} (Synth)",
                type_,
                row.category,
                f"{row.section}, synthesized" + (", known weak" if row.known_weak else ""),
                synth_params,
                folder=row.section,
                root=audition_root(row),
                note=(row.note + " " if row.note else "")
                + (
                    "Known weak until a CC0 recording appears."
                    if row.known_weak
                    else "The fallback."
                ),
            )
        )
        if not row.arts:
            continue
        per_art: dict[str, tuple[dict[str, float], list[str]]] = {}
        for art, (library, sfz) in row.arts.items():
            try:
                per_art[art] = import_zones(library, sfz)
            except FileNotFoundError as err:
                missing.append(str(err))
                continue
        if row.layers:
            per_art = {a: (p, thinned(z, row.layers)) for a, (p, z) in per_art.items()}
        # A keyboard's velocity picks its layer as it was played; CC1 crossfades are
        # for the bowed and blown sustains.
        swells = not row.category.startswith("Keys")
        for art, (p, zones) in per_art.items():
            if art in SUSTAINS and swells:
                zones = crossfaded(zones)
                p = {**p, "xfade.source": 1}
            if row.pitched:
                zones = tuned(zones)
            name = row.name if len(row.arts) == 1 else f"{row.name} {art}"
            presets.append(
                Preset(
                    name,
                    "sampler",
                    row.category,
                    f"{row.section}, {art.lower()}, sampled",
                    p,
                    folder=row.section,
                    root=audition_root(row, zones),
                    fallback=fallback,
                    zones=zones,
                    note=f"{art}." + (f" {row.note}" if row.note else ""),
                )
            )
        if len(per_art) > 1:
            first = next(iter(per_art.values()))[0]
            zones = []
            for art, (_p, z) in per_art.items():
                key = ARTICULATION_KEYS[art]
                zs = crossfaded(z) if art in SUSTAINS and swells else z
                zs = tuned(zs) if row.pitched else zs
                zones += [set_field(x, "sw", f"{SWITCHES}:{key}") for x in zs]
            # C0 is the instrument's ordinary sustain, and what plays before a switch is
            # pressed: with no plain Sustain recorded, its vibrato (or non-vibrato, or
            # expressive) sustain answers to C0 as well as to its own key.
            ordinary = next(
                (a for a in ("Vibrato", "Non-Vibrato", "Expressive") if a in per_art), None
            )
            if "Sustain" not in per_art and ordinary is not None:
                zs = crossfaded(per_art[ordinary][1]) if swells else per_art[ordinary][1]
                zs = tuned(zs) if row.pitched else zs
                zones += [
                    set_field(x, "sw", f"{SWITCHES}:{ARTICULATION_KEYS['Sustain']}") for x in zs
                ]
            arts = ", ".join(f"{a} {ARTICULATION_KEYS[a]}" for a in per_art)
            if "Sustain" not in per_art and ordinary is not None:
                arts += f"; C0 plays {ordinary}"
            presets.append(
                Preset(
                    row.name,
                    "sampler",
                    row.category,
                    f"{row.section}, keyswitch, sampled",
                    {**first, "xfade.source": 1 if any(a in SUSTAINS for a in per_art) else 0},
                    folder=row.section,
                    root=audition_root(row, [z for z in zones if "sw=" not in z] or zones),
                    fallback=fallback,
                    zones=zones,
                    note=f"Keyswitches (C0 = 12): {arts}.",
                )
            )
    return presets, missing


# --- templates -----------------------------------------------------------------------------------

#: Default seats (phase_16.md 3), in the -1..1 pan of a channel.
SEATS = {
    "Violin Section": -0.40,
    "Violins II": -0.20,
    "Viola Section": 0.15,
    "Cello Section": 0.35,
    "Contrabass Solo": 0.45,
    "Flute": -0.05,
    "Oboe": 0.05,
    "Clarinet": -0.1,
    "Bassoon": 0.1,
    "French Horn": -0.25,
    "Trumpet": 0.15,
    "Tenor Trombone": 0.35,
    "Tuba": 0.35,
    "Timpani": 0.0,
    "Concert Harp": -0.45,
}

STR = "classical/strings/"
WW = "classical/woodwinds/"
BR = "classical/brass/"
PC = "classical/percussion/"
KY = "classical/keys/"
BD = "classical/band/"
D = midi("D4")
PROG = [[0, 4, 7], [5, 9, 12], [7, 11, 14], [0, 4, 7]]  # I IV V I in D


def chord_tones(index: int, root: int, octave: int, bars: int) -> list:
    tokens = " ".join(f"{PROG[(b // 2) % 4][index] + octave * 12}:32" for b in range(0, bars, 2))
    return line(tokens, root)


def seat_track(sound: str, name: str, notes: list, first: int = 0, bars: int = 8) -> Track:
    return Track(sound, [(first, bars, notes)], name=name)


ORCHESTRA = [
    seat_track(f"{STR}violin-section-sustain.adxpreset", "Violins I", chord_tones(2, D, 0, 8)),
    seat_track(f"{STR}violin-section-sustain.adxpreset", "Violins II", chord_tones(1, D, 0, 8)),
    seat_track(f"{STR}viola-section-sustain.adxpreset", "Violas", chord_tones(0, D, 0, 8)),
    seat_track(f"{STR}cello-section-sustain.adxpreset", "Cellos", chord_tones(0, D, -1, 8)),
    seat_track(f"{STR}contrabass-solo-vibrato.adxpreset", "Basses", chord_tones(0, D, -2, 8)),
    seat_track(
        f"{WW}flute-vibrato.adxpreset",
        "Flutes",
        line("12:4 14:4 16:8 19:4 16:4 14:8 12:16", D, 8),
        0,
    ),
    seat_track(f"{WW}oboe-vibrato.adxpreset", "Oboes", line("7:16 9:16", D, 8)),
    seat_track(f"{WW}clarinet-sustain.adxpreset", "Clarinets", line("4:16 5:16", D, 8)),
    seat_track(f"{WW}bassoon-sustain.adxpreset", "Bassoons", chord_tones(0, D, -1, 8)),
    seat_track(f"{BR}french-horn-sustain.adxpreset", "Horns", chord_tones(1, D, -1, 8)),
    seat_track(f"{BR}trumpet-sustain.adxpreset", "Trumpets", line("-:48 7:8 12:8", D, 8)),
    seat_track(f"{BR}tenor-trombone-sustain.adxpreset", "Trombones", chord_tones(0, D, -1, 8)),
    seat_track(f"{BR}tuba-sustain.adxpreset", "Tuba", chord_tones(0, D, -2, 8)),
    seat_track(f"{PC}timpani-sustain.adxpreset", "Timpani", line("-:60 0:2 0:2", D - 12, 8)),
    seat_track(
        f"{STR}concert-harp.adxpreset", "Harp", line("0 4 7 12 16 19 24 19 16 12 7 4", D - 12, 8)
    ),
]
ORCHESTRA_PANS = {
    "Violins I": -0.40,
    "Violins II": -0.20,
    "Violas": 0.15,
    "Cellos": 0.35,
    "Basses": 0.45,
    "Flutes": -0.05,
    "Oboes": 0.05,
    "Clarinets": -0.1,
    "Bassoons": 0.1,
    "Horns": -0.25,
    "Trumpets": 0.15,
    "Trombones": 0.35,
    "Tuba": 0.35,
    "Timpani": 0.0,
    "Harp": -0.45,
}


def with_pans(song: Song, pans: dict[str, float]) -> Song:
    """Writes each named channel's PAN into the saved file (the Song builder puts
    channels at centre)."""
    original = song.write

    def write(path: Path, comment: str) -> Path:
        out = original(path, comment)
        text = out.read_text(encoding="utf-8")
        for name, pan in pans.items():
            text = re.sub(
                rf"(\[CHANNEL {re.escape(name)}\]\n(?:(?!^\[).*\n)*?)PAN=\S+",
                rf"\g<1>PAN={pan:g}",
                text,
                flags=re.M,
            )
        out.write_text(text, encoding="utf-8", newline="\n")
        return out

    song.write = write  # type: ignore[method-assign]
    return song


TEMPLATES = [
    with_pans(
        Song("full_orchestra", 72, ORCHESTRA, note="Every section on its seat (phase_16.md 3)."),
        ORCHESTRA_PANS,
    ),
    Song("chamber_strings", 80, ORCHESTRA[:5]),
    Song(
        "string_quartet",
        80,
        [
            seat_track(f"{STR}violin-solo-vibrato.adxpreset", "Violin I", chord_tones(2, D, 0, 8)),
            seat_track(f"{STR}violin-solo-vibrato.adxpreset", "Violin II", chord_tones(1, D, 0, 8)),
            seat_track(f"{STR}viola-section-sustain.adxpreset", "Viola", chord_tones(0, D, 0, 8)),
            seat_track(f"{STR}cello-solo-synth.adxpreset", "Cello", chord_tones(0, D, -1, 8)),
        ],
    ),
    Song(
        "concert_band",
        96,
        [
            seat_track(f"{WW}flute-vibrato.adxpreset", "Flutes", line("12:4 14:4 16:8", D, 8)),
            seat_track(f"{WW}clarinet-sustain.adxpreset", "Clarinets", chord_tones(1, D, 0, 8)),
            seat_track(f"{BD}tenor-sax-vibrato.adxpreset", "Saxes", chord_tones(0, D, -1, 8)),
            seat_track(f"{BR}trumpet-sustain.adxpreset", "Trumpets", chord_tones(2, D, 0, 8)),
            seat_track(f"{BD}sousaphone-sustain.adxpreset", "Sousaphone", chord_tones(0, D, -2, 8)),
            seat_track(
                f"{BD}marching-snare.adxpreset", "Snare", drums({60: "x.x.x.xxx.x.x.x."}, 8)
            ),
        ],
    ),
    Song(
        "marching_band",
        112,
        [
            seat_track(
                f"{BD}marching-snare.adxpreset", "Snare", drums({60: "x.xxx.x.x.xxxxx."}, 8)
            ),
            seat_track(
                f"{BD}marching-tenors.adxpreset", "Tenors", drums({60: "x...x.x.x...x.x."}, 8)
            ),
            seat_track(
                f"{BD}marching-bass-drum.adxpreset",
                "Bass Drum",
                drums(
                    {
                        60: "x.......x.......",
                    },
                    8,
                ),
            ),
            seat_track(
                f"{BR}trumpet-staccato.adxpreset", "Trumpets", line("0:2 0:2 4:2 7:2 12:8", D, 8)
            ),
            seat_track(f"{BD}bell-lyre.adxpreset", "Bells", line("12:4 16:4 19:8", D + 12, 8)),
        ],
    ),
    Song(
        "big_band",
        132,
        [
            seat_track(
                f"{BD}tenor-sax-vibrato.adxpreset", "Saxes", line("0:2 3:2 5:2 7:6 -:4", D, 8)
            ),
            seat_track(
                f"{BR}trumpet-sustain.adxpreset", "Trumpets", line("-:8 7:2 10:2 12:4", D, 8)
            ),
            seat_track(
                f"{BR}tenor-trombone-sustain.adxpreset", "Trombones", chord_tones(0, D, -1, 8)
            ),
            seat_track(
                f"{BD}upright-jazz-bass.adxpreset", "Bass", line("0:4 4:4 7:4 9:4", D - 24, 8)
            ),
            seat_track(
                "core/kits/acoustic-studio-kit.adxrack",
                "Drums",
                drums({51: "x..x.x..x..x.x..", 36: "x.......x.......", 38: "....x.......x..."}, 8),
            ),
        ],
    ),
    Song(
        "rock_band",
        120,
        [
            seat_track(
                "core/kits/acoustic-studio-kit.adxrack",
                "Drums",
                drums({36: "x.......x.x.....", 38: "....x.......x...", 42: "x.x.x.x.x.x.x.x."}, 8),
            ),
            seat_track(
                f"{BD}../guitars/electric-guitar-crunch.adxrack",
                "Guitar",
                line("0,7:4 -:4 5,12:4 3,10:4", midi("E2"), 8),
            ),
            seat_track(
                f"{BD}bass-guitar-pick.adxpreset",
                "Bass",
                line("0:2 0:2 0:2 0:2 5:2 5:2 3:2 3:2", midi("E1"), 8),
            ),
            seat_track(f"{BD}../keys/hammond.adxrack", "Organ", chord_tones(0, midi("E3"), 0, 8)),
        ],
    ),
    Song(
        "jazz_trio",
        120,
        [
            seat_track(
                f"{KY}steinway-b.adxpreset",
                "Piano",
                line("0,4,11:4 -:4 2,5,9:4 -:4", midi("C4"), 8),
            ),
            seat_track(
                f"{BD}upright-jazz-bass.adxpreset", "Bass", line("0:4 2:4 4:4 7:4", midi("C2"), 8)
            ),
            seat_track(
                "core/kits/acoustic-studio-kit.adxrack",
                "Drums",
                drums({51: "x..x.x..x..x.x..", 44: "....x.......x..."}, 8),
            ),
        ],
    ),
]
DEMO = with_pans(
    Song(
        "classical_demo",
        72,
        ORCHESTRA,
        note="The Full Orchestra template: every section on its seat.",
    ),
    ORCHESTRA_PANS,
)

README = """# classical

The Phase 16 pack (plans/phase_16.md): every instrument of the symphony orchestra, the
concert and marching band and the rock/jazz band. Each instrument uses the most
realistic source available - VSCO 2 CE and VCSL (CC0), Salamander Grand V3 (CC BY 3.0,
credit Alexander Holm) - and every one has a synthesized `(Synth)` fallback, so it never
plays silence. Instruments no CC0 library records (English horn, contrabassoon, bari
sax, cornet, euphonium, mellophone, celesta, ...) are synthesized and tagged
"known weak".

Multi-articulation presets share one keyswitch map from C0 (key 12): Sustain 12,
Staccato 13, Pizzicato 14, Tremolo 15, Mute 16, Non-Vibrato 17, Spiccato 18, Vibrato 19,
Harmon Mute 20, Straight Mute 21, Expressive 22, Roll 23. Each articulation also ships
as its own preset. Sustains crossfade on `dynamics` (CC1); shorts follow velocity.

Built by `tools/packs/build_classical.py`; the files here are its output.
"""


def copy_irs() -> None:
    import shutil

    src = REPO / "docs" / "examples" / "generated" / "irs"
    dst = REPO / "engine" / "preset" / "packs" / ID / "irs"
    dst.mkdir(parents=True, exist_ok=True)
    for name in [*STAGE.values(), "room-small.wav", "cab-2x12.wav", "cab-4x12.wav"]:
        shutil.copy2(src / name, dst / name)


def make_pack() -> Pack:
    presets, missing = sampled_presets()
    if missing:
        raise SystemExit(
            "libraries missing (fetch_libraries.py fetch vsco2ce vcsl salamander):\n"
            + "\n".join(missing)
        )
    # The band's rows of the matrix sit beside the band's own synthesized instruments.
    return Pack(
        ID,
        "Classical",
        PLAN,
        "the orchestra, concert and marching band, rock and jazz band; articulations, "
        "sections, seating, orchestral templates.",
        requires=["core"],
        libraries=["vsco2ce", "vcsl", "salamander", "iowamis"],
        licence="CC0-1.0",
        assets=[
            'ASSET "lib://vsco2ce/" licence=CC0-1.0 redistributable=yes credit="Versilian Studios"',
            'ASSET "lib://vcsl/" licence=CC0-1.0 redistributable=yes credit="Versilian Studios"',
            'ASSET "lib://salamander/" licence=CC-BY-3.0 redistributable=yes '
            'credit="Alexander Holm"',
            'ASSET "lib://iowamis/" licence=Iowa-MIS-unrestricted redistributable=no '
            'credit="University of Iowa Electronic Music Studios"',
        ],
        presets=presets
        + [
            Preset(
                p.name,
                p.type,
                p.category,
                p.tags,
                p.params,
                folder=p.folder or "band",
                root=p.root,
                note=p.note,
            )
            for p in BAND_PRESETS
        ],
        racks=BAND_RACKS,
        chains=CHAINS,
        templates=TEMPLATES,
        demo=DEMO,
        readme=README,
    )


if __name__ == "__main__":
    copy_irs()
    if "--check" in sys.argv:
        # The tables alone, without importing a library.
        MATRIX_NAMES = [r.name for r in MATRIX]
        assert len(MATRIX_NAMES) == len(set(MATRIX_NAMES))
    pack = make_pack()
    _ = slug
    sys.exit(main(pack))
