"""Writes the `hyperpop` pack (phase_14.md): supersaws and leads, plucks and bells,
gliding 808s, emo/digicore guitars, the General-MIDI nostalgia set, pads, vocal chains
and glitch FX, with four templates and docs/examples/hyperpop_demo.adx.

    python tools/packs/build_hyperpop.py [--calibrate] [--check]

The 808s start from core's, retuned by the Phase 13 gate ("too high pitched", "needs
more body"): they sit at G1 and carry a saw layer for the 120-250 Hz body.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from packlib import (
    BAR,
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
)

ID = "hyperpop"
PLAN = "phase_14.md"
H = f"{ID}/"

# Waves (va): 0 sine, 1 saw, 2 square, 3 triangle, 4 pulse. Filter types (va): 0 ladder,
# 1 low-pass, 2 band-pass, 3 high-pass. Mod sources: 1 modEnv1, 3 lfo1, 5 velocity,
# 7 mod wheel, 9 random. Mod destinations: 1 pitch (48 st at 1), 5 cutoff (8 oct),
# 10 unison detune, 11 wavetable position, 12 warp, 14 FM operator 2.
# Delay sync: 2 1/16, 3 3/32, 4 1/8, 5 3/16 (dotted eighth), 6 1/4. LFO sync: 4 1/16,
# 6 1/8, 8 1/4. VolumeShaper length: 0 1/16, 1 1/8, 2 1/4, 3 1/2, 4 a bar.

HYPER_SAW = {
    "osc1.wave": 1,
    "osc2.wave": 1,
    "osc2.octave": 1,
    "osc2.fine": 0,
    "osc2.level": 0.35,
    "unison.voices": 8,
    "unison.detune": 32,
    "unison.spread": 0.9,
    "filter.type": 1,
    "filter.cutoff": 9000,
    "filter.resonance": 0.1,
    "env.attack": 0.003,
    "env.decay": 0.4,
    "env.sustain": 0.8,
    "env.release": 0.25,
}
HYPER_CHAIN = ["OTT depth=0.45", "Clipper mode=0 drive=4 ceiling=-1"]
HALL = {"space": (-15.0, ["Hall size=0.7 decay=2.2 predelay=12"])}
LEAD_MACROS = {
    "Brightness": ["layer.saw.filter.cutoff range=2000..16000 curve=exponential(0.4)"],
    "Detune": ["layer.saw.unison.detune range=12..60"],
}

SQUARE_LEAD = {
    "osc1.wave": 2,
    "osc2.wave": 1,
    "osc2.octave": -1,
    "osc2.fine": 0,
    "osc2.level": 0.4,
    "sub.level": 0.3,
    "filter.type": 1,
    "filter.cutoff": 7000,
    "env.attack": 0.004,
    "env.decay": 0.3,
    "env.sustain": 0.75,
    "env.release": 0.18,
    "lfo1.target": 1,
    "lfo1.sync": 6,
    "lfo1.delay": 0.3,
    "lfo1.fade": 0.2,
    "lfo1.depth": 0.02,
    "voice.mode": 2,
    "glide": 0.03,
}

PRESETS: list[Preset] = []
RACKS: list[Rack] = []
CHAINS: list[Chain] = []

# --- 4.1 supersaws and leads ---------------------------------------------------------------

RACKS += [
    Rack(
        "Hyper Saw",
        "Lead",
        "supersaw, hyperpop, bright",
        [Layer("saw", type="va", params=HYPER_SAW)],
        HYPER_CHAIN,
        HALL,
        LEAD_MACROS,
        root="C4",
        tempo=160,
    ),
    Rack(
        "Gecs Saw",
        "Lead",
        "supersaw, distorted, glide",
        [Layer("saw", type="va", params={**HYPER_SAW, "voice.mode": 2, "glide": 0.04})],
        [*HYPER_CHAIN, "Overdrive drive=22 tone=6000 level=-16", "Bitcrush bits=11 mix=0.2"],
        HALL,
        {**LEAD_MACROS, "Drive": ["chain.3.drive range=8..36"]},
        root="C4",
        tempo=160,
    ),
    Rack(
        "Worlds Saw Chords",
        "Lead",
        "supersaw, chords, 90 bpm, warm",
        [
            Layer(
                "saw",
                type="va",
                params={
                    "osc1.wave": 1,
                    "osc1.fine": -9,
                    "osc2.wave": 1,
                    "osc2.fine": 9,
                    "osc2.level": 1,
                    "unison.voices": 4,
                    "unison.detune": 14,
                    "filter.type": 0,
                    "filter.cutoff": 3200,
                    "env.attack": 0.015,
                    "env.sustain": 1,
                    "env.release": 0.6,
                },
            )
        ],
        ["Ensemble voices=4 mode=2 rate=0.5 depth=0.5", "VolumeShaper length=2 shape=0 depth=0.6"],
        {"space": (-12.0, ["Hall size=0.8 decay=3 predelay=20"])},
        LEAD_MACROS,
        root="C3",
        tempo=90,
    ),
    Rack(
        "3xOsc Square Lead",
        "Lead",
        "square, simple, vibrato",
        [Layer("saw", type="va", params=SQUARE_LEAD)],
        ["Delay sync=5 feedback=0.35 pingPong=1 mix=0.3"],
        macros={
            **{"Brightness": ["layer.saw.filter.cutoff range=1500..14000 curve=exponential(0.4)"]},
            "Vibrato": ["layer.saw.lfo1.depth range=0..0.06"],
        },
        root="C5",
        tempo=90,
    ),
    Rack(
        "Sad Machine Lead",
        "Lead",
        "square, wistful, long reverb",
        [Layer("saw", type="va", params={**SQUARE_LEAD, "filter.cutoff": 4000})],
        ["Delay sync=5 feedback=0.35 pingPong=1 mix=0.25"],
        {"space": (-8.0, ["Hall size=0.9 decay=4 predelay=25"])},
        {"Vibrato": ["layer.saw.lfo1.depth range=0..0.06"]},
        root="C5",
        tempo=90,
    ),
    Rack(
        "Chopped Saw Lead",
        "Lead",
        "supersaw, chopped, gate",
        [Layer("saw", type="va", params=HYPER_SAW)],
        [
            *HYPER_CHAIN,
            "GrossBeat pattern=3 length=2 depth=0.6",
            "VolumeShaper length=4 shape=0 steps=46517 depth=1",
        ],
        HALL,
        LEAD_MACROS,
        root="C4",
        tempo=160,
    ),
    Rack(
        "Y2K Trance Lead",
        "Lead",
        "trance, wavetable, y2k",
        [
            Layer(
                "saw",
                type="wavetable",
                params={
                    "table": 0,
                    "position": 0.33,
                    "unison.voices": 7,
                    "unison.detune": 28,
                    "unison.spread": 0.85,
                    "filter.type": 0,
                    "filter.cutoff": 2400,
                    "filter.envAmount": 3.2,
                    "filterEnv.decay": 0.35,
                    "filterEnv.sustain": 0.4,
                    "env.attack": 0.003,
                    "env.sustain": 0.85,
                    "env.release": 0.3,
                },
            )
        ],
        ["Delay sync=5 feedback=0.4 pingPong=1 mix=0.3"],
        HALL,
        {"Brightness": ["layer.saw.filter.cutoff range=800..9000 curve=exponential(0.4)"]},
        root="C4",
        tempo=150,
    ),
    Rack(
        "Digital Bell Lead",
        "Lead",
        "fm, bell, digital, glassy",
        [
            Layer(
                "bell",
                type="fm",
                params={
                    "algorithm": 5,
                    "op1.ratio": 1,
                    "op1.decay": 1.2,
                    "op1.sustain": 0.3,
                    "op2.ratio": 3.5,
                    "op2.level": 0.55,
                    "op2.decay": 0.6,
                    "op2.sustain": 0,
                    "mod.1.source": 5,
                    "mod.1.dest": 14,
                    "mod.1.amount": 0.5,
                },
            )
        ],
        sends={"space": (-10.0, ["Hall size=0.8 decay=3 shimmer=0.25 shimmerInterval=1"])},
        root="C5",
    ),
    Rack(
        "Squeak Lead",
        "Lead",
        "formant, squeak, sophie",
        [
            Layer(
                "saw",
                type="wavetable",
                params={
                    "table": 3,
                    "lfo1.sync": 4,
                    "mod.1.source": 3,
                    "mod.1.dest": 11,
                    "mod.1.amount": 0.7,
                    "pitchEnv.amount": 5,
                    "pitchEnv.time": 0.03,
                    "env.attack": 0.002,
                    "env.sustain": 0.8,
                    "env.release": 0.1,
                },
            )
        ],
        ["Clipper mode=0 drive=6 ceiling=-1"],
        root="C5",
        tempo=160,
    ),
    # Talkbox: a vowel morph over a saw, so it talks without a vocal routed in
    # (phase_14.md 11, correction 1); Vocal-to-Synth is the keyed vocoder.
    Rack(
        "Talkbox Lead",
        "Lead",
        "talkbox, formant, funky",
        [
            Layer(
                "saw",
                type="va",
                params={
                    "osc1.wave": 1,
                    "noise.level": 0.15,
                    "osc2.level": 0,
                    "env.sustain": 0.9,
                    "voice.mode": 2,
                    "glide": 0.05,
                },
            )
        ],
        [
            "FormantFilter vowelA=0 vowelB=3 lfoRate=2 lfoDepth=0.8 set=1",
            "Filter type=2 cutoff=1200 resonance=0.3",
            "Clipper mode=0 drive=8 ceiling=-1",
        ],
        root="C4",
    ),
    Rack(
        "Detuned Pitch Lead",
        "Lead",
        "sloppy, detuned, random",
        [
            Layer(
                "saw",
                type="va",
                params={
                    "osc1.wave": 1,
                    "osc2.level": 0,
                    "mod.1.source": 9,
                    "mod.1.dest": 1,
                    "mod.1.amount": 0.0009,
                    "voice.mode": 1,
                    "glide": 0.03,
                    "filter.type": 1,
                    "filter.cutoff": 6000,
                    "env.sustain": 0.8,
                },
            )
        ],
        ["Ensemble voices=3 mode=0 rate=0.4 depth=0.4"],
        HALL,
        root="C4",
    ),
    Rack(
        "Laser Lead",
        "Lead",
        "laser, pitch dive, sync",
        [
            Layer(
                "saw",
                type="wavetable",
                params={
                    "table": 0,
                    "pitchEnv.amount": 24,
                    "pitchEnv.time": 0.08,
                    "warp.mode": 1,
                    "warp.amount": 0.5,
                    "env.sustain": 0.7,
                    "env.release": 0.15,
                },
            )
        ],
        ["Delay sync=2 feedback=0.3 pingPong=1 mix=0.2"],
        root="C4",
    ),
]

# --- 4.2 plucks, bells, keys -----------------------------------------------------------------

PRESETS += [
    Preset(
        "Glass Pluck",
        "wavetable",
        "Pluck",
        "glass, pluck, digital",
        {
            "table": 2,
            "position": 0.7,
            "env.attack": 0.001,
            "env.decay": 0.25,
            "env.sustain": 0,
            "env.release": 0.3,
            "filter.type": 1,
            "filter.cutoff": 1500,
            "filter.envAmount": 4.8,
            "filterEnv.decay": 0.2,
            "filterEnv.sustain": 0,
        },
        root="C5",
    ),
    Preset(
        "Digicore Pluck",
        "va",
        "Pluck",
        "digicore, pluck, layered",
        {
            "osc1.wave": 1,
            "osc2.wave": 2,
            "osc2.level": 0.6,
            "osc2.fine": 5,
            "env.attack": 0.001,
            "env.decay": 0.18,
            "env.sustain": 0,
            "env.release": 0.15,
            "filter.type": 0,
            "filter.cutoff": 900,
            "filter.envAmount": 4,
            "filterEnv.decay": 0.15,
            "filterEnv.sustain": 0,
        },
        root="C5",
    ),
    Preset(
        "Music Box",
        "physical",
        "Keys/Mallet",
        "music box, toy, mallet",
        {
            "model": 2,
            "modes.table": 1,
            "exciter.hardness": 0.9,
            "modes.decay": 1.4,
            "modes.decayTilt": 1.5,
            "env.release": 1,
        },
        root="C6",
    ),
    Preset(
        "Toy Bell",
        "fm",
        "Keys/Mallet",
        "bell, toy, fm",
        {
            "algorithm": 1,
            "op1.ratio": 1,
            "op1.decay": 0.9,
            "op1.sustain": 0,
            "op2.ratio": 7.1,
            "op2.level": 0.4,
            "op2.decay": 0.25,
            "op2.sustain": 0,
        },
        root="C5",
    ),
    Preset(
        "Celesta Chime",
        "physical",
        "Keys/Mallet",
        "celesta, chime, glock",
        {"model": 2, "modes.table": 5, "exciter.hardness": 0.6, "modes.decay": 1.8},
        root="C5",
    ),
    Preset(
        "Bubble",
        "va",
        "Pluck",
        "bubble, sophie, pitch",
        {
            "osc1.wave": 0,
            "osc2.level": 0,
            "pitchEnv.amount": -12,
            "pitchEnv.time": 0.04,
            "pitchEnv.curve": 1,
            "env.attack": 0.001,
            "env.decay": 0.12,
            "env.sustain": 0,
            "env.release": 0.05,
        },
        root="C5",
    ),
    Preset(
        "Latex Perc",
        "physical",
        "Drums/Perc",
        "metallic, sophie, perc",
        {
            "model": 2,
            "modes.table": 13,
            "exciter.hardness": 0.85,
            "modes.decay": 0.35,
            "pitchEnv.amount": 7,
            "pitchEnv.time": 0.015,
        },
        root="C4",
    ),
    Preset(
        "Bit Keys",
        "va",
        "Keys/EP",
        "chip, bitcrushed, keys",
        {
            "osc1.wave": 2,
            "osc2.level": 0,
            "env.decay": 0.5,
            "env.sustain": 0.4,
            "env.release": 0.2,
        },
        root="C4",
    ),
]
RACKS += [
    Rack(
        "Plucked Synth Harp",
        "Pluck",
        "harp, pluck, physical",
        [
            Layer(
                "harp",
                type="physical",
                params={"model": 0, "string.brightness": 0.8, "string.decay": 2.5},
            )
        ],
        ["Ensemble voices=3 mode=1 rate=0.4 depth=0.4"],
        root="C4",
    ),
    Rack(
        "Bit Keys Crushed",
        "Keys/EP",
        "chip, bitcrushed",
        [Layer("keys", f"{H}Bit Keys")],
        ["Bitcrush bits=6 rate=11025"],
        root="C4",
    ),
    Rack(
        "EP Shimmer",
        "Keys/EP",
        "rhodes, fm, shimmer",
        [
            Layer(
                "ep",
                type="fm",
                params={
                    "algorithm": 5,
                    "op1.ratio": 1,
                    "op1.decay": 1.5,
                    "op1.sustain": 0.2,
                    "op2.ratio": 14,
                    "op2.level": 0.25,
                    "op2.decay": 0.12,
                    "op2.sustain": 0,
                    "op3.ratio": 1,
                    "op3.level": 0.7,
                    "op3.decay": 2,
                    "op3.sustain": 0.2,
                    "op4.ratio": 1,
                    "op4.level": 0.3,
                    "op4.decay": 0.8,
                    "op4.sustain": 0,
                },
            )
        ],
        ["Tremolo rate=4 depth=0.3 stereo=0.5"],
        {"space": (-12.0, ["Hall size=0.7 decay=2.5 shimmer=0.15 shimmerInterval=1"])},
        root="C4",
    ),
]

# --- 4.3 808s and basses ---------------------------------------------------------------------

SAW_BODY = Layer(
    "body",
    type="va",
    gain=-12,
    params={
        "osc1.wave": 1,
        "osc2.level": 0,
        "filter.type": 1,
        "filter.cutoff": 1000,
        "env.attack": 0.002,
        "env.decay": 1.2,
        "env.sustain": 0.6,
        "env.release": 0.2,
        "voice.mode": 2,
        "glide": 0.06,
    },
)
HYPER_808_CHAIN = [
    "Overdrive drive=24 tone=4000 tightness=30 mode=1 level=-18",
    "Clipper mode=1 drive=6 ceiling=-1",
    "ParametricEq band1.type=4 band1.freq=25",
]
BASS_MACROS = {
    "Drive": ["chain.1.drive range=10..40"],
    "Glide": ["layer.808.glide range=0.02..0.3", "layer.body.glide range=0.02..0.3"],
}
RACKS += [
    Rack(
        "Hyper 808",
        "Bass/808",
        "808, hyperpop, distorted",
        [Layer("808", "core/808 Long Glide"), SAW_BODY],
        HYPER_808_CHAIN,
        macros=BASS_MACROS,
        root="G1",
        tempo=160,
    ),
    Rack(
        "Gliding 808",
        "Bass/808",
        "808, glide, legato",
        [
            Layer(
                "808",
                "core/808 Long Glide",
                params={
                    "glide": 0.14,
                    "voice.mode": 2,
                    "pitchEnv.amount": 12,
                    "pitchEnv.time": 0.03,
                },
            ),
            Layer("body", type="va", gain=-12, params={**SAW_BODY.params, "glide": 0.14}),
        ],
        HYPER_808_CHAIN,
        macros=BASS_MACROS,
        root="G1",
        tempo=160,
    ),
    Rack(
        "Blown 808",
        "Bass/808",
        "808, blown out, distorted",
        [Layer("808", "core/808 Long Glide"), SAW_BODY],
        [*HYPER_808_CHAIN, "Distortion drive=18", "OTT depth=0.4", "Limiter ceiling=-1"],
        macros=BASS_MACROS,
        root="G1",
        tempo=160,
    ),
    Rack(
        "Complextro Grind",
        "Bass/Synth",
        "complextro, growl, grind",
        [
            Layer(
                "grind",
                type="wavetable",
                params={
                    "table": 0,
                    "position": 0.5,
                    "warp.mode": 6,
                    "warp.amount": 0.6,
                    "osc2.level": 0.5,
                    "osc2.semi": -12,
                    "env.sustain": 1,
                    "voice.mode": 1,
                },
            )
        ],
        [
            "Filter type=5 cutoff=400 resonance=0.6 lfo.sync=2 lfo.depth=1.5",
            "Clipper mode=1 drive=8",
            "OTT depth=0.6",
        ],
        macros={"Drive": ["chain.2.drive range=0..18"]},
        root="C2",
        tempo=128,
    ),
    Rack(
        "Aggressive Y2K Bass",
        "Bass/Synth",
        "y2k, aggressive, distorted",
        [
            Layer(
                "bass",
                type="va",
                params={
                    "osc1.wave": 2,
                    "osc2.wave": 1,
                    "osc2.level": 0.8,
                    "unison.voices": 3,
                    "unison.detune": 15,
                    "filter.drive": 2,
                    "env.sustain": 0.9,
                    "voice.mode": 1,
                },
            )
        ],
        [
            "Overdrive drive=18 tone=3500 level=-16",
            "Filter type=1 cutoff=900 resonance=0.3 follow.amount=0.5",
        ],
        macros={"Drive": ["chain.1.drive range=6..30"]},
        root="C2",
    ),
    Rack(
        "Bass Guitar Finger",
        "Bass/Acoustic",
        "bass guitar, finger, physical",
        [
            Layer(
                "bass",
                type="physical",
                params={"model": 0, "string.decay": 2.5, "string.damping": 0.6, "body.type": 0},
            )
        ],
        ["Compressor threshold=-20 ratio=4 attack=10 release=120", "Saturation model=1 drive=6"],
        root="E1",
    ),
    Rack(
        "Bass Guitar Pick",
        "Bass/Acoustic",
        "bass guitar, pick",
        [
            Layer(
                "bass",
                type="physical",
                params={
                    "model": 0,
                    "string.brightness": 0.8,
                    "exciter.hardness": 0.9,
                    "string.decay": 2,
                },
            )
        ],
        ["Overdrive drive=6 tone=5000 level=-12"],
        root="E1",
    ),
]
PRESETS += [
    Preset(
        "Sytrus FM Bass",
        "fm",
        "Bass/Synth",
        "fm, bass, punchy",
        {
            "algorithm": 1,
            "feedback": 0.3,
            "op1.ratio": 1,
            "op1.sustain": 0.8,
            "op2.ratio": 1,
            "op2.level": 0.6,
            "op2.decay": 0.3,
            "op2.sustain": 0.2,
            "mod.1.source": 1,
            "mod.1.dest": 14,
            "mod.1.amount": 0.4,
            "modEnv1.decay": 0.2,
            "voice.mode": 1,
        },
        root="C2",
    ),
    Preset(
        "Diva Mono Bass",
        "va",
        "Bass/Synth",
        "mono, warm, ladder",
        {
            "osc1.wave": 1,
            "osc2.level": 0,
            "filter.type": 0,
            "filter.cutoff": 600,
            "filter.resonance": 0.35,
            "filter.envAmount": 4.8,
            "filterEnv.decay": 0.25,
            "filterEnv.sustain": 0.1,
            "env.sustain": 0.9,
            "voice.mode": 2,
            "glide": 0.04,
        },
        root="C2",
    ),
]

# --- 4.4 guitars ------------------------------------------------------------------------------

CLEAN_GTR = {
    "model": 0,
    "string.decay": 3,
    "string.brightness": 0.65,
    "exciter.position": 0.2,
    "body.type": 1,
    "body.mix": 0.4,
}
DIST_GTR = {**CLEAN_GTR, "string.brightness": 0.75, "body.mix": 0.2}
CAB = 'Convolution ir="../irs/cab-4x12.wav" gain=0'
POWER_CHAIN = [
    "Overdrive drive=30 tone=3000 tightness=150 mode=1 level=-18",
    CAB,
    "ParametricEq band1.type=1 band1.freq=400 band1.gain=-3 band2.type=1 band2.freq=2500 "
    "band2.gain=2",
]
GTR_MACROS = {"Drive": ["chain.1.drive range=12..40"]}
RACKS += [
    Rack(
        "Emo Clean Arp",
        "Guitar",
        "emo, clean, arpeggio",
        [Layer("gtr", type="physical", params=CLEAN_GTR)],
        ["Ensemble voices=2 mode=0 rate=0.5 depth=0.4", "Delay sync=5 feedback=0.3 mix=0.25"],
        {"space": (-14.0, ["Hall size=0.5 decay=1.5"])},
        root="E3",
    ),
    Rack(
        "Power Chord Dist",
        "Guitar",
        "distorted, power chord, pop punk",
        [Layer("gtr", type="physical", params=DIST_GTR)],
        POWER_CHAIN,
        macros=GTR_MACROS,
        root="E2",
    ),
    Rack(
        "Palm Mute Chug",
        "Guitar",
        "palm mute, chug, distorted",
        [Layer("gtr", type="physical", params={**DIST_GTR, "mute": 1})],
        POWER_CHAIN,
        macros={"Mute": ["layer.gtr.mute range=0..1"], **GTR_MACROS},
        root="E2",
    ),
    Rack(
        "Shoegaze Wash",
        "Guitar",
        "shoegaze, wash, wide",
        [Layer("gtr", type="physical", params=DIST_GTR)],
        [*POWER_CHAIN, "Ensemble voices=6 mode=3 rate=0.3 depth=0.7"],
        {"space": (-6.0, ["Hall size=1 decay=8 shimmer=0.15 shimmerInterval=1"])},
        root="E2",
    ),
    Rack(
        "Acoustic Strum",
        "Guitar",
        "acoustic, strum",
        [
            Layer(
                "gtr",
                type="physical",
                params={**CLEAN_GTR, "body.mix": 0.8, "string.brightness": 0.55},
            )
        ],
        ['Convolution ir="../irs/body-acoustic-guitar.wav" gain=0 mix=0.5'],
        root="E3",
    ),
    Rack(
        "Lo-Fi Guitar",
        "Guitar",
        "lofi, tape, clean",
        [Layer("gtr", type="physical", params=CLEAN_GTR)],
        [
            "Ensemble voices=2 mode=0 rate=0.5 depth=0.4",
            "Tape wow.depth=0.3 flutter.depth=0.2 age=0.5 hiss=0.05",
        ],
        root="E3",
    ),
]

# --- 4.5 the General MIDI nostalgia set -------------------------------------------------------
# Each is the plain GM-style instrument, played back through a 22.05 kHz, 12-bit stage
# for the console crunch. Macro Era moves the rate (11-44 kHz), Crunch the bits.

GM_SOURCES: dict[str, tuple[str, str, dict[str, float]]] = {
    "GM Square Lead": (
        "va",
        "Lead",
        {"osc1.wave": 2, "osc2.level": 0, "env.sustain": 0.8, "env.release": 0.1},
    ),
    "GM Calliope": (
        "physical",
        "Woodwind",
        {"model": 3, "tube.kind": 0, "breath.pressure": 0.8, "breath.noise": 0.25},
    ),
    "GM Choir Aahs": (
        "additive",
        "Choir/Vocal",
        {
            "formant.vowelA": 0,
            "formant.vowelB": 0,
            "formant.amount": 0.9,
            "env.attack": 0.15,
            "env.sustain": 1,
            "env.release": 0.6,
            "vibrato.rate": 5,
            "vibrato.depthCents": 12,
        },
    ),
    "GM Strings": (
        "va",
        "Strings",
        {
            "osc1.wave": 1,
            "osc2.wave": 1,
            "osc2.level": 1,
            "osc2.fine": 8,
            "unison.voices": 3,
            "filter.type": 1,
            "filter.cutoff": 4000,
            "env.attack": 0.25,
            "env.sustain": 1,
            "env.release": 0.6,
        },
    ),
    "GM Pan Flute": (
        "physical",
        "Woodwind",
        {"model": 3, "tube.kind": 0, "breath.noise": 0.4, "env.attack": 0.05},
    ),
    "GM Celesta": ("physical", "Keys/Mallet", {"model": 2, "modes.table": 5, "modes.decay": 1.5}),
    "GM Music Box": (
        "physical",
        "Keys/Mallet",
        {"model": 2, "modes.table": 1, "exciter.hardness": 0.95, "modes.decay": 1.6},
    ),
    "GM Synth Brass": (
        "va",
        "Brass",
        {
            "osc1.wave": 1,
            "osc2.wave": 1,
            "osc2.level": 0.8,
            "osc2.fine": 6,
            "filter.type": 0,
            "filter.cutoff": 900,
            "filter.envAmount": 3,
            "filterEnv.attack": 0.03,
            "filterEnv.decay": 0.4,
            "filterEnv.sustain": 0.5,
            "env.attack": 0.02,
            "env.sustain": 0.9,
        },
    ),
}
ERA_STAGE = ["Bitcrush bits=12 rate=22050"]
ERA = "chain.1.rate range=11025..44100 curve=exponential(0.5)"
CRUNCH = "chain.1.bits range=16..6"


def era_macros(category: str) -> dict[str, list[str]]:
    """Era on Brightness (the sample rate is the brightness), Crunch on the category's
    drive-like slot: the taxonomy's names, so every pack's knobs mean the same."""
    from adx import taxonomy

    slots = taxonomy.category(category).macro_slots
    crunch = next(s for s in ("Drive", "Growl", "Texture", "Breath", "Bow", "Tone") if s in slots)
    names = {"Brightness": [ERA], crunch: [CRUNCH]}
    return {n: names[n] for n in slots if n in names}


for gm_name, (gm_type, gm_category, gm_params) in GM_SOURCES.items():
    RACKS.append(
        Rack(
            gm_name,
            gm_category,
            "gm, nostalgia, console, worlds",
            [Layer("voice", type=gm_type, params=gm_params)],
            ERA_STAGE,
            macros=era_macros(gm_category),
            root="C5" if "Box" in gm_name or "Celesta" in gm_name else "C4",
            tempo=90,
            folder="gm",
        )
    )
# The real thing beside them: the gm player (the shipped bank, or the system gm.dls)
# through the same stage, for the gate's A/B.
RACKS.append(
    Rack(
        "GM Bank",
        "Keys/EP",
        "gm, nostalgia, general midi",
        [Layer("gm", type="gm", params={"program": 80})],
        ERA_STAGE,
        macros=era_macros("Keys/EP"),
        root="C4",
        tempo=90,
        folder="gm",
        note="Program 81 (Square Lead); change program to A/B any GM sound.",
    )
)

# --- 4.6 pads and atmospheres ------------------------------------------------------------------

RACKS += [
    Rack(
        "Halo Pad",
        "Pad",
        "halo, formant, airy",
        [
            Layer(
                "pad",
                type="wavetable",
                params={
                    "table": 3,
                    "lfo.rate": 0.1,
                    "lfo.depth": 0.35,
                    "unison.voices": 3,
                    "unison.detune": 10,
                    "env.attack": 1.0,
                    "env.sustain": 1,
                    "env.release": 2,
                },
            )
        ],
        ["Ensemble voices=4 mode=2 rate=0.3 depth=0.6"],
        {"space": (-6.0, ["Hall size=1 decay=6 predelay=30"])},
        root="C3",
    ),
    Rack(
        "Nurture Air Pad",
        "Pad",
        "warm, airy, tape",
        [
            Layer(
                "pad",
                type="va",
                params={
                    "osc1.wave": 1,
                    "osc1.fine": -7,
                    "osc2.wave": 1,
                    "osc2.fine": 7,
                    "osc2.level": 1,
                    "filter.type": 1,
                    "filter.cutoff": 1800,
                    "env.attack": 1.2,
                    "env.sustain": 1,
                    "env.release": 2,
                },
            )
        ],
        ["Tape wow.depth=0.2 flutter.depth=0.1 age=0.3"],
        {"space": (-8.0, ["Hall size=0.9 decay=5"])},
        root="C3",
    ),
    Rack(
        "Computer Startup",
        "FX/Texture",
        "computer, startup, sweep",
        [
            Layer(
                "sweep",
                type="fm",
                params={
                    "algorithm": 1,
                    "op1.sustain": 1,
                    "op2.ratio": 2.01,
                    "op2.level": 0.5,
                    "op2.sustain": 1,
                    "pitchEnv.amount": -24,
                    "pitchEnv.time": 1.5,
                    "pitchEnv.curve": 1,
                },
            )
        ],
        ["Resonator voices=3 note1=0 note2=7 note3=12 feedback=0.8"],
        {"space": (-10.0, ["Hall size=0.8 decay=3"])},
        root="C4",
    ),
    Rack(
        "Gear Grind",
        "FX/Texture",
        "grind, gears, granular",
        [
            Layer(
                "grains",
                type="granular",
                params={
                    "source": 2,
                    "density": 80,
                    "size": 40,
                    "spray": 0.4,
                    "pitchJitter": 200,
                    "env.sustain": 1,
                },
            )
        ],
        [
            "Filter type=5 cutoff=300 resonance=0.5 lfo.sync=2 lfo.depth=1",
            "Clipper mode=1 drive=10",
        ],
        root="C3",
    ),
    Rack(
        "Choir Chop Pad",
        "Pad",
        "choir, chopped, stutter",
        [
            Layer(
                "choir",
                type="additive",
                params={
                    "formant.vowelA": 0,
                    "formant.vowelB": 1,
                    "formant.morph": 0.3,
                    "formant.amount": 0.9,
                    "env.attack": 0.05,
                    "env.sustain": 1,
                    "env.release": 0.4,
                },
            )
        ],
        ["GrossBeat pattern=3 length=2 depth=0.8"],
        {"space": (-10.0, ["Hall size=0.8 decay=3"])},
        root="C4",
        tempo=122,
    ),
]

# --- 4.7 vocal chains (for recorded vocals or Phase 19's Voice) --------------------------------

HARD_TUNE = [
    "PitchCorrect scale=1 retune=0 humanize=0 formant=1",
    "Compressor threshold=-18 ratio=4 attack=5 release=80",
    "ParametricEq band1.type=3 band1.freq=12000 band1.gain=3",
    "Clipper mode=0 drive=3 ceiling=-1",
]
CHAINS += [
    Chain(
        "Hard Tune",
        "Chain/Vocal",
        HARD_TUNE,
        "vocal, hard tune, hyperpop",
        macros={"Amount": ["chain.1.retune range=60..0"], "Drive": ["chain.4.drive range=0..12"]},
        note="Set key and scale on the first slot to the project's key.",
    ),
    Chain(
        "Chipmunk",
        "Chain/Vocal",
        ["PitchShifter semitones=7", "FormantFilter shift=-3 set=1", *HARD_TUNE],
        "vocal, pitched up, chipmunk",
    ),
    Chain(
        "Nightcore Up",
        "Chain/Vocal",
        ["PitchShifter semitones=4", "FormantFilter shift=-2 set=1 mix=0.5"],
        "vocal, nightcore",
        note="Raise the project tempo by 1.2x with it for the full nightcore effect.",
    ),
    Chain(
        "Pitched Down Duet",
        "Chain/Vocal",
        ["PitchShifter semitones=-12", "FormantFilter shift=4 set=1"],
        "vocal, pitched down, duet",
        sends={"space": (-10.0, ["Hall size=0.6 decay=2"])},
    ),
    Chain(
        "Vocal-to-Synth",
        "Chain/Vocal",
        [
            "Vocoder bands=32 carrier=1 carrierPitch=110 sibilance=0.3",
            "Ensemble voices=4 mode=2 rate=0.4 depth=0.5",
            "Filter type=1 cutoff=6000 resonance=0.1",
        ],
        "vocal, vocoder, synth",
    ),
    Chain(
        "Choir Stack",
        "Chain/Vocal",
        ["Hall size=0.8 decay=4 mix=0.3"],
        "vocal, choir, stack",
        sends={
            "octave up": (-6.0, ["PitchShifter semitones=12", "Ensemble voices=3 mode=0"]),
            "octave down": (-8.0, ["PitchShifter semitones=-12", "Ensemble voices=3 mode=0"]),
            "fifth": (-9.0, ["PitchShifter semitones=7", "Ensemble voices=3 mode=0"]),
            "unison": (-6.0, ["PitchShifter cents=8", "Ensemble voices=3 mode=1"]),
        },
    ),
    Chain(
        "Glitch Vocal",
        "Chain/Vocal",
        [
            "GrossBeat pattern=3 length=1 depth=1",
            "Bitcrush bits=8 rate=16000",
            "Delay sync=1 feedback=0.4 mix=0.3",
        ],
        "vocal, glitch, stutter",
    ),
    Chain(
        "Phone Vocal",
        "Chain/Vocal",
        [
            "ParametricEq band1.type=4 band1.freq=900 band2.type=5 band2.freq=3000",
            "Clipper mode=0 drive=10",
            "Bitcrush bits=10 rate=16000",
        ],
        "vocal, phone, lofi",
    ),
]

# --- 4.8 FX and drums ---------------------------------------------------------------------------

KIT = {
    "kick": ("core/909 Kick", "35..36"),
    "snare": ("core/909 Snare", "37..38"),
    "clap": ("core/808 Clap", "39..39"),
    "hat": ("core/909 Hat", "42..46"),
    "tomlow": ("core/808 Tom Low", "41..41"),
    "tommid": ("core/808 Tom Mid", "45..48"),
    "tomhigh": ("core/808 Tom High", "50..50"),
    "cymbal": ("core/808 Cymbal", "49..49"),
}
RACKS += [
    Rack(
        "Hyper Kit Crushed",
        "Drums/Kit",
        "hyperpop, kit, crushed",
        [
            Layer(role, preset, keys=keys, params={"tune": 1} if role in ("kick", "snare") else {})
            for role, (preset, keys) in KIT.items()
        ],
        [
            "Compressor threshold=-12 ratio=4 attack=10 release=80",
            "Clipper mode=1 drive=10 ceiling=-1",
            "OTT depth=0.3",
        ],
        macros={"Drive": ["chain.2.drive range=0..20"]},
        root="C2",
        tempo=160,
        note="core's Hyper Kit, a semitone up and harder.",
    ),
    Rack(
        "Crushed Snare",
        "Drums/Snare",
        "snare, crushed, distorted",
        [Layer("snare", "core/909 Snare"), Layer("clap", "core/808 Clap", gain=-4)],
        ["Clipper mode=1 drive=12 ceiling=-1", "Bitcrush bits=10 rate=22050"],
        root="D2",
    ),
    Rack(
        "Download Sweep",
        "FX/Riser",
        "sweep, download, frequency shift",
        [
            Layer(
                "sweep",
                type="va",
                params={
                    "osc1.wave": 1,
                    "noise.level": 0.3,
                    "pitchEnv.amount": -24,
                    "pitchEnv.time": 2,
                    "pitchEnv.curve": 1,
                    "env.attack": 0.5,
                    "env.sustain": 1,
                    "env.release": 0.5,
                },
            )
        ],
        ["FrequencyShifter shift=150 spread=40", "Filter type=3 cutoff=400"],
        {"space": (-10.0, ["Hall size=0.7 decay=2.5"])},
        root="C4",
    ),
    Rack(
        "Reverse Vocal Swell",
        "FX/Riser",
        "reverse, swell, granular",
        [
            Layer(
                "grains",
                type="granular",
                params={
                    "source": 1,
                    "scan": -0.6,
                    "size": 200,
                    "density": 40,
                    "spray": 0.2,
                    "env.attack": 1.5,
                    "env.sustain": 1,
                    "env.release": 0.2,
                    "level": 6,
                },
            )
        ],
        ["FormantFilter vowelA=0 vowelB=2 morph=0.4 set=1 gain=12"],
        {"space": (-4.0, ["Hall size=1 decay=5"])},
        root="C4",
    ),
]
PRESETS += [
    Preset(
        "Error Blip",
        "fm",
        "FX/Impact",
        "blip, error, glitch",
        {
            "algorithm": 1,
            "op1.decay": 0.08,
            "op1.sustain": 0,
            "op2.ratio": 3,
            "op2.level": 0.6,
            "op2.decay": 0.05,
            "op2.sustain": 0,
            "pitchEnv.amount": 12,
            "pitchEnv.time": 0.02,
        },
        root="C5",
    ),
]
CHAINS += [
    Chain(
        "Glitch Stutter",
        "Chain/Bus",
        ["GrossBeat pattern=5 length=1 depth=1", "VolumeShaper length=0 shape=0 depth=0.7"],
        "glitch, stutter",
    ),
]

# --- 5 templates and the demo ----------------------------------------------------------------

R = "hyperpop/"
HAT = {42: "x.x.x.x.x.x.x.x.", 36: "x.....x...x.....", 38: "....x.......x..."}
HAT_ROLL = {42: "x.x.xxx.x.x.xxxx", 36: "x.....x...x...x.", 38: "....x.......x..x"}
FOUR = {36: "x...x...x...x...", 39: "....x.......x...", 42: "..x...x...x...x."}


def hp_song(name: str, tempo: int, bars: int, parts: list[tuple[str, int, int, list]]) -> Song:
    tracks = [Track(sound, [(first, length, notes)]) for sound, first, length, notes in parts]
    return Song(name, tempo, tracks)


def chords(prog: list[list[int]], root: int, steps: int = 16, bars: int = 0) -> list:
    text = " ".join(",".join(str(d) for d in ch) + f":{steps}" for ch in prog)
    return line(text, root, bars=bars)


A = midi("A3")
TEMPLATES = [
    hp_song(
        "hyperpop_160",
        160,
        8,
        [
            (f"{R}kits/hyper-kit-crushed.adxrack", 0, 8, drums(HAT_ROLL, 8)),
            (
                f"{R}bass/hyper-808.adxrack",
                0,
                8,
                line("0:6 -:2 0:2 3:2 -:2 5:2 -:2 7:6 -:2 5:4 3:4", midi("G1"), 8),
            ),
            (
                f"{R}leads/hyper-saw.adxrack",
                0,
                8,
                line("7:2 10:2 12:4 10:2 7:2 5:4 7:2 3:2 0:4 -:8", midi("G4"), 8),
            ),
        ],
    ),
    hp_song(
        "worlds_90",
        90,
        8,
        [
            ("core/kits/808-kit.adxrack", 0, 8, drums(HAT, 8)),
            (
                f"{R}leads/worlds-saw-chords.adxrack",
                0,
                8,
                chords(
                    [[0, 4, 7, 11], [-3, 0, 4, 7], [-7, -3, 0, 5], [-5, -1, 2, 7]],
                    midi("C4"),
                    16,
                    8,
                ),
            ),
            (
                f"{R}gm/gm-celesta.adxrack",
                0,
                8,
                line("12:2 16:2 19:2 23:2 21:4 19:4 16:2 14:2 12:4 -:4 7:4", midi("C5"), 8),
            ),
        ],
    ),
    hp_song(
        "madeon_house_122",
        122,
        8,
        [
            ("core/kits/909-kit.adxrack", 0, 8, drums(FOUR, 8)),
            (
                f"{R}leads/worlds-saw-chords.adxrack",
                0,
                8,
                line("-:2 0,4,7:2 -:4 0,4,7:2 -:2 0,4,7:2 -:2", midi("F3"), 8),
            ),
            (
                f"{R}pads/choir-chop-pad.adxrack",
                0,
                8,
                chords([[0, 7, 12], [5, 9, 12]], midi("F3"), 32, 8),
            ),
        ],
    ),
    hp_song(
        "digicore_145",
        145,
        8,
        [
            ("core/kits/trap-kit.adxrack", 0, 8, drums(HAT_ROLL, 8)),
            (
                f"{R}guitars/emo-clean-arp.adxrack",
                0,
                8,
                line("0 7 12 16 19 16 12 7 -3 4 9 12 16 12 9 4", midi("E3"), 8),
            ),
            (
                f"{R}plucks/digicore-pluck.adxpreset",
                0,
                8,
                line("19:2 16:2 12:4 14:2 16:2 -:4", midi("E4"), 8),
            ),
            (f"{R}bass/gliding-808.adxrack", 0, 8, line("0:12 -:4 -3:8 5:8", midi("E1"), 8)),
        ],
    ),
]

DEMO = Song(
    "hyperpop_demo",
    160,
    [
        Track(
            f"{R}kits/hyper-kit-crushed.adxrack",
            [(4, 12, drums(HAT_ROLL, 12)), (20, 8, drums(HAT, 8))],
        ),
        Track(
            f"{R}bass/hyper-808.adxrack",
            [
                (8, 8, line("0:6 -:2 0:2 3:2 -:2 5:2 -:2 7:6 -:2 5:4 3:4", midi("G1"), 8)),
                (20, 8, line("0:16 5:16", midi("G1"), 8)),
            ],
        ),
        Track(
            f"{R}leads/hyper-saw.adxrack",
            [(8, 8, line("7:2 10:2 12:4 10:2 7:2 5:4 7:2 3:2 0:4 -:8", midi("G4"), 8))],
        ),
        Track(
            f"{R}keys/music-box.adxpreset",
            [(0, 8, line("12:2 15:2 19:2 22:2 19:4 15:4", midi("G4"), 8))],
        ),
        Track(
            f"{R}guitars/emo-clean-arp.adxrack",
            [(16, 12, line("0 7 12 15 19 15 12 7", midi("G3"), 12))],
        ),
        Track(
            f"{R}pads/halo-pad.adxrack",
            [
                (0, 8, chords([[0, 3, 7], [-4, 0, 3]], midi("G3"), 64, 8)),
                (24, 4, chords([[0, 3, 7, 10]], midi("G3"), 64, 4)),
            ],
        ),
        Track("core/fx/noise-riser-8.adxrack", [(4, 4, line("0:64", midi("C4")))]),
        Track("core/fx/impact.adxrack", [(8, 2, line("0:16", midi("C2")))]),
    ],
    note="28 bars from the hyperpop pack and core only: music box intro, the drop with "
    "Hyper 808 and Hyper Saw, a digicore guitar break.",
)

README = """# hyperpop

The Phase 14 pack (plans/phase_14.md): supersaws, gliding 808s, glassy plucks and bells,
emo and digicore guitars, a General-MIDI nostalgia set, pads, vocal chains and glitch FX.

Preset names describe sounds, never artists. The pack was researched against the work of
Porter Robinson, Ninajirachi, Madeon, glaive, Tiffany Day and underscores (and SOPHIE,
A. G. Cook and 100 gecs before them) - named here only as inspiration.

Built by `tools/packs/build_hyperpop.py`; the files here are its output.
"""


def copy_irs() -> None:
    src = Path(__file__).resolve().parents[2] / "docs" / "examples" / "generated" / "irs"
    dst = Path(__file__).resolve().parents[2] / "engine" / "preset" / "packs" / ID / "irs"
    dst.mkdir(parents=True, exist_ok=True)
    for name in ("cab-4x12.wav", "body-acoustic-guitar.wav"):
        shutil.copy2(src / name, dst / name)


PACK = Pack(
    ID,
    "Hyperpop",
    PLAN,
    "supersaws, 808s, plucks, guitars, GM nostalgia, vocal chains, glitch FX.",
    requires=["core"],
    presets=PRESETS,
    racks=RACKS,
    chains=CHAINS,
    templates=TEMPLATES,
    demo=DEMO,
    readme=README,
)

if __name__ == "__main__":
    _ = BAR
    copy_irs()
    sys.exit(main(PACK))
