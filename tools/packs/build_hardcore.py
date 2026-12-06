"""Writes the `hardcore` pack (phase_15.md): a kick for every hard-dance style, each as
a live rack and as its Kick Lab sampler, then leads, screeches, hoovers, pianos,
basslines, FX and the bus and master chains, ten templates and the demo.

    python tools/packs/build_hardcore.py [--calibrate] [--check] [--lab]

--lab renders every kick through tools/packs/kick_lab.py (E1..E2) into the
library store's rendered/hardcore/ folder, writes each `<kick> (Lab)` preset, and records
the renders' SHA-256 in kicks/lab/renders.sha256. Without --lab the committed Lab
presets are kept as they are; on a machine without the renders they play their
synthesized fallback.
"""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from packlib import (
    PACKS,
    Chain,
    Layer,
    Pack,
    Pattern,
    Preset,
    Rack,
    Sampled,
    Song,
    Track,
    calibrate,
    line,
    main,
    midi,
    slug,
)

ID = "hardcore"
PLAN = "phase_15.md"
H = f"{ID}/"

# --- 4.1 kicks ----------------------------------------------------------------------------
# The skeleton of 4.1: click, punch and tail layers into EQ -> stage 1 -> EQ -> stage 2 ->
# EQ -> light OTT -> soft clip (glue) -> limiter. Macros by the Drums slots (taxonomy):
# Pitch (the tail's pitch punch), Decay (tail length), Punch (punch time), Drive (both
# stages), Tone (EQ 2's boost), Body (the sub shelf).


def tail(amount: float, time: float, decay: float, wave: int = 0, **extra: float) -> Layer:
    params = {
        "osc1.wave": wave,
        "osc2.level": 0,
        "pitchEnv.amount": amount,
        "pitchEnv.time": time,
        "env.attack": 0.001,
        "env.decay": decay,
        "env.sustain": 0,
        "env.release": 0.04,
        "filter.type": 1,
        "filter.cutoff": 20000,
        **extra,
    }
    return Layer("tail", type="va", params=params)


def punch(decay: float = 0.08, drop: float = 30, time: float = 0.035, tune: float = 0) -> Layer:
    """The 80-200 Hz sweep. DrumSynth does not follow the key, so it is kept short (0.08 s)
    and the keyed tail is what is heard as the note (kick_lab_per_key_tuning)."""
    return Layer(
        "punch",
        type="drumsynth",
        gain=-4,
        params={
            "model": 0,
            "character": 1,
            "pitchDrop": drop,
            "pitchTime": time,
            "decay": decay,
            "tune": tune,
            "click": 0.6,
        },
        # Its band only (4.1's 80-200 Hz): DrumSynth's body ends near 50 Hz whatever the
        # key, and below 90 Hz it would pull the tuned tail sharp.
        slots=["ParametricEq band1.type=4 band1.freq=90 band1.q=0.9"],
    )


def click(gain: float = -8, tone: float = 0.8) -> Layer:
    return Layer(
        "click",
        type="drumsynth",
        gain=gain,
        params={"model": 0, "click": 1, "decay": 0.01, "pitchDrop": 0, "tone": tone, "sub": 0},
        slots=["ParametricEq band1.type=4 band1.freq=1000 band1.q=0.9"],
    )


def stages(
    s1: str, s2: str, boost: float = 9, tone_hz: float = 700, ott: float = 0.2, hp_q: float = 0
) -> list[str]:
    # hp_q: the 30 Hz high-pass's Q when not the default 0.707. Raw Kick's is 0.5: at 0.707
    # the high-pass, ahead of two hard clips, left its tail 5.2 cents sharp at G1 in the
    # 0.1 s the tuning test reads (STATE.md P15-2); with no chain it is within 0.1 cent.
    q = f" band1.q={hp_q:g}" if hp_q else ""
    return [
        f"ParametricEq band1.type=4 band1.freq=30{q} band2.type=1 band2.freq=700 "
        f"band2.gain={boost:g} band2.q=1 band3.type=1 band3.freq=170 band3.gain=-4 band3.q=1.2",
        s1,
        f"ParametricEq band1.type=6 band1.freq=1800 band1.q=4 band2.type=1 band2.freq={tone_hz:g} "
        "band2.gain=6 band2.q=1",
        s2,
        "ParametricEq band1.type=3 band1.freq=8000 band1.gain=-3 band2.type=2 band2.freq=60 "
        "band2.gain=0",
        f"OTT depth={ott:g}",
        "Clipper mode=0 drive=3 ceiling=-1",
        "Limiter ceiling=-0.5",
    ]


def kick_macros(amount: float, time: float, decay: float, d1: str, d2: str) -> dict[str, list[str]]:
    return {
        "Pitch": [
            f"layer.tail.pitchEnv.amount range={amount * 0.6:.3g}..{min(48, amount * 1.3):.3g}"
        ],
        "Decay": [f"layer.tail.env.decay range={decay * 0.5:.3g}..{decay * 1.6:.3g}"],
        "Punch": [f"layer.tail.pitchEnv.time range={time * 0.5:.3g}..{min(2, time * 2):.3g}"],
        "Drive": [f"chain.2.drive range={d1}", f"chain.4.drive range={d2}"],
        "Tone": ["chain.3.band2.freq range=400..1400 curve=exponential(0.5)"],
        "Body": ["chain.5.band2.gain range=-6..6"],
    }


KICKS: list[tuple[str, str, int, Rack]] = []  # (style, root, tempo, rack)


def kick(
    name: str,
    style: str,
    layers: list[Layer],
    chain: list[str],
    macros: dict[str, list[str]],
    tempo: int,
    root: str = "F1",
    note: str = "",
) -> Rack:
    rack = Rack(
        name,
        "Drums/Kick",
        f"kick, {style}, hardstyle",
        layers,
        chain,
        macros=macros,
        root=root,
        tempo=tempo,
        folder="kicks",
        note=note,
    )
    KICKS.append((style, root, tempo, rack))
    return rack


SOFT_10 = "Clipper mode=0 drive=10"
OD = "Overdrive drive={d} tone=6000 tightness=60 mode=1 level=-18".format
HARD = "Clipper mode=1 drive={d}".format

RACKS: list[Rack] = [
    kick(
        "Euphoric Kick",
        "euphoric",
        [click(), punch(), tail(31, 0.04, 0.28)],
        stages(SOFT_10, OD(d=12)),
        kick_macros(31, 0.04, 0.28, "4..18", "6..20"),
        150,
    ),
    kick(
        "Euphoric Kick Long",
        "euphoric",
        [click(), punch(), tail(31, 0.04, 0.42)],
        stages(SOFT_10, OD(d=12)),
        kick_macros(31, 0.04, 0.42, "4..18", "6..20"),
        150,
    ),
    kick(
        "Raw Kick",
        "raw",
        [click(-6), punch(0.09), tail(36, 0.045, 0.4, wave=3)],
        stages(HARD(d=18), HARD(d=14), boost=9, hp_q=0.5),
        kick_macros(36, 0.045, 0.4, "10..28", "8..24"),
        157,
    ),
    kick(
        "Raw Kick Long",
        "raw",
        [click(-6), punch(0.09), tail(36, 0.045, 0.55, wave=3)],
        [*stages(HARD(d=18), HARD(d=14)), "Resonator voices=1 note1=12 feedback=0.85 mix=0.15"],
        kick_macros(36, 0.045, 0.55, "10..28", "8..24"),
        157,
        note="A one-voice resonator an octave up gives the raw kick's ring.",
    ),
    kick(
        "Zaag Kick",
        "raw",
        [click(-6), punch(0.08), tail(34, 0.04, 0.42, wave=1, **{"filter.cutoff": 2000})],
        [
            *stages(HARD(d=16), HARD(d=10)),
            "Shaper drive=6 knot2=-0.8 knot3=-0.8 knot5=0.8 knot6=0.8",
        ],
        kick_macros(34, 0.04, 0.42, "8..26", "4..20"),
        157,
        note="A saw tail, low-passed: the zaag kick.",
    ),
    kick(
        "Gated Kick",
        "raw",
        [click(-6), punch(0.09), tail(36, 0.045, 0.5, wave=3)],
        [*stages(HARD(d=18), HARD(d=14)), "Gate threshold=-24 hold=120 release=8 range=-80"],
        kick_macros(36, 0.045, 0.5, "10..28", "8..24"),
        157,
        note="Its tail chopped by a gate held about an eighth at 157 BPM.",
    ),
    kick(
        "Tok Kick",
        "early",
        [click(-2, 0.95), punch(0.09, 34, 0.03), tail(28, 0.035, 0.16)],
        stages(SOFT_10, OD(d=10), boost=6, tone_hz=1200),
        kick_macros(28, 0.035, 0.12, "4..16", "4..18"),
        145,
    ),
    kick(
        "UK Hardcore Kick",
        "uk",
        [click(-6), punch(0.08), tail(28, 0.025, 0.2)],
        stages(SOFT_10, OD(d=18)),
        kick_macros(28, 0.025, 0.2, "4..16", "8..26"),
        172,
    ),
    kick(
        "Happy Hardcore Kick",
        "happy",
        [click(-3, 0.95), punch(0.08), tail(28, 0.025, 0.2)],
        stages(SOFT_10, "Clipper mode=0 drive=12"),
        kick_macros(28, 0.025, 0.2, "4..16", "6..20"),
        175,
    ),
    kick(
        "Uptempo Kick",
        "uptempo",
        [click(-6), punch(0.07), tail(34, 0.03, 0.15)],
        [*stages(HARD(d=24), HARD(d=24)), "Distortion drive=20"],
        kick_macros(34, 0.03, 0.15, "14..36", "14..36"),
        200,
    ),
    kick(
        "Gabber Kick",
        "gabber",
        [Layer("tail", "core/909 Kick", params={"decay": 0.35})],
        [
            "Overdrive drive=36 tone=5000 tightness=40 mode=1 level=-20",
            "ParametricEq band1.type=1 band1.freq=200 band1.gain=10 band2.type=1 band2.freq=1500 "
            "band2.gain=-6",
            "Overdrive drive=24 tone=6000 tightness=60 mode=1 level=-18",
            "Limiter ceiling=-0.5",
        ],
        {
            "Decay": ["layer.tail.decay range=0.15..0.6"],
            "Drive": ["chain.1.drive range=18..44", "chain.3.drive range=12..36"],
            "Tone": ["chain.2.band1.freq range=120..400"],
        },
        180,
        root="C2",
        note="The 909 into distortion, twice.",
    ),
    kick(
        "Frenchcore Kick",
        "frenchcore",
        [
            punch(0.08),
            tail(30, 0.03, 0.18),
            # The resonance: a keyed sine ringing past the tail. A Resonator slot would ring
            # at its own fixed note, not the key's (phase_15.md 12, correction 3).
            Layer(
                "resonance",
                type="va",
                gain=-10,
                params={
                    "osc1.wave": 0,
                    "osc2.level": 0,
                    "env.attack": 0.002,
                    "env.decay": 0.4,
                    "env.sustain": 0,
                    "filter.drive": 2,
                },
            ),
        ],
        [*stages(HARD(d=20), "Shaper drive=10 knot2=-0.9 knot6=0.9"), "OTT depth=0.3"],
        kick_macros(30, 0.03, 0.18, "10..30", "4..20"),
        198,
        note="Three layers named as frenchcore kicks are sold: punch, tail, resonance.",
    ),
    kick(
        "Hardtekk Kick",
        "tekk",
        [click(-8), punch(0.15, 28, 0.03, tune=5), tail(24, 0.025, 0.16)],
        stages("Clipper mode=0 drive=4", OD(d=6), boost=5),
        kick_macros(24, 0.025, 0.16, "0..10", "0..12"),
        165,
        note="A higher, DnB-style punch and little clipping: room for the tekk bass.",
    ),
    kick(
        "Jumpstyle Kick",
        "jumpstyle",
        [Layer("tail", "core/909 Kick", params={"decay": 0.3})],
        ["Overdrive drive=10 tone=6000 level=-14", "Limiter ceiling=-0.5"],
        {"Decay": ["layer.tail.decay range=0.15..0.5"], "Drive": ["chain.1.drive range=4..20"]},
        145,
        root="C2",
    ),
    kick(
        "Hard Dance Kick",
        "hard dance",
        [click(), punch(), tail(30, 0.035, 0.25)],
        stages(SOFT_10, OD(d=14)),
        kick_macros(30, 0.035, 0.25, "4..18", "6..22"),
        150,
    ),
]
# The reverse bass: the early style's off-beat "tok" partner. A plucky saw, high-passed
# above the kick's sub, boosted at 700, clipped and shaped, a little wide.
RACKS.append(
    Rack(
        "Reverse Bass",
        "Bass/Synth",
        "reverse bass, early hardstyle, offbeat",
        [
            Layer(
                "saw",
                type="va",
                params={
                    "osc1.wave": 1,
                    "osc2.level": 0,
                    "env.attack": 0.001,
                    "env.decay": 0.18,
                    "env.sustain": 0,
                    "env.release": 0.05,
                },
            )
        ],
        [
            "ParametricEq band1.type=4 band1.freq=80 band2.type=1 band2.freq=700 band2.gain=8",
            "Clipper mode=1 drive=10",
            "Shaper drive=6 knot3=-0.2 knot5=0.2",
            "StereoImager width=1.3 lowWidth=0 crossover=150",
        ],
        macros={
            "Drive": ["chain.2.drive range=0..20"],
            "Decay": ["layer.saw.env.decay range=0.08..0.4"],
        },
        root="F2",
        tempo=145,
        folder="kicks",
    )
)

# --- 4.2 leads and screeches -----------------------------------------------------------------

EUPH_SAW = {
    "osc1.wave": 1,
    "osc2.wave": 1,
    "osc2.fine": 0,
    "osc2.level": 1,
    "unison.voices": 8,
    "unison.detune": 34,
    "unison.spread": 0.9,
    "lfo1.sync": 6,
    "mod.1.source": 3,
    "mod.1.dest": 10,
    "mod.1.amount": 0.0875,  # +-35 % of detune: the "wobble" (detune is 4 at 1)
    "pitchEnv.amount": 2,
    "pitchEnv.time": 0.025,
    "filter.type": 1,
    "filter.cutoff": 12000,
    "env.attack": 0.003,
    "env.decay": 0.5,
    "env.sustain": 0.9,
    "env.release": 0.3,
    "voice.mode": 2,
    "glide": 0.02,
}
LAYER_GLUE = ["Compressor threshold=-16 ratio=4 attack=3 release=60", "Clipper mode=0 drive=4"]
EUPH_CHAIN = ["ParametricEq band1.type=4 band1.freq=120", "OTT depth=0.3"]
# Ducked from the kick: a rack holds no kick to key from (key=rack would key the lead
# itself), so the returns pump on the beat with a tempo-locked VolumeShaper, which the
# plan allows (phase_15.md 12, correction 2).
PUMP = "VolumeShaper length=2 shape=0 depth=0.9"
DUCKED = {
    "reverb": (-10.0, ["Hall size=0.8 decay=3", PUMP]),
    "delay": (-14.0, ["Delay sync=7 feedback=0.35", PUMP]),
}


def euphoric(params: dict[str, float]) -> list[Layer]:
    return [
        Layer("saw", type="va", params=params, slots=LAYER_GLUE),
        Layer(
            "air",
            type="va",
            gain=-9,
            params={**params, "osc1.octave": 1, "osc2.octave": 1},
            slots=LAYER_GLUE,
        ),
        Layer(
            "noise",
            type="va",
            gain=-18,
            params={
                "osc1.level": 0,
                "osc2.level": 0,
                "noise.level": 1,
                "filter.type": 3,
                "filter.cutoff": 3000,
                "filter.envAmount": 2,
                "filterEnv.decay": 0.2,
                "env.sustain": params["env.sustain"],
                "env.decay": params["env.decay"],
                "env.release": params["env.release"],
            },
        ),
    ]


LEAD_MACROS = {
    "Brightness": [
        "layer.saw.filter.cutoff range=2000..16000 curve=exponential(0.4)",
        "layer.air.filter.cutoff range=2000..16000 curve=exponential(0.4)",
    ],
    "Detune": ["layer.saw.unison.detune range=15..60", "layer.air.unison.detune range=15..60"],
}

SCREECH = {
    "osc1.wave": 1,
    "osc2.wave": 1,
    "osc2.level": 1,
    "osc2.fine": 0,
    "unison.voices": 6,
    "unison.detune": 25,
    "lfo1.rate": 20,
    "lfo1.sync": 0,
    "mod.1.source": 3,
    "mod.1.dest": 1,
    "mod.1.amount": 0.15 / 48 * 12,  # +-0.15 of coarse pitch: about 0.04 of the 48 st span
    "filter.type": 1,
    "filter.cutoff": 6000,
    "env.attack": 0.003,
    "env.sustain": 1,
    "env.release": 0.15,
    "voice.mode": 2,
    "glide": 0.03,
}
SCREECH_CHAIN = [
    "Filter type=7 cutoff=1200 resonance=0.5 lfo.rate=3 lfo.depth=1.5",
    "Resonator voices=2 note1=0 note2=12 feedback=0.7 mix=0.3",
    "Clipper mode=1 drive=16",
    "Shaper drive=8 knot2=-0.9 knot6=0.9",
    "OTT depth=0.5",
]
SCREECH_MACROS = {
    "Brightness": ["layer.saw.filter.cutoff range=1500..12000 curve=exponential(0.4)"],
    "Vibrato": ["layer.saw.mod.1.amount range=0..0.08"],
    "Drive": ["chain.3.drive range=6..30"],
}

HOOVER_A = {
    "osc1.wave": 1,
    "osc2.wave": 4,
    "osc2.level": 0.9,
    "osc2.fine": 0,
    "osc2.pulseWidth": 0.5,
    "lfo2.rate": 6.5,
    "lfo2.target": 5,
    "lfo2.depth": 0.6,
    "pitchEnv.amount": -12,
    "pitchEnv.time": 0.18,
    "filter.type": 0,
    "filter.cutoff": 3500,
    "filter.resonance": 0.4,
    "env.attack": 0.005,
    "env.sustain": 0.9,
    "env.release": 0.3,
    "voice.mode": 2,
    "glide": 0.05,
}
HOOVER_B = {
    **HOOVER_A,
    "osc2.wave": 1,
    "osc1.fine": -20,
    "osc2.fine": 20,
    "lfo2.depth": 0,
}


def hoover_layers(params: dict[str, float]) -> list[Layer]:
    return [
        Layer("low", type="va", gain=-4, params={**params, "osc1.octave": -1, "osc2.octave": -1}),
        Layer("mid", type="va", params=params),
        Layer("high", type="va", gain=-6, params={**params, "osc1.octave": 1, "osc2.octave": 1}),
    ]


HOOVER_CHAIN = ["Ensemble voices=4 mode=2 rate=0.8 depth=0.8 width=1"]
HOOVER_SPACE = {"space": (-12.0, ["Hall size=0.7 decay=2.5"])}
HOOVER_MACROS = {
    "Brightness": [
        f"layer.{n}.filter.cutoff range=1200..9000 curve=exponential(0.4)"
        for n in ("low", "mid", "high")
    ],
    "Vibrato": [f"layer.{n}.lfo2.rate range=2..12" for n in ("low", "mid", "high")],
}

RACKS += [
    Rack(
        "Euphoric Lead",
        "Lead",
        "euphoric, supersaw, hardstyle",
        euphoric(EUPH_SAW),
        EUPH_CHAIN,
        DUCKED,
        LEAD_MACROS,
        root="C4",
        tempo=150,
        folder="leads",
    ),
    Rack(
        "Euphoric Pluck",
        "Pluck",
        "euphoric, pluck",
        euphoric(
            {
                **EUPH_SAW,
                "env.decay": 0.2,
                "env.sustain": 0,
                "filter.envAmount": 4,
                "filterEnv.decay": 0.2,
                "filter.cutoff": 3000,
            }
        ),
        EUPH_CHAIN,
        DUCKED,
        {"Brightness": LEAD_MACROS["Brightness"]},
        root="C4",
        tempo=150,
        folder="leads",
    ),
    Rack(
        "Euphoric Chords",
        "Lead",
        "euphoric, chords",
        euphoric({**EUPH_SAW, "unison.voices": 6, "voice.mode": 0}),
        EUPH_CHAIN,
        DUCKED,
        LEAD_MACROS,
        root="C4",
        tempo=150,
        folder="leads",
    ),
    Rack(
        "Euphoric Pad",
        "Pad",
        "euphoric, pad",
        euphoric(
            {
                **EUPH_SAW,
                "env.attack": 0.8,
                "filter.cutoff": 3000,
                "voice.mode": 0,
                "env.release": 1.5,
            }
        ),
        EUPH_CHAIN,
        {"space": (-6.0, ["Hall size=1 decay=6"])},
        {"Brightness": LEAD_MACROS["Brightness"]},
        root="C3",
        tempo=150,
        folder="leads",
    ),
    Rack(
        "Happy Supersaw Stab",
        "Lead",
        "happy hardcore, supersaw, stab",
        euphoric(
            {
                **EUPH_SAW,
                "env.decay": 0.15,
                "env.sustain": 0.2,
                "filter.cutoff": 16000,
                "voice.mode": 0,
            }
        ),
        EUPH_CHAIN,
        DUCKED,
        LEAD_MACROS,
        root="C4",
        tempo=175,
        folder="leads",
    ),
    Rack(
        "Rawstyle Screech",
        "Lead",
        "screech, rawstyle, distorted",
        [Layer("saw", type="va", params=SCREECH)],
        SCREECH_CHAIN,
        macros=SCREECH_MACROS,
        root="C4",
        tempo=157,
        folder="leads",
    ),
    Rack(
        "Air Screech",
        "Lead",
        "screech, airy",
        [Layer("saw", type="va", params=SCREECH)],
        [*SCREECH_CHAIN, "Filter type=3 cutoff=900"],
        {"space": (-10.0, ["Hall size=0.6 decay=2"])},
        SCREECH_MACROS,
        root="C4",
        tempo=157,
        folder="leads",
    ),
    Rack(
        "Pitch-Dive Screech",
        "Lead",
        "screech, pitch dive",
        [
            Layer(
                "saw",
                type="va",
                params={**SCREECH, "pitchEnv.amount": 12, "pitchEnv.time": 0.3, "glide": 0.08},
            )
        ],
        SCREECH_CHAIN,
        macros=SCREECH_MACROS,
        root="C4",
        tempo=157,
        folder="leads",
        note="It starts an octave up and dives onto the note over 0.3 s.",
    ),
    Rack(
        "FM Screech",
        "Lead",
        "screech, fm",
        [
            Layer(
                "fm",
                type="fm",
                params={
                    "algorithm": 1,
                    "feedback": 0.6,
                    "op1.sustain": 1,
                    "op2.ratio": 1.5,
                    "op2.level": 0.7,
                    "op2.sustain": 0.8,
                    "lfo1.rate": 20,
                    "mod.1.source": 3,
                    "mod.1.dest": 1,
                    "mod.1.amount": 0.004,
                    "mod.2.source": 1,
                    "mod.2.dest": 14,
                    "mod.2.amount": 0.3,
                    "voice.mode": 2,
                },
            )
        ],
        ["Clipper mode=1 drive=12", "FormantFilter vowelA=0 vowelB=1 lfoRate=6 lfoDepth=1 set=1"],
        root="C4",
        tempo=157,
        folder="leads",
    ),
    Rack(
        "Laser",
        "Lead",
        "laser, pitch",
        [
            Layer(
                "saw",
                type="va",
                params={
                    "osc1.wave": 1,
                    "osc2.level": 0,
                    "pitchEnv.amount": 36,
                    "pitchEnv.time": 0.1,
                    "env.sustain": 0.6,
                },
            )
        ],
        ["Delay sync=2 feedback=0.35 mix=0.3"],
        {"space": (-12.0, ["Hall size=0.6 decay=2"])},
        root="C4",
        folder="leads",
    ),
    Rack(
        "Hoover (Juno A)",
        "Lead",
        "hoover, juno, pwm",
        hoover_layers(HOOVER_A),
        HOOVER_CHAIN,
        HOOVER_SPACE,
        HOOVER_MACROS,
        root="C3",
        tempo=172,
        folder="leads",
        note="Saw times pulse (the PWM saw), pulse width at 6.5 Hz.",
    ),
    Rack(
        "Hoover (Juno B)",
        "Lead",
        "hoover, juno, detuned",
        hoover_layers(HOOVER_B),
        HOOVER_CHAIN,
        HOOVER_SPACE,
        {"Brightness": HOOVER_MACROS["Brightness"]},
        root="C3",
        tempo=172,
        folder="leads",
        note="Two counter-detuned saws: the other reading of the Juno's PWM saw.",
    ),
    Rack(
        "Hoover Heavy",
        "Lead",
        "hoover, heavy, sine layer",
        [
            *hoover_layers(HOOVER_A),
            Layer(
                "sine",
                type="va",
                gain=-6,
                params={
                    "osc1.wave": 0,
                    "osc2.level": 0,
                    "osc1.octave": -1,
                    "pitchEnv.amount": -12,
                    "pitchEnv.time": 0.18,
                    "env.sustain": 1,
                    "voice.mode": 2,
                },
            ),
        ],
        HOOVER_CHAIN,
        HOOVER_SPACE,
        HOOVER_MACROS,
        root="C3",
        tempo=172,
        folder="leads",
    ),
    Rack(
        "Mentasm Stab",
        "Lead",
        "mentasm, rave, stab",
        hoover_layers(
            {
                **HOOVER_A,
                "pitchEnv.amount": 5,
                "pitchEnv.time": 0.04,
                "env.decay": 0.3,
                "env.sustain": 0.2,
                "voice.mode": 0,
            }
        ),
        HOOVER_CHAIN,
        HOOVER_SPACE,
        {"Brightness": HOOVER_MACROS["Brightness"]},
        root="C3",
        tempo=145,
        folder="leads",
    ),
    Rack(
        "Rave Organ Stab",
        "Keys/Organ",
        "rave, organ, stab",
        [
            Layer(
                "organ",
                type="additive",
                params={
                    **{f"harmonic.{n}": 0 for n in range(1, 25)},
                    "harmonic.1": 1,
                    "harmonic.2": 0.8,
                    "harmonic.3": 0.6,
                    "harmonic.4": 0.5,
                    "harmonic.6": 0.4,
                    "harmonic.8": 0.3,
                    "env.attack": 0.001,
                    "env.decay": 0.25,
                    "env.sustain": 0,
                    "env.release": 0.1,
                },
            )
        ],
        ["Rotary speed=1 drive=4"],
        {"space": (-14.0, ["Hall size=0.4 decay=1"])},
        root="C4",
        tempo=145,
        folder="leads",
    ),
    Rack(
        "Chip Lead",
        "Lead",
        "chip, happy hardcore, pulse",
        [
            Layer(
                "saw",
                type="va",
                params={
                    "osc1.wave": 4,
                    "osc1.pulseWidth": 0.25,
                    "osc2.level": 0,
                    "lfo1.target": 1,
                    "lfo1.sync": 4,
                    "lfo1.delay": 0.25,
                    "lfo1.depth": 0.02,
                    "env.sustain": 0.8,
                },
            )
        ],
        ["Delay sync=4 feedback=0.3 mix=0.25"],
        root="C5",
        tempo=175,
        folder="leads",
    ),
    Rack(
        "Jumpstyle Square",
        "Lead",
        "jumpstyle, square",
        [
            Layer(
                "saw",
                type="va",
                params={
                    "osc1.wave": 2,
                    "osc2.wave": 2,
                    "osc2.level": 1,
                    "osc2.fine": 8,
                    "unison.voices": 2,
                    "filter.type": 1,
                    "filter.cutoff": 3000,
                    "env.sustain": 0.8,
                },
            )
        ],
        ["Overdrive drive=8 tone=5000 level=-12"],
        root="C4",
        tempo=145,
        folder="leads",
    ),
    Rack(
        "Gabber Alarm",
        "Lead",
        "gabber, alarm, distorted",
        [
            Layer(
                "saw",
                type="va",
                params={
                    "osc1.wave": 2,
                    "osc2.wave": 1,
                    "osc2.level": 0.8,
                    "pitchEnv.amount": 7,
                    "pitchEnv.time": 0.05,
                    "env.sustain": 0.9,
                },
            )
        ],
        [
            "Distortion drive=24",
            "ParametricEq band1.type=4 band1.freq=200 band2.type=1 band2.freq=1500 band2.gain=4",
        ],
        root="C4",
        tempo=180,
        folder="leads",
    ),
    Rack(
        "Frenchcore Lead",
        "Lead",
        "frenchcore, gated, supersaw",
        [
            Layer(
                "saw",
                type="va",
                params={
                    "osc1.wave": 1,
                    "osc2.wave": 1,
                    "osc2.level": 1,
                    "unison.voices": 6,
                    "unison.detune": 30,
                    "env.sustain": 1,
                },
            )
        ],
        ["VolumeShaper length=0 shape=0 depth=1", "Clipper mode=1 drive=10"],
        {"space": (-12.0, ["Hall size=0.6 decay=2"])},
        root="C4",
        tempo=198,
        folder="leads",
    ),
    Rack(
        "Trashwave Screech",
        "Lead",
        "trashwave, screech, crossover",
        [Layer("lead", "stakillaz/Screech Lead")],
        ["Clipper mode=1 drive=10", "OTT depth=0.4"],
        root="C4",
        tempo=150,
        folder="leads",
        note="stakillaz's Screech Lead through this pack's chain (docs/STAKILLAZ.md).",
    ),
]

# --- 4.3 basslines -----------------------------------------------------------------------------

TEKK = {
    "osc1.wave": 1,
    "osc2.wave": 0,
    "osc2.octave": -1,
    "osc2.fine": 0,
    "osc2.level": 0.8,
    "filter.type": 1,
    "filter.cutoff": 700,
    "filter.keyTrack": 0.5,
    "env.attack": 0.002,
    "env.decay": 0.15,
    "env.sustain": 0.6,
    "env.release": 0.05,
    "voice.mode": 1,
}
RACKS += [
    Rack(
        "Tekk Bass",
        "Bass/Synth",
        "tekk, offbeat, distorted",
        [Layer("bass", type="va", params=TEKK)],
        ["Overdrive drive=18 tone=3000 mode=1 level=-16", PUMP],
        macros={"Drive": ["chain.1.drive range=6..30"]},
        root="F1",
        tempo=165,
        folder="bass",
    ),
    Rack(
        "Tekk Bass Rolling",
        "Bass/Synth",
        "tekk, rolling, 1/16",
        [Layer("bass", type="va", params={**TEKK, "env.decay": 0.08, "env.sustain": 0.3})],
        ["Overdrive drive=18 tone=3000 mode=1 level=-16"],
        macros={"Drive": ["chain.1.drive range=6..30"]},
        root="F1",
        tempo=165,
        folder="bass",
    ),
    Rack(
        "Jumpstyle Bass",
        "Bass/Synth",
        "jumpstyle, square, offbeat",
        [
            Layer(
                "bass",
                type="va",
                params={
                    "osc1.wave": 2,
                    "osc1.octave": -1,
                    "osc2.level": 0,
                    "env.decay": 0.2,
                    "env.sustain": 0.4,
                    "voice.mode": 1,
                },
            )
        ],
        ["Overdrive drive=12 tone=3000 level=-14"],
        root="F2",
        tempo=145,
        folder="bass",
    ),
    Rack(
        "Hard Dance Offbeat",
        "Bass/Synth",
        "hard dance, offbeat, pluck",
        [
            Layer(
                "bass",
                type="va",
                params={
                    "osc1.wave": 1,
                    "osc2.level": 0,
                    "filter.type": 0,
                    "filter.cutoff": 500,
                    "filter.envAmount": 4,
                    "filterEnv.decay": 0.12,
                    "filterEnv.sustain": 0,
                    "env.decay": 0.15,
                    "env.sustain": 0.2,
                },
            )
        ],
        ["Clipper mode=0 drive=6"],
        root="F2",
        tempo=150,
        folder="bass",
    ),
    Rack(
        "Frenchcore Bass",
        "Bass/Synth",
        "frenchcore, distorted",
        [tail(18, 0.03, 0.3)],
        ["Shaper drive=12 knot2=-0.9 knot6=0.9", "Clipper mode=1 drive=8"],
        root="F1",
        tempo=198,
        folder="bass",
    ),
    Rack(
        "Hardstyle Sub",
        "Bass/Sub",
        "sub, hardstyle",
        [Layer("sub", "core/Sub Sine")],
        ["ParametricEq band1.type=4 band1.freq=35"],
        root="F1",
        tempo=150,
        folder="bass",
    ),
    Rack(
        "Reese Rumble",
        "Bass/Reese",
        "reese, rumble, raw intro",
        [
            Layer(
                "reese",
                type="va",
                params={
                    "osc1.wave": 1,
                    "osc1.fine": -25,
                    "osc2.wave": 1,
                    "osc2.fine": 25,
                    "osc2.level": 1,
                    "sub.level": 0.5,
                    "filter.type": 0,
                    "filter.cutoff": 600,
                    "filter.resonance": 0.3,
                    "env.sustain": 1,
                    "voice.mode": 2,
                },
            )
        ],
        ["Saturation model=0 drive=10"],
        root="F1",
        tempo=157,
        folder="bass",
    ),
]

# --- 4.4 keys, vocals, FX -----------------------------------------------------------------------

SAMPLED = [
    Sampled(
        "Happy Hardcore Piano",
        "Keys/Piano",
        "piano, happy hardcore, bright",
        "salamander",
        "Salamander Grand Piano V3.sfz",
        f"{H}FM Rave Piano",
        {"env.release": 0.6},
        folder="keys",
        root="C4",
        note="Bright, and not cheap: the research's warning.",
    ),
]
PRESETS = [
    Preset(
        "FM Rave Piano",
        "fm",
        "Keys/Piano",
        "fm, rave, piano, 90s",
        {
            "algorithm": 5,
            "op1.ratio": 1,
            "op1.decay": 1.5,
            "op1.sustain": 0.1,
            "op2.ratio": 1,
            "op2.level": 0.45,
            "op2.decay": 0.8,
            "op2.sustain": 0.1,
            "op3.ratio": 1,
            "op3.level": 0.6,
            "op3.decay": 1.2,
            "op3.sustain": 0,
            "op4.ratio": 14,
            "op4.level": 0.2,
            "op4.decay": 0.1,
            "op4.sustain": 0,
        },
        folder="keys",
        root="C4",
    ),
    Preset(
        "Countdown Blip",
        "fm",
        "FX/Impact",
        "blip, countdown",
        {
            "algorithm": 1,
            "op1.decay": 0.1,
            "op1.sustain": 0,
            "op2.ratio": 2,
            "op2.level": 0.4,
            "op2.decay": 0.08,
            "op2.sustain": 0,
        },
        folder="fx",
        root="C5",
    ),
    Preset(
        "Synth Kick",
        "drumsynth",
        "Drums/Kick",
        "kick, hardstyle, synthesized",
        {
            "model": 0,
            "character": 1,
            "tune": 5,
            "pitchDrop": 31,
            "pitchTime": 0.04,
            "decay": 0.35,
            "click": 0.7,
            "drive": 18,
            "keyTrack": 1,
        },
        folder="kicks",
        root="F1",
        note="The Lab presets' fallback where their renders are missing.",
    ),
]
RACKS += [
    Rack(
        "Piano Stab",
        "Keys/Piano",
        "piano, stab",
        [Layer("piano", f"{H}Happy Hardcore Piano", params={"env.release": 0.1})],
        [
            "ParametricEq band1.type=1 band1.freq=3000 band1.gain=4",
            "Compressor threshold=-18 ratio=4",
        ],
        fallback=f"{H}FM Rave Piano",
        root="C4",
        tempo=175,
        folder="keys",
    ),
    Rack(
        "Happy Hardcore Piano Bright",
        "Keys/Piano",
        "piano, happy hardcore, bright",
        [Layer("piano", f"{H}Happy Hardcore Piano")],
        [
            "ParametricEq band1.type=1 band1.freq=3000 band1.gain=4",
            "Compressor threshold=-18 ratio=4 attack=5 release=100",
        ],
        {"space": (-12.0, ["Hall size=0.5 decay=1.2"])},
        fallback=f"{H}FM Rave Piano",
        root="C4",
        tempo=175,
        folder="keys",
    ),
    Rack(
        "Kick Crash",
        "FX/Impact",
        "crash, impact, drop",
        [Layer("crash", "core/Crash"), Layer("drop", "core/Sub Drop", gain=-3)],
        sends={"space": (-8.0, ["Hall size=0.9 decay=5"])},
        fallback="core/808 Cymbal",
        root="C2",
        folder="fx",
    ),
    Rack(
        "Riser Hardstyle",
        "FX/Riser",
        "riser, build",
        [
            Layer(
                "noise",
                type="va",
                params={
                    "osc1.level": 0,
                    "osc2.level": 0,
                    "noise.level": 1,
                    "filter.type": 3,
                    "filter.cutoff": 200,
                    "filter.envAmount": 5.3,
                    "filterEnv.attack": 8,
                    "filterEnv.sustain": 1,
                    "env.attack": 2,
                    "env.sustain": 1,
                },
            ),
            Layer("pitch", "core/Pitch Riser", gain=-6),
        ],
        sends={"space": (-8.0, ["Hall size=0.8 decay=3"])},
        root="C4",
        tempo=150,
        folder="fx",
    ),
    Rack(
        "Screech Riser",
        "FX/Riser",
        "screech, riser",
        [
            Layer(
                "saw",
                type="va",
                params={**SCREECH, "pitchEnv.amount": -24, "pitchEnv.time": 2, "pitchEnv.curve": 1},
            )
        ],
        SCREECH_CHAIN,
        root="C4",
        tempo=157,
        folder="fx",
        note="A screech rising two octaves onto its note: hold it over a 4-bar build.",
    ),
    Rack(
        "Reverse Kick FX",
        "FX/Impact",
        "reverse, kick",
        [click(), punch(), tail(31, 0.04, 0.6)],
        ["GrossBeat pattern=2 length=2 depth=1", *stages(SOFT_10, OD(d=12))],
        {"space": (-6.0, ["Hall size=0.8 decay=3"])},
        root="F1",
        tempo=150,
        folder="fx",
        note="GrossBeat's reverse half over the euphoric kick.",
    ),
    Rack(
        "Atmos Choir",
        "Choir/Vocal",
        "choir, breakdown, atmos",
        [
            Layer(
                "choir",
                type="additive",
                params={
                    "formant.vowelA": 0,
                    "formant.vowelB": 0,
                    "formant.amount": 0.9,
                    "env.attack": 0.6,
                    "env.sustain": 1,
                    "env.release": 2,
                },
            )
        ],
        ["Ensemble voices=6 mode=2 rate=0.3 depth=0.6"],
        {"space": (-4.0, ["Hall size=1 decay=8"])},
        root="C3",
        folder="fx",
    ),
]
CHAINS = [
    Chain(
        "Nightcore Vocal Chain",
        "Chain/Vocal",
        [
            "PitchShifter semitones=4",
            "FormantFilter shift=-2 set=1 mix=0.5",
            "Compressor threshold=-18 ratio=4",
        ],
        "vocal, nightcore, 170",
    ),
    Chain(
        "Gym Vocal Chain",
        "Chain/Vocal",
        [
            "PitchShifter semitones=3",
            "PitchCorrect scale=1 retune=0 formant=1",
            "Compressor threshold=-18 ratio=4",
        ],
        "vocal, pop, gym hardstyle",
        sends={"space": (-12.0, ["Hall size=0.7 decay=2.5"])},
    ),
    Chain(
        "Hardstyle Vocal Chain",
        "Chain/Vocal",
        ["Compressor threshold=-20 ratio=4", "Saturation model=0 drive=6"],
        "vocal, hardstyle",
        sends={
            "reverb": (-10.0, ["Hall size=0.7 decay=2", PUMP]),
            "delay": (-14.0, ["Delay sync=6 feedback=0.3", PUMP]),
        },
    ),
    Chain(
        "Drop Silence Cut",
        "Chain/Bus",
        ["VolumeShaper length=4 shape=0 steps=4095 depth=1"],
        "drop, silence, gate",
        note="Silence for the last quarter of a bar: the breath before the drop.",
    ),
    Chain(
        "Hardstyle Master",
        "Chain/Master",
        [
            "Compressor threshold=-8 ratio=2 attack=30 release=200",
            "Clipper mode=0 drive=2 ceiling=-0.5",
            "Limiter ceiling=-0.1",
        ],
        "master, glue, clip, limit",
    ),
    Chain(
        "Kick Bus", "Chain/Kick", ["Clipper mode=0 drive=3", "Limiter ceiling=-0.5"], "kick, bus"
    ),
    Chain(
        "Ducked Reverb Return",
        "Chain/Space",
        ["Hall size=0.8 decay=3", PUMP],
        "reverb, ducked, return",
        note="Pumps on every beat; for a kick that is not four on the "
        "floor, key a Ducker from it instead.",
    ),
    Chain(
        "Ducked Delay Return",
        "Chain/Space",
        ["Delay sync=7 feedback=0.35", PUMP],
        "delay, ducked, return",
    ),
    Chain(
        "Lead Bus",
        "Chain/Bus",
        ["OTT depth=0.25", "Clipper mode=0 drive=2", "ParametricEq band1.type=4 band1.freq=120"],
        "lead, bus",
    ),
    Chain(
        "Uptempo Master",
        "Chain/Master",
        [
            "Compressor threshold=-6 ratio=3",
            "Clipper mode=1 drive=6 ceiling=-0.5",
            "Limiter ceiling=-0.1",
        ],
        "master, uptempo, hard",
    ),
]

# --- kick patterns, one per style (4.1) ----------------------------------------------------------

PATTERNS = [
    Pattern("kick_euphoric", 150, 1, {36: "x...x...x...x...", 46: "..x...x...x...x."}),
    Pattern("kick_raw", 157, 1, {36: "x...x...x...x...", 39: "....x.......x..."}),
    Pattern(
        "kick_early",
        145,
        1,
        {36: "x...x...x...x...", 41: "..x...x...x...x."},
        note="Key 41 is the reverse bass, off-beats only.",
    ),
    Pattern(
        "kick_uk", 172, 1, {36: "x...x...x...x...", 38: "....x.......x...", 46: "..x...x...x...x."}
    ),
    Pattern(
        "kick_happy",
        175,
        1,
        {36: "x...x...x...x...", 38: "....x.......x...", 42: "xxxxxxxxxxxxxxxx"},
    ),
    Pattern("kick_uptempo", 200, 2, {36: "x...x...x...x...x...x...x.x.xxxx"}),
    Pattern("kick_gabber", 180, 1, {36: "x...x...x...x...", 46: "..x...x...x...x."}),
    Pattern("kick_frenchcore", 198, 2, {36: "x..x..x.x..x..x.x..x..x.x.x.x.x."}),
    Pattern("kick_tekk", 165, 1, {36: "x...x...x...x...", 41: "..xx..xx..xx..xx"}),
    Pattern("kick_jumpstyle", 145, 1, {36: "x...x...x...x...", 42: "..x...x...x...x."}),
]

# --- 5 templates and the demo -------------------------------------------------------------------

K = "hardcore/kicks/"
L = "hardcore/leads/"
B = "hardcore/bass/"
EUPH_MELODY = "0:4 3:2 5:2 7:4 5:2 3:2 0:4 -2:4 0:8"
F1 = midi("F1")


def kicks_on(beat_rows: str, root: int, bars: int, offbeat: str = "") -> list:
    notes = line(" ".join("0" if c == "x" else "-" for c in beat_rows), root, bars=bars)
    return notes


def template(
    name: str, tempo: int, kick_rack: str, root: str, extra: list[tuple[str, list]]
) -> Song:
    r = midi(root)
    tracks = [Track(f"{K}{kick_rack}.adxrack", [(0, 8, kicks_on("x...x...x...x...", r, 8))])]
    tracks += [Track(sound, [(0, 8, notes)]) for sound, notes in extra]
    return Song(name, tempo, tracks)


TEMPLATES = [
    template(
        "euphoric_150",
        150,
        "euphoric-kick",
        "F1",
        [(f"{L}euphoric-lead.adxrack", line(EUPH_MELODY, midi("F4"), 8))],
    ),
    template(
        "raw_155",
        155,
        "raw-kick",
        "F1",
        [(f"{L}rawstyle-screech.adxrack", line("0:2 0:2 -:2 1:2 0:4 -:4", midi("F4"), 8))],
    ),
    template(
        "early_tok_145",
        145,
        "tok-kick",
        "F1",
        [(f"{K}reverse-bass.adxrack", line("- - 0 - - - 0 - - - 0 - - - 0 -", midi("F2"), 8))],
    ),
    template(
        "uk_hardcore_172",
        172,
        "uk-hardcore-kick",
        "F1",
        [(f"{L}hoover-juno-a.adxrack", line("0:4 0:2 3:2 5:4 3:4", midi("F3"), 8))],
    ),
    template(
        "happy_hardcore_175",
        175,
        "happy-hardcore-kick",
        "F1",
        [
            (
                f"{H}keys/fm-rave-piano.adxpreset",
                line("0,4,7:2 -:2 0,4,7:2 -:2 2,5,9:4 -:4", midi("F4"), 8),
            ),
            (f"{L}hoover-juno-a.adxrack", line("0:8 5:8", midi("F3"), 8)),
        ],
    ),
    template(
        "hardtekk_165",
        165,
        "hardtekk-kick",
        "F1",
        [(f"{B}tekk-bass.adxrack", line("- - 0 0 - - 0 0 - - 0 0 - - 0 0", midi("F1"), 8))],
    ),
    template(
        "jumpstyle_145",
        145,
        "jumpstyle-kick",
        "C2",
        [(f"{B}jumpstyle-bass.adxrack", line("- - 0 - - - 0 - - - 0 - - - 0 -", midi("F2"), 8))],
    ),
    template(
        "frenchcore_198",
        198,
        "frenchcore-kick",
        "F1",
        [(f"{L}frenchcore-lead.adxrack", line("0:4 3:4 7:4 5:4", midi("F4"), 8))],
    ),
    template(
        "gabber_180",
        180,
        "gabber-kick",
        "C2",
        [(f"{L}gabber-alarm.adxrack", line("0:2 -:2 0:2 -:2 7:4 -:4", midi("F4"), 8))],
    ),
    template(
        "gym_hardstyle_155",
        155,
        "euphoric-kick",
        "F1",
        [(f"{L}euphoric-chords.adxrack", line("0,3,7:16 -5,0,3:16", midi("F3"), 8))],
    ),
]

DEMO = Song(
    "hardcore_demo",
    155,
    [
        Track(f"{K}euphoric-kick.adxrack", [(0, 8, kicks_on("x...x...x...x...", F1, 8))]),
        Track(f"{L}euphoric-lead.adxrack", [(4, 4, line(EUPH_MELODY, midi("F4"), 4))]),
        Track(f"{K}raw-kick.adxrack", [(8, 8, kicks_on("x...x...x...x...", F1, 8))]),
        Track(
            f"{L}rawstyle-screech.adxrack",
            [(12, 4, line("0:2 0:2 -:2 1:2 0:4 -:4", midi("F4"), 4))],
        ),
        Track(f"{K}tok-kick.adxrack", [(16, 4, kicks_on("x...x...x...x...", F1, 4))]),
        Track(
            f"{K}reverse-bass.adxrack",
            [(16, 4, line("- - 0 - - - 0 - - - 0 - - - 0 -", midi("F2"), 4))],
        ),
        Track(f"{K}uk-hardcore-kick.adxrack", [(20, 4, kicks_on("x...x...x...x...", F1, 4))]),
        Track(f"{L}hoover-juno-a.adxrack", [(20, 4, line("0:4 0:2 3:2 5:4 3:4", midi("F3"), 4))]),
        Track(f"{K}frenchcore-kick.adxrack", [(24, 4, kicks_on("x..x..x.x..x..x.", F1, 4))]),
        Track(f"{K}gabber-kick.adxrack", [(28, 4, kicks_on("x...x...x...x...", midi("C2"), 4))]),
    ],
    note="One drop per style: euphoric, raw, early with its reverse bass, UK hardcore with "
    "a hoover, frenchcore and gabber, all from the hardcore pack and core.",
)

README = """# hardcore

The Phase 15 pack (plans/phase_15.md): a kick for every hard-dance style - euphoric, raw,
early, UK and happy hardcore, uptempo, gabber, frenchcore, hardtekk, jumpstyle, hard
dance - each as a live rack (`kicks/`) and as its Kick Lab sampler (`kicks/lab/`), tuned
per key from E1 to E2. Around them: euphoric supersaws, raw screeches, two hoovers (the
gate keeps the one the user prefers), happy-hardcore pianos, basslines, FX and the bus
and master chains.

`Trashwave Screech` crosses over from the `stakillaz` pack (docs/STAKILLAZ.md).
Preset names describe sounds; the artists in the plan are inspiration only.

Built by `tools/packs/build_hardcore.py`; the files here are its output.
"""

LAB_STYLES = [r for _, _, _, r in KICKS]


def lab_presets() -> list[Path]:
    """Renders each kick through Kick Lab and writes its `(Lab)` preset into the pack."""
    import kick_lab
    import render_multisample

    out_dir = PACKS / ID / "kicks" / "lab"
    out_dir.mkdir(parents=True, exist_ok=True)
    store = render_multisample.default_out()
    sums = []
    written = []
    for rack in LAB_STYLES:
        source = PACKS / ID / "kicks" / f"{slug(rack.name)}.adxrack"
        name = f"{rack.name} (Lab)"
        result = kick_lab.lab(source, store, name, ID, midi("E1"), midi("E2"), 1, 0.8)
        text = Path(result["preset"]).read_text(encoding="utf-8")
        head = (
            f"# {PLAN} 4.1: {name}, {rack.name} rendered per key E1..E2 by tools/packs/"
            "kick_lab.py; each tail is in tune by construction.\n"
        )
        text = head + text.replace(
            "CATEGORY=Drums/Kick\n",
            f"CATEGORY=Drums/Kick\nTAGS=kick, kick lab, {rack.tags.split(', ')[1]}\n"
            f'ROOT_HINT={rack.root}\nTEMPO_HINT={rack.tempo}\nFALLBACK="{H}Synth Kick"\n',
            1,
        )
        target = out_dir / f"{slug(name)}.adxpreset"
        target.write_text(text, encoding="utf-8", newline="\n")
        # A render is not leveled by the rack's calibration: level the sampler itself.
        calibrate(ID, [target])
        written.append(target)
        for f in result["files"]:
            digest = hashlib.sha256(Path(f).read_bytes()).hexdigest()
            rel = Path(f).relative_to(store).as_posix()
            sums.append(f"{digest}  {rel}")
    (out_dir / "renders.sha256").write_text(
        "\n".join(sorted(sums)) + "\n", encoding="utf-8", newline="\n"
    )
    return written


def keep_lab(pack: Pack) -> dict[Path, str]:
    lab = PACKS / ID / "kicks" / "lab"
    return (
        {p: p.read_text(encoding="utf-8") for p in lab.glob("*.adxpreset")} if lab.is_dir() else {}
    )


PACK = Pack(
    ID,
    "Hardcore",
    PLAN,
    "kicks for every hard-dance style (live and Kick Lab), leads, screeches, hoovers, "
    "pianos, basslines, FX, bus and master chains.",
    requires=["core", "stakillaz"],
    libraries=["salamander"],
    licence="CC0-1.0",
    assets=[
        'ASSET "lib://salamander/" licence=CC-BY-3.0 redistributable=yes credit="Alexander Holm"',
        'ASSET "lib://rendered/hardcore/" licence=CC0-1.0 redistributable=yes '
        'credit="adX (rendered)"',
    ],
    presets=PRESETS,
    racks=RACKS,
    chains=CHAINS,
    sampled=SAMPLED,
    patterns=PATTERNS,
    templates=TEMPLATES,
    demo=DEMO,
    readme=README,
)

if __name__ == "__main__":
    want_lab = "--lab" in sys.argv
    argv = [a for a in sys.argv[1:] if a != "--lab"]
    saved = keep_lab(PACK)

    def after() -> None:
        if want_lab:
            made = lab_presets()
            print(f"kick lab: {len(made)} presets")
        else:
            for path, text in saved.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8", newline="\n")
        _ = re

    sys.exit(main(PACK, argv, after=after))
