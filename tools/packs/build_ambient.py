"""Writes the `ambient` pack (phase_17.md): steel pans and handpan, mallets and music
boxes, soft pianos, the Wurlitzer, analog pads and leads, granular and spectral
textures, space and tape chains, four templates and docs/examples/ambient_demo.adx.

    python tools/packs/build_ambient.py [--calibrate] [--check]

The `c418` pack stays as it is (its golden hashes are Phase 4's); this one sits beside
it and reuses `classical` for the orchestral and sampled parts.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from packlib import (
    Chain,
    Layer,
    Pack,
    Preset,
    Rack,
    Sampled,
    Song,
    Track,
    drums,
    line,
    main,
    midi,
)

ID = "ambient"
PLAN = "phase_17.md"
A = f"{ID}/"
CL = "classical/"

ROOM = {"room": (-14.0, ["Hall size=0.35 decay=0.8 predelay=8"])}
HALL = {"space": (-10.0, ["Hall size=0.8 decay=3"])}


def pan_layers(hardness: float, tilt: float = 0.0, lp: float = 0.0) -> list[Layer]:
    """The steel pan of 2: the modal steel-pan table (1 : 2 : 3, the makers' tuning), a
    keyed sine at the twelfth ringing 1.6x longer (the "aftersound"), and a coupling
    layer an octave up at -24 dB (the neighbouring note area that rings in sympathy)."""
    body = {
        "model": 2,
        "modes.table": 8,
        "exciter.hardness": hardness,
        "modes.decay": 1.6,
        "modes.decayTilt": tilt,
        "env.release": 1.5,
    }
    after = {
        "osc1.wave": 0,
        "osc1.octave": 1,
        "osc1.semi": 7,
        "osc2.level": 0,
        "env.attack": 0.002,
        "env.decay": 1.6 * 1.6,
        "env.sustain": 0,
        "env.release": 1.5 * 1.6,
    }
    layers = [
        Layer("pan", type="physical", params=body),
        Layer("aftersound", type="va", gain=-14, params=after),
        Layer(
            "coupling",
            type="physical",
            gain=-24,
            pitch=1200,
            params={**body, "exciter.hardness": 0.2},
        ),
    ]
    if lp:
        for layer in layers:
            layer.slots = [f"Filter type=1 cutoff={lp:g} resonance=0.05"]
    return layers


PAN_CHAIN = ["ParametricEq band1.type=1 band1.freq=300 band1.gain=-2 band1.q=0.8"]
PAN_MACROS = {
    "Brightness": [
        "layer.pan.exciter.hardness range=0.1..0.8",
        "layer.coupling.exciter.hardness range=0.05..0.5",
    ],
    "Decay": ["layer.pan.modes.decay range=0.6..4", "layer.aftersound.env.decay range=1..6.4"],
}

RACKS: list[Rack] = [
    Rack(
        "Steel Pan",
        "Keys/Mallet",
        "steel pan, mallet, caribbean",
        pan_layers(0.35),
        PAN_CHAIN,
        ROOM,
        {"Brightness": PAN_MACROS["Brightness"]},
        root="C5",
    ),
    Rack(
        "Muted Pan Drum",
        "Keys/Mallet",
        "pan drum, muted, soft",
        pan_layers(0.2, 0.6, 3000),
        PAN_CHAIN,
        ROOM,
        {"Brightness": PAN_MACROS["Brightness"]},
        root="C5",
        note="The gentle, muted pan.",
    ),
    Rack(
        "Aria Pan Echo",
        "Keys/Mallet",
        "pan drum, ping pong, echo",
        pan_layers(0.2, 0.6, 3000),
        [*PAN_CHAIN, "Delay sync=5 feedback=0.45 pingPong=1 mix=0.35"],
        {"space": (-8.0, ["Hall size=0.9 decay=4.5"])},
        root="C5",
        tempo=96,
    ),
    Rack(
        "Tenor Pan Bright",
        "Keys/Mallet",
        "steel pan, bright",
        pan_layers(0.6),
        PAN_CHAIN,
        ROOM,
        root="C5",
    ),
    Rack(
        "Handpan",
        "Keys/Mallet",
        "handpan, hang",
        [
            Layer(
                "pan",
                type="physical",
                params={
                    "model": 2,
                    "modes.table": 9,
                    "exciter.hardness": 0.25,
                    "modes.decay": 2.5,
                    "env.release": 2,
                },
            ),
            Layer(
                "spread",
                type="physical",
                gain=-9,
                pitch=3,
                params={
                    "model": 2,
                    "modes.table": 9,
                    "exciter.hardness": 0.2,
                    "modes.decay": 2.5,
                    "env.release": 2,
                },
            ),
        ],
        sends={"space": (-9.0, ["Hall size=0.8 decay=3"])},
        root="D4",
        note="Two voices 3 cents apart.",
    ),
    Rack(
        "Celesta Soft",
        "Keys/Mallet",
        "celesta, soft",
        [Layer("celesta", f"{CL}Celesta (Synth)")],
        ["Filter type=1 cutoff=6000 resonance=0.05"],
        HALL,
        root="C5",
    ),
    Rack(
        "Music Box Tape",
        "Keys/Mallet",
        "music box, tape",
        [
            Layer(
                "box",
                type="physical",
                params={
                    "model": 2,
                    "modes.table": 1,
                    "exciter.hardness": 0.95,
                    "modes.decay": 1.5,
                    "env.release": 1,
                },
            )
        ],
        ["Tape age=0.3 wow.depth=0.2 flutter.depth=0.1"],
        ROOM,
        root="C6",
    ),
    Rack(
        "Glass Harmonica",
        "Keys/Mallet",
        "glass harmonica, bowed glass",
        [
            Layer(
                "glass",
                type="physical",
                params={
                    "model": 2,
                    "modes.table": 15,
                    "exciter.hardness": 0.25,
                    "modes.decay": 4,
                    "env.attack": 0.4,
                    "env.sustain": 1,
                    "env.release": 1.5,
                },
            )
        ],
        sends=HALL,
        root="C5",
    ),
    Rack(
        "Toy Piano",
        "Keys/Piano",
        "toy piano, tape",
        [
            Layer(
                "toy",
                type="physical",
                params={
                    "model": 2,
                    "modes.table": 1,
                    "exciter.hardness": 0.85,
                    "modes.decay": 0.6,
                    "env.release": 0.4,
                },
            )
        ],
        ["Tape age=0.4 wow.depth=0.2"],
        ROOM,
        root="C5",
    ),
]
SAMPLED = [
    Sampled(
        "Kalimba (Sampled)",
        "Keys/Mallet",
        "kalimba, sampled",
        "vcsl",
        "Idiophones/Plucked Idiophones/Kalimba, Kenya.sfz",
        "c418/Kalimba",
        root="C5",
    ),
    Sampled(
        "Kalimba Tanzania",
        "Keys/Mallet",
        "kalimba, sampled",
        "vcsl",
        "Idiophones/Plucked Idiophones/Kalimba, Tanzania.sfz",
        "c418/Kalimba",
        root="C5",
    ),
    Sampled(
        "Mbira",
        "Keys/Mallet",
        "mbira, sampled",
        "vcsl",
        "Idiophones/Plucked Idiophones/Mbira dzaVadzimu Nyamaropa, Zimbabwe, Low B.sfz",
        f"{A}Mbira (Synth)",
        root="C4",
    ),
    Sampled(
        "Bowed Vibes",
        "Keys/Mallet",
        "vibraphone, bowed",
        "vcsl",
        "Idiophones/Struck Idiophones/Vibraphone - Bowed.sfz",
        f"{A}Bowed Vibes (Synth)",
        {"env.attack": 0.6, "env.release": 2},
        root="C4",
    ),
    Sampled(
        "Wine Glasses",
        "Keys/Mallet",
        "wine glasses, glass",
        "vcsl",
        "Idiophones/Friction Idiophones/Wine Glasses - Slow.sfz",
        f"{A}Glass Harmonica (Synth)",
        root="C5",
    ),
]
PRESETS: list[Preset] = [
    Preset(
        "Mbira (Synth)",
        "physical",
        "Keys/Mallet",
        "mbira, synthesized",
        {"model": 2, "modes.table": 14, "exciter.hardness": 0.7, "modes.decay": 1.8},
        root="C4",
        note="The fallback.",
    ),
    Preset(
        "Bowed Vibes (Synth)",
        "physical",
        "Keys/Mallet",
        "vibraphone, bowed, synthesized",
        {
            "model": 2,
            "modes.table": 4,
            "exciter.hardness": 0.25,
            "modes.decay": 5,
            "env.attack": 0.6,
            "env.sustain": 1,
            "env.release": 2,
        },
        root="C4",
        note="The fallback.",
    ),
    Preset(
        "Glass Harmonica (Synth)",
        "physical",
        "Keys/Mallet",
        "glass, synthesized",
        {
            "model": 2,
            "modes.table": 15,
            "exciter.hardness": 0.25,
            "modes.decay": 4,
            "env.attack": 0.4,
            "env.sustain": 1,
            "env.release": 1.5,
        },
        root="C5",
        note="The fallback.",
    ),
]

# --- 4.2 keys -----------------------------------------------------------------------------------

WURLI = {
    "model": 2,
    "modes.table": 12,
    "exciter.hardness": 0.5,
    "modes.decay": 2.5,
    "env.release": 0.4,
    "mod.1.source": 5,
    "mod.1.dest": 20,
    "mod.1.amount": 0.45,
}
RACKS += [
    Rack(
        "Felt Piano",
        "Keys/Piano",
        "piano, felt, soft",
        [
            Layer("piano", f"{CL}Upright Knight"),
            Layer(
                "felt",
                type="va",
                gain=-30,
                params={
                    "osc1.level": 0,
                    "osc2.level": 0,
                    "noise.level": 1,
                    "filter.type": 1,
                    "filter.cutoff": 600,
                    "env.attack": 0.001,
                    "env.decay": 0.04,
                    "env.sustain": 0,
                    "env.release": 0.03,
                },
            ),
        ],
        ["Filter type=1 cutoff=3000 resonance=0 follow.amount=1", "Tape age=0.2 wow.depth=0.1"],
        {"space": (-8.0, ["Hall size=0.8 decay=3"])},
        {"Brightness": ["chain.1.cutoff range=1500..5000 curve=exponential(0.4)"]},
        fallback=f"{CL}Upright Knight (Synth)",
        root="C4",
        note="The hammer's felt thump is a short filtered noise; "
        "velocity brightens through the follower.",
    ),
    Rack(
        "Sweden Piano",
        "Keys/Piano",
        "piano, soft, sparse",
        [Layer("piano", f"{CL}Concert Grand", params={"velocity": 0.6})],
        sends={"space": (-7.0, ["Hall size=0.9 decay=4"])},
        fallback=f"{CL}Concert Grand (Synth)",
        root="C4",
        tempo=70,
    ),
    Rack(
        "Giant Piano (Sampled)",
        "Keys/Piano",
        "piano, giant, warm",
        [Layer("piano", f"{CL}Steinway B")],
        [
            "ParametricEq band1.type=2 band1.freq=200 band1.gain=3 "
            "band2.type=3 band2.freq=6000 band2.gain=-4"
        ],
        HALL,
        fallback="c418/Giant Piano",
        root="C3",
        note="The c418 Giant Piano's voicing as an EQ match.",
    ),
    Rack(
        "Haggstrom Keys",
        "Keys/EP",
        "ep, bright, fm",
        [
            Layer(
                "ep",
                type="fm",
                params={
                    "algorithm": 5,
                    "op1.decay": 2,
                    "op1.sustain": 0.2,
                    "op2.ratio": 14,
                    "op2.level": 0.3,
                    "op2.decay": 0.12,
                    "op2.sustain": 0,
                    "op3.ratio": 1,
                    "op3.level": 0.7,
                    "op3.decay": 1.6,
                    "op3.sustain": 0.2,
                    "op4.ratio": 2,
                    "op4.level": 0.35,
                    "op4.decay": 0.6,
                    "op4.sustain": 0,
                },
            )
        ],
        ["Delay sync=5 feedback=0.35 pingPong=1 mix=0.3"],
        HALL,
        root="C4",
    ),
    Rack(
        "Wurlitzer",
        "Keys/EP",
        "wurlitzer, ep, reed, joined ends",
        [Layer("reed", type="physical", params=WURLI)],
        [
            "Overdrive drive=8 tone=6000 tightness=80 mode=1 level=-12",
            "Tremolo rate=5 depth=0.35 stereo=0.2",
        ],
        ROOM,
        {"Drive": ["chain.1.drive range=4..14"]},
        root="C4",
        note="Velocity drives the reed harder, so the bark rises with it.",
    ),
    Rack(
        "Wurlitzer Dirty",
        "Keys/EP",
        "wurlitzer, dirty, tape",
        [Layer("reed", type="physical", params=WURLI)],
        [
            "Overdrive drive=18 tone=5000 tightness=80 mode=1 level=-16",
            "Tremolo rate=5 depth=0.35",
            "Tape age=0.4 saturation=0.5",
        ],
        ROOM,
        {"Drive": ["chain.1.drive range=10..30"]},
        root="C4",
    ),
    Rack(
        "Rhodes Soft",
        "Keys/EP",
        "rhodes, soft, tremolo",
        [
            Layer(
                "tine",
                type="fm",
                params={
                    "algorithm": 5,
                    "op1.decay": 2.5,
                    "op1.sustain": 0.15,
                    "op2.ratio": 14,
                    "op2.level": 0.08,
                    "op2.decay": 0.08,
                    "op2.sustain": 0,
                    "op3.ratio": 1,
                    "op3.level": 0.6,
                    "op3.decay": 2,
                    "op3.sustain": 0.1,
                },
            ),
            Layer(
                "bar",
                type="physical",
                gain=-12,
                params={"model": 2, "modes.table": 11, "exciter.hardness": 0.4, "modes.decay": 2.5},
            ),
        ],
        ["Tremolo rate=4 depth=0.3 stereo=0.5"],
        ROOM,
        root="C4",
    ),
    Rack(
        "Jazz Organ",
        "Keys/Organ",
        "organ, jazz, rotary",
        [Layer("organ", f"{CL}Hammond 888")],
        ["Rotary speed=0 drive=2"],
        root="C4",
    ),
    Rack(
        "Clav Funk",
        "Keys/EP",
        "clavinet, funk, auto-wah",
        [Layer("clav", f"{CL}Clavinet")],
        [
            "Filter type=2 cutoff=600 resonance=0.5 "
            "follow.amount=2.5 follow.attack=2 follow.release=120",
            # The wah follows its input, so the level goes after it, not into it.
            "ParametricEq output=0",
        ],
        fallback=f"{CL}Clavinet (Synth)",
        root="C4",
    ),
]

# --- 4.3 synths -----------------------------------------------------------------------------------

JUNO = {
    "osc1.wave": 1,
    "osc2.level": 0,
    "sub.level": 0.5,
    "unison.voices": 2,
    "unison.detune": 6,
    "filter.type": 0,
    "filter.cutoff": 1600,
    "lfo2.rate": 0.15,
    "lfo2.target": 2,
    "lfo2.depth": 0.2,
    "env.attack": 1.5,
    "env.sustain": 1,
    "env.release": 3,
}
PRODIGY = {
    "osc1.wave": 1,
    "osc2.wave": 1,
    "osc2.level": 1,
    "osc2.fine": 7,
    "filter.type": 0,
    "filter.cutoff": 900,
    "filter.resonance": 0.45,
    "filter.envAmount": 4.8,
    "filterEnv.decay": 0.3,
    "filterEnv.sustain": 0.2,
    "env.sustain": 0.85,
    "voice.mode": 2,
    "glide": 0.045,
}
RACKS += [
    Rack(
        "Juno Pad",
        "Pad",
        "juno, pad, warm",
        [Layer("pad", type="va", params=JUNO)],
        ["Ensemble voices=3 mode=0 rate=0.5 depth=0.5"],
        {"space": (-7.0, ["Hall size=0.9 decay=5"])},
        {"Brightness": ["layer.pad.filter.cutoff range=600..5000 curve=exponential(0.4)"]},
        root="C3",
    ),
    Rack(
        "Prophet Pad",
        "Pad",
        "prophet, pad, pwm",
        [
            Layer(
                "pad",
                type="va",
                params={
                    "osc1.wave": 1,
                    "osc2.wave": 4,
                    "osc2.level": 0.8,
                    "lfo2.rate": 0.3,
                    "lfo2.target": 5,
                    "lfo2.depth": 0.4,
                    "filter.type": 0,
                    "filter.cutoff": 2200,
                    "filter.resonance": 0.2,
                    "filter.envAmount": 1.5,
                    "filterEnv.attack": 1.2,
                    "filterEnv.decay": 2,
                    "filterEnv.sustain": 0.5,
                    "env.attack": 0.9,
                    "env.sustain": 1,
                    "env.release": 2.5,
                },
            )
        ],
        ["Ensemble voices=3 mode=1 rate=0.5 depth=0.5"],
        {"space": (-9.0, ["Hall size=0.8 decay=4"])},
        root="C3",
    ),
    Rack(
        "Dreiton Pad",
        "Pad",
        "warm, pad, tape",
        [
            Layer(
                "pad",
                type="va",
                params={
                    **JUNO,
                    "osc1.fine": -5,
                    "osc2.wave": 3,
                    "osc2.level": 0.6,
                    "osc2.fine": 5,
                    "filter.cutoff": 1300,
                },
            )
        ],
        ["Tape age=0.4 wow.depth=0.25 saturation=0.4"],
        {"space": (-8.0, ["Hall size=0.9 decay=5"])},
        root="C3",
        note="c418's Warm Pad, voiced on the VA and put to tape.",
    ),
    Rack(
        "Moog City Lead",
        "Lead",
        "lead, ladder, glide",
        [
            Layer(
                "saw",
                type="va",
                params={
                    **PRODIGY,
                    "filter.cutoff": 1200,
                    "filter.resonance": 0.3,
                    "filter.envAmount": 3.2,
                    "glide": 0.06,
                },
            )
        ],
        ["Delay sync=5 feedback=0.35 mix=0.25"],
        HALL,
        root="C4",
    ),
    Rack(
        "Prodigy Mono",
        "Lead",
        "mono, ladder, vintage",
        [Layer("saw", type="va", params=PRODIGY)],
        root="C3",
    ),
    Rack(
        "Wonky Lead",
        "Lead",
        "wonky, sloppy, microkorg",
        [
            Layer(
                "saw",
                type="va",
                params={
                    **PRODIGY,
                    "mod.1.source": 9,
                    "mod.1.dest": 1,
                    "mod.1.amount": 0.0006,
                    "mod.2.source": 7,
                    "mod.2.dest": 1,
                    "mod.2.amount": 0.004,
                    "lfo1.rate": 5.5,
                    "mod.3.source": 3,
                    "mod.3.dest": 1,
                    "mod.3.amount": 0.0,
                },
            )
        ],
        macros={"Vibrato": ["layer.saw.mod.wheel range=0..1"]},
        root="C4",
        note="Per-note random detune; the mod wheel brings in vibrato.",
    ),
    Rack(
        "Arp Glass",
        "Pluck",
        "arpeggio, glass, cascading",
        [
            Layer(
                "glass",
                type="wavetable",
                params={
                    "table": 2,
                    "position": 0.6,
                    "env.attack": 0.001,
                    "env.decay": 0.2,
                    "env.sustain": 0,
                    "env.release": 0.2,
                },
            )
        ],
        ["Delay sync=5 feedback=0.45 pingPong=1 mix=0.35"],
        HALL,
        root="C5",
        note="Play it with templates/aria_math_like_96's 1/16 arpeggio.",
    ),
    Rack(
        "Old Synth Pluck",
        "Pluck",
        "old synth, pluck, tape",
        [
            Layer(
                "pluck",
                type="va",
                params={
                    "osc1.wave": 2,
                    "osc2.level": 0,
                    "filter.type": 0,
                    "filter.cutoff": 700,
                    "filter.envAmount": 4,
                    "filterEnv.decay": 0.2,
                    "filterEnv.sustain": 0,
                    "env.decay": 0.3,
                    "env.sustain": 0,
                },
            )
        ],
        ["Tape wow.depth=0.4 flutter.depth=0.15 age=0.3"],
        root="C4",
    ),
    Rack(
        "Tape Strings",
        "Strings",
        "strings, tape, soft",
        [Layer("strings", f"{CL}Violin Section Sustain")],
        ["Tape age=0.3 wow.depth=0.2"],
        {"space": (-6.0, ["Hall size=1 decay=6"])},
        fallback=f"{CL}Violin Section (Synth)",
        root="C4",
    ),
    Rack(
        "Breath Flute Pad",
        "Pad",
        "flute, breath, shimmer",
        [Layer("flute", f"{CL}Flute Non-Vibrato", params={"env.attack": 0.4})],
        sends={"space": (-6.0, ["Hall size=0.9 decay=5 shimmer=0.15 shimmerInterval=1"])},
        fallback=f"{CL}Flute (Synth)",
        root="C5",
    ),
]
PRESETS += [
    Preset(
        "Subwoofer Lullaby Bass",
        "va",
        "Bass/Sub",
        "sub, soft, lullaby",
        {
            "osc1.wave": 0,
            "osc2.wave": 3,
            "osc2.octave": -1,
            "osc2.fine": 0,
            "osc2.level": 0.5,
            "filter.type": 1,
            "filter.cutoff": 300,
            "env.attack": 0.3,
            "env.sustain": 1,
            "env.release": 1.5,
        },
        root="C2",
    ),
]

# --- 4.4 textures -----------------------------------------------------------------------------

NOISE = {
    "osc1.level": 0,
    "osc2.level": 0,
    "noise.level": 1,
    "env.attack": 2,
    "env.sustain": 1,
    "env.release": 3,
}
RACKS += [
    Rack(
        "Granular Cloud",
        "FX/Texture",
        "granular, cloud, drone",
        [
            Layer(
                "grains",
                type="granular",
                params={
                    "source": 2,
                    "size": 220,
                    "density": 25,
                    "spray": 0.3,
                    "pitchJitter": 20,
                    "env.attack": 1.5,
                    "env.sustain": 1,
                    "env.release": 3,
                    "level": 0,
                },
            )
        ],
        ["Filter type=1 cutoff=2500 resonance=0.1", "Ensemble voices=3 mode=0"],
        {"space": (-6.0, ["Hall size=1 decay=6"])},
        root="C3",
        note="Grains of a saw tone (a Juno-like source) rather "
        "than a render, so it plays anywhere.",
    ),
    Rack(
        "Frozen Choir",
        "Choir/Vocal",
        "choir, frozen, spectral",
        [Layer("choir", f"{CL}Synth Choir (Synth)")],
        ["SpectralFreeze freeze=0 gain=0 mix=0.5"],
        {"space": (-8.0, ["Hall size=0.9 decay=6"])},
        {"Vowel": ["chain.1.freeze range=0..1"]},
        root="C4",
        note="Turn Vowel (the freeze) up to hold the chord.",
    ),
    Rack(
        "Shimmer Bed",
        "FX/Texture",
        "shimmer, bed, noise",
        [Layer("noise", type="va", params=NOISE)],
        ["Filter type=2 cutoff=900 resonance=0.3"],
        {"space": (-2.0, ["Hall size=1 decay=20 shimmer=0.6 shimmerInterval=1"])},
        root="C3",
    ),
    Rack(
        "Rain Room",
        "FX/Texture",
        "rain, room, noise",
        [Layer("noise", type="va", params={**NOISE, "filter.type": 1, "filter.cutoff": 5000})],
        ["Filter type=3 cutoff=800", "VolumeShaper length=0 shape=3 depth=0.4"],
        {"space": (-8.0, ["Hall size=0.6 decay=2"])},
        root="C3",
    ),
    Rack(
        "Tape Hiss Bed",
        "FX/Texture",
        "tape, hiss, bed",
        [
            Layer(
                "tone",
                type="va",
                gain=-8,
                params={**NOISE, "filter.type": 1, "filter.cutoff": 3000},
            )
        ],
        ["Tape hiss=0.6 age=0.5 wow.depth=0.1"],
        root="C3",
    ),
    Rack(
        "Field Hum",
        "FX/Texture",
        "hum, mains, field",
        [
            Layer(
                "hum",
                type="additive",
                params={
                    **{f"harmonic.{n}": 0 for n in range(1, 25)},
                    "harmonic.1": 1,
                    "harmonic.2": 0.5,
                    "harmonic.3": 0.35,
                    "harmonic.4": 0.2,
                    "harmonic.5": 0.12,
                    "env.attack": 0.5,
                    "env.sustain": 1,
                    "env.release": 1,
                },
            )
        ],
        root="G1",
        note="Play G1 for 50 Hz mains, A#1 for 60 Hz.",
    ),
    Rack(
        "Glass Drone",
        "FX/Texture",
        "drone, glass, resonant",
        [Layer("noise", type="va", params=NOISE)],
        [
            "Resonator voices=2 note1=0 note2=7 feedback=0.97 damping=0.2",
            "Filter type=1 cutoff=4000",
        ],
        {"space": (-6.0, ["Hall size=1 decay=8"])},
        root="C3",
    ),
    Rack(
        "Distant Brass Swell",
        "Brass",
        "brass, distant, swell",
        [Layer("horn", f"{CL}French Horn Sustain", params={"env.attack": 1.0})],
        ["Filter type=1 cutoff=1500"],
        {"space": (-3.0, ["Hall size=1 decay=8 predelay=60"])},
        fallback=f"{CL}French Horn (Synth)",
        root="C3",
    ),
]

# --- 4.5 chains -------------------------------------------------------------------------------

CHAINS = [
    Chain(
        "Tape Age",
        "Chain/Bus",
        ["Tape wow.depth=0.25 flutter.depth=0.15 saturation=0.3 age=0.5 hiss=0.04"],
        "tape, age",
    ),
    Chain(
        "Cassette",
        "Chain/Bus",
        [
            "Tape wow.depth=0.5 flutter.depth=0.35 saturation=0.5 age=0.8 hiss=0.1",
            "Filter type=1 cutoff=9000",
        ],
        "tape, cassette",
    ),
    Chain(
        "Shimmer Hall",
        "Chain/Space",
        ["Hall size=1 decay=9 shimmer=0.35 shimmerInterval=1"],
        "hall, shimmer",
    ),
    Chain(
        "Infinite Hall",
        "Chain/Space",
        ["Hall size=1 decay=45 damping=0.3"],
        "hall, infinite, freeze",
        macros={"Amount": ["chain.1.freeze range=0..1"]},
    ),
    Chain(
        "Ping-Pong Hall",
        "Chain/Space",
        ["Delay sync=5 feedback=0.45 pingPong=1 mix=0.35", "Hall size=0.9 decay=4.5 mix=0.4"],
        "delay, ping pong, hall",
    ),
    Chain(
        "Lo-Fi Room",
        "Chain/Space",
        ["Hall size=0.35 decay=0.8 mix=0.3", "Bitcrush bits=14 mix=0.2"],
        "room, lofi",
    ),
    Chain(
        "Vocoder Choir",
        "Chain/Vocal",
        ["Vocoder bands=24 carrier=3 carrierPitch=110 sibilance=0.4", "Ensemble voices=4 mode=2"],
        "vocoder, choir, microkorg",
        note="A mic or a Voice channel into it: the microKORG vocoder.",
    ),
]

# --- 5 templates and the demo -----------------------------------------------------------------

R = "ambient/"
D = midi("D4")
ARP = "0 4 7 11 12 11 7 4"
TEMPLATES = [
    Song(
        "aria_math_like_96",
        96,
        [
            Track(
                f"{R}keys/aria-pan-echo.adxrack",
                [(0, 8, line("0:2 7:2 12:2 7:2 4:2 11:2 -:4", D, 8))],
            ),
            Track(f"{R}plucks/arp-glass.adxrack", [(0, 8, line(ARP, D, 8))]),
            Track(
                f"{R}plucks/old-synth-pluck.adxrack", [(4, 4, line("0:4 -3:4 5:4 4:4", D - 12, 4))]
            ),
            Track(f"{R}pads/juno-pad.adxrack", [(0, 8, line("0,4,7:32 -3,0,4:32", D - 12, 8))]),
        ],
        note="Pan drums, ping-pong, old-synth arps; tempo and key are yours. Nothing transcribed.",
    ),
    Song(
        "felt_piano_sketch_70",
        70,
        [
            Track(
                f"{R}keys/felt-piano.adxrack",
                [(0, 8, line("0,7:8 -:8 4,11:8 -:8 2,9:16 -5,2:16", midi("C4"), 8))],
            ),
            Track(f"{R}fx/tape-hiss-bed.adxrack", [(0, 8, line("0:128", midi("C3")))]),
        ],
    ),
    Song(
        "wurli_jazz_wonk_92",
        92,
        [
            Track(
                f"{R}keys/wurlitzer.adxrack",
                [(0, 8, line("0,4,10:4 -:4 2,5,9:4 -:4", midi("C4"), 8))],
            ),
            Track(
                f"{R}leads/prodigy-mono.adxrack",
                [(0, 8, line("0:2 3:2 5:2 7:6 -:4", midi("C3"), 8))],
            ),
            Track(
                "core/kits/lo-fi-kit.adxrack",
                [
                    (
                        0,
                        8,
                        drums(
                            {
                                36: "x.....x...x.....",
                                38: "....x.......x..g",
                                42: "x.x.x.xgx.x.x.x.",
                            },
                            8,
                        ),
                    )
                ],
            ),
        ],
    ),
    Song(
        "granular_drone",
        60,
        [
            Track(f"{R}fx/granular-cloud.adxrack", [(0, 8, line("0,7:128", midi("C3")))]),
            Track(f"{R}fx/glass-drone.adxrack", [(0, 8, line("0:128", midi("C3")))]),
        ],
    ),
]
DEMO = Song(
    "ambient_demo",
    96,
    [
        Track(
            f"{R}keys/aria-pan-echo.adxrack",
            [(0, 16, line("0:2 7:2 12:2 7:2 4:2 11:2 -:4", D, 16))],
        ),
        Track(f"{R}plucks/arp-glass.adxrack", [(4, 12, line(ARP, D, 12))]),
        Track(f"{R}pads/juno-pad.adxrack", [(0, 16, line("0,4,7:32 -3,0,4:32", D - 12, 16))]),
        Track(f"{R}keys/wurlitzer.adxrack", [(8, 8, line("0,4,11:8 -3,0,7:8", D - 12, 8))]),
        Track(f"{R}bass/subwoofer-lullaby-bass.adxpreset", [(8, 8, line("0:32 -3:32", D - 24, 8))]),
    ],
    note="Pan drums with ping-pong, glass arps and a Juno pad; the "
    "Wurlitzer and the lullaby bass join at bar 9.",
)

README = """# ambient

The Phase 17 pack (plans/phase_17.md): steel pans and handpan, mallets and music boxes,
soft pianos, the Wurlitzer, analog pads and leads, granular and spectral textures, and
space and tape chains - the C418 palette done with physical models, real samples, tape
and long reverbs, plus Dorian Concept's wonky analogue-and-Wurlitzer side.

The `c418` pack is unchanged beside it. Names describe sounds, never gear or artists.

Built by `tools/packs/build_ambient.py`; the files here are its output.
"""

PACK = Pack(
    ID,
    "Ambient",
    PLAN,
    "steel pans, mallets, soft pianos, Wurlitzer, analog pads "
    "and leads, textures, space and tape chains.",
    requires=["core", "classical", "c418"],
    libraries=["vcsl"],
    assets=['ASSET "lib://vcsl/" licence=CC0-1.0 redistributable=yes credit="Versilian Studios"'],
    presets=PRESETS,
    racks=RACKS,
    chains=CHAINS,
    sampled=SAMPLED,
    templates=TEMPLATES,
    demo=DEMO,
    readme=README,
)

if __name__ == "__main__":
    sys.exit(main(PACK))
