"""Writes the last two packs (phase_19.md): `phonk` (drift, Memphis and Brazilian phonk,
widening `stakillaz`) and `vocal` (Voice settings, stacks and vocal chains), with their
templates and demos.

    python tools/packs/build_phonk_vocal.py [phonk|vocal|both] [--calibrate] [--check]

Voice presets hold settings only: a voicebank's licence usually forbids redistribution,
so the bank comes from the user's default-voicebank preference (app/adx/voicebank.py).
They are tuned for Kasane Teto on the user's machine and say so.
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
    Song,
    Track,
    drums,
    line,
    main,
    midi,
)

PLAN = "phase_19.md"
P = "phonk/"
V = "vocal/"

# --- 4 phonk ----------------------------------------------------------------------------------

COWBELL = {"keyTrack": 1, "decay": 0.35}
COWBELL_CHAIN = [
    "Overdrive drive=16 tone=5000 tightness=200 mode=1 level=-16",
    "ParametricEq band1.type=1 band1.freq=2000 band1.gain=4",
]
ROOM = {"room": (-16.0, ["Hall size=0.35 decay=0.7 predelay=6"])}
MEMPHIS_TAPE = "Tape wow.depth=0.3 flutter.depth=0.15 hiss=0.06 age=0.6 saturation=0.4"
STAKILLAZ_TAPE = "Bitcrush bits=10 rate=14000 mix=0.35"  # stakillaz/Memphis Tape's settings
GROWL_808 = [
    Layer("sub", "core/Sub Sine", slots=["Filter type=1 cutoff=120 resonance=0"]),
    Layer(
        "mid",
        "core/808 Long Glide",
        params={"glide": 0.15, "voice.mode": 2},
        # 8 dB over the sub and high-passed at 300 Hz: the growl is the mids, and the
        # sub's octave stays the sine's alone.
        gain=8,
        slots=[
            "Overdrive drive=28 tone=4000 tightness=40 mode=1 level=-18",
            "Clipper mode=1 drive=8",
            "ParametricEq band1.type=4 band1.freq=300 band1.q=0.9",
        ],
    ),
]
BASS_MACROS = {
    "Drive": ["layer.mid.chain.1.drive range=12..40"],
    "Glide": ["layer.mid.glide range=0.05..0.4", "layer.sub.glide range=0.05..0.4"],
}

PHONK_RACKS: list[Rack] = [
    Rack(
        "Drift Cowbell",
        "Drums/Perc",
        "cowbell, drift phonk, melodic",
        [Layer("bell", "core/808 Cowbell", params=COWBELL)],
        COWBELL_CHAIN,
        ROOM,
        {"Drive": ["chain.1.drive range=6..30"]},
        root="C5",
        tempo=150,
        note="core's 808 cowbell, key-tracked, played as the melody (C5 region).",
    ),
    Rack(
        "Drift Cowbell Wide",
        "Drums/Perc",
        "cowbell, wide",
        [
            Layer("left", "core/808 Cowbell", params=COWBELL, pitch=-8, pan=-0.3),
            Layer("right", "core/808 Cowbell", params=COWBELL, pitch=8, pan=0.3),
        ],
        COWBELL_CHAIN,
        {"space": (-10.0, ["Hall size=0.5 decay=1.2"])},
        root="C5",
        tempo=150,
    ),
    Rack(
        "Memphis Cowbell",
        "Drums/Perc",
        "cowbell, memphis, tape",
        [Layer("bell", "core/808 Cowbell", params=COWBELL)],
        ["Overdrive drive=8 tone=4500 level=-12", MEMPHIS_TAPE],
        ROOM,
        root="C5",
        tempo=70,
    ),
    Rack(
        "Cowbell Saturated Lead",
        "Lead",
        "cowbell, lead, saturated",
        [Layer("bell", "core/808 Cowbell", params=COWBELL)],
        [*COWBELL_CHAIN, "Clipper mode=1 drive=10", "Delay sync=5 feedback=0.35 mix=0.3"],
        root="C5",
        tempo=150,
    ),
    Rack(
        "Phonk 808 Growl",
        "Bass/808",
        "808, growl, distorted",
        GROWL_808,
        macros=BASS_MACROS,
        root="G1",
        tempo=150,
        note="A clean sub below 120 Hz under a distorted mid layer: the drift-phonk 808.",
    ),
    Rack(
        "Phonk 808 Slide",
        "Bass/808",
        "808, slide, glide",
        [
            GROWL_808[0],
            Layer(
                "mid",
                "core/808 Long Glide",
                params={"glide": 0.25, "voice.mode": 2},
                slots=GROWL_808[1].slots,
            ),
        ],
        macros=BASS_MACROS,
        root="G1",
        tempo=150,
    ),
    Rack(
        "Brazilian 808",
        "Bass/808",
        "808, brazilian, funk",
        [
            GROWL_808[0],
            Layer(
                "mid",
                "core/808 Long Glide",
                params={
                    "glide": 0.1,
                    "voice.mode": 2,
                    "env.decay": 0.6,
                    "env.sustain": 0.3,
                    "pitchEnv.amount": 12,
                    "pitchEnv.time": 0.03,
                },
                slots=[
                    "Overdrive drive=32 tone=4000 tightness=40 mode=1 level=-18",
                    "Clipper mode=1 drive=12",
                    "ParametricEq band1.type=4 band1.freq=80 band1.q=0.9",
                ],
            ),
        ],
        macros=BASS_MACROS,
        root="G1",
        tempo=130,
    ),
    Rack(
        "Memphis Kick",
        "Drums/Kick",
        "kick, memphis",
        [Layer("kick", "core/808 Kick Long", params={"keyTrack": 0, "tune": -5})],
        [MEMPHIS_TAPE, "Saturation model=1 drive=8"],
        root="C2",
        tempo=70,
    ),
    Rack(
        "Phonk Snare",
        "Drums/Snare",
        "snare, phonk",
        [Layer("snare", "core/909 Snare"), Layer("clap", "core/808 Clap", gain=-4)],
        ["Bitcrush bits=12 mix=0.3", MEMPHIS_TAPE],
        root="D2",
    ),
    Rack(
        "Phonk Hat Roll",
        "Drums/Hat",
        "hat, roll, trap",
        [Layer("hat", "core/Trap Hat")],
        ["Saturation model=1 drive=4"],
        root="F#2",
        note="Play it with core's trap_hats_rolls pattern.",
    ),
    Rack(
        "Tamborzao Perc",
        "Drums/Perc",
        "tamborzao, brazilian, perc",
        [
            Layer("conga", "core/808 Conga Mid", keys="60..64"),
            Layer("clave", "core/808 Clave", keys="75..77"),
            Layer("shaker", "core/Shaker", keys="70..70"),
        ],
        ["Compressor threshold=-16 ratio=4"],
        root="C4",
        tempo=130,
    ),
    Rack(
        "Dark Bell",
        "Keys/Mallet",
        "bell, dark, fm",
        [
            Layer(
                "bell",
                type="fm",
                params={
                    "algorithm": 1,
                    "op1.decay": 1.5,
                    "op1.sustain": 0,
                    "op2.ratio": 3.5,
                    "op2.level": 0.5,
                    "op2.decay": 0.7,
                    "op2.sustain": 0,
                },
            )
        ],
        [MEMPHIS_TAPE],
        {"space": (-10.0, ["Hall size=0.8 decay=3"])},
        root="C5",
    ),
    Rack(
        "Phonk Piano Lo-Fi",
        "Keys/Piano",
        "piano, lofi, cassette",
        [Layer("piano", "classical/Upright")],
        [
            "Tape wow.depth=0.5 flutter.depth=0.3 age=0.8 hiss=0.08 saturation=0.5",
            "Bitcrush bits=12",
        ],
        fallback="classical/Upright (Synth)",
        root="C4",
    ),
    Rack(
        "Drift Lead Screech",
        "Lead",
        "screech, drift, trashwave",
        [Layer("lead", "stakillaz/Screech Lead")],
        ["Clipper mode=1 drive=8", "OTT depth=0.4"],
        root="C4",
        tempo=150,
    ),
    Rack(
        "Phonk Riser",
        "FX/Riser",
        "riser, tape",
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
            )
        ],
        [MEMPHIS_TAPE],
        root="C4",
    ),
    Rack(
        "Phonk Impact",
        "FX/Impact",
        "impact, distorted",
        [Layer("drop", "core/Sub Drop"), Layer("crash", "core/808 Cymbal", gain=-8)],
        ["Distortion drive=12"],
        {"space": (-6.0, ["Hall size=0.9 decay=5"])},
        root="C2",
    ),
    Rack(
        "Vinyl Bed",
        "FX/Texture",
        "vinyl, crackle, tape",
        [Layer("crackle", "breakcore/Vinyl Crackle Source")],
        ["Gate threshold=-14 hold=2 release=3 range=-60", MEMPHIS_TAPE],
        root="C3",
    ),
    Rack(
        "Yabujin Pad",
        "Pad",
        "pad, yabujincore, crushed",
        [
            Layer(
                "pad",
                type="va",
                params={
                    "osc1.wave": 1,
                    "osc2.level": 0,
                    "sub.level": 0.5,
                    "unison.voices": 2,
                    "unison.detune": 6,
                    "filter.type": 0,
                    "filter.cutoff": 1600,
                    "env.attack": 1.5,
                    "env.sustain": 1,
                    "env.release": 3,
                },
            )
        ],
        ["Bitcrush bits=10 mix=0.5"],
        {"space": (-6.0, ["Hall size=1 decay=6"])},
        root="C3",
        note="ambient's Juno Pad, crushed.",
    ),
]
PHONK_KIT = [
    Layer("kick", "core/808 Kick Long", keys="35..36", params={"keyTrack": 0, "tune": -5}),
    Layer("snare", "core/909 Snare", keys="37..38"),
    Layer("clap", "core/808 Clap", keys="39..39"),
    Layer("hat", "core/Trap Hat", keys="42..46"),
    Layer("cowbell", "core/808 Cowbell", keys="56..56"),
    Layer("cymbal", "core/808 Cymbal", keys="49..49"),
]
PHONK_RACKS.append(
    Rack(
        "Phonk Kit",
        "Drums/Kit",
        "kit, phonk",
        PHONK_KIT,
        ["Bitcrush bits=12 mix=0.3", MEMPHIS_TAPE, "Compressor threshold=-12 ratio=4"],
        macros={"Drive": ["chain.3.threshold range=-6..-24"]},
        root="C2",
        tempo=130,
    )
)
PHONK_CHAINS = [
    Chain(
        "Memphis Vocal Chop",
        "Chain/Vocal",
        [
            "PitchShifter semitones=-3",
            "Bitcrush bits=11 mix=0.4",
            MEMPHIS_TAPE,
            "ParametricEq band1.type=4 band1.freq=300 band2.type=5 band2.freq=4000",
            "Delay sync=6 feedback=0.3 mix=0.25",
        ],
        "vocal, chop, memphis",
    ),
    Chain(
        "Chant Chop",
        "Chain/Vocal",
        [
            "PitchShifter semitones=-3",
            "Gate threshold=-30 hold=20 release=30",
            "Bitcrush bits=11 mix=0.4",
            "ParametricEq band1.type=4 band1.freq=300 band2.type=5 band2.freq=4000",
        ],
        "vocal, chant, brazilian",
    ),
    Chain(
        "Phonk Pump", "Chain/Kick", ["VolumeShaper length=2 shape=0 depth=0.9"], "pump, sidechain"
    ),
    Chain(
        "Memphis Tape Bus",
        "Chain/Bus",
        [MEMPHIS_TAPE, STAKILLAZ_TAPE],
        "tape, memphis, bus",
        note="Tape, then stakillaz's Memphis Tape (10 bits, 14 kHz) at its own mix.",
    ),
    Chain(
        "Blown Bus",
        "Chain/Bus",
        ["Distortion drive=4", "Clipper mode=0 drive=4"],
        "blown, bus",
        note="stakillaz's Blown Master, then a soft clip.",
    ),
]

PH = "phonk/"
COWBELL_LINE = "0:2 3:2 7:2 3:2 10:2 7:2 3:2 0:2"
PHONK_TEMPLATES = [
    Song(
        "drift_phonk_150",
        150,
        [
            Track(f"{PH}drums/drift-cowbell.adxrack", [(0, 8, line(COWBELL_LINE, midi("C5"), 8))]),
            Track(
                f"{PH}bass/phonk-808-growl.adxrack",
                [(0, 8, line("0:8 -:4 3:4 -2:8 5:8", midi("C2"), 8))],
            ),
            Track(
                f"{PH}kits/phonk-kit.adxrack",
                [
                    (
                        0,
                        8,
                        drums(
                            {
                                36: "x.....x...x.....",
                                38: "....x.......x...",
                                42: "x.x.x.x.xxx.x.xx",
                            },
                            8,
                        ),
                    )
                ],
            ),
        ],
    ),
    Song(
        "memphis_70",
        70,
        [
            Track(
                f"{PH}drums/memphis-cowbell.adxrack",
                [(0, 8, line("0:4 3:4 5:4 3:4", midi("C5"), 8))],
            ),
            Track(f"{PH}drums/memphis-kick.adxrack", [(0, 8, drums({36: "x.......x.x....."}, 8))]),
            Track(
                f"{PH}keys/phonk-piano-lo-fi.adxrack",
                [(0, 8, line("0,3,7:16 -4,0,3:16", midi("C4"), 8))],
            ),
        ],
    ),
    Song(
        "brazilian_phonk_130",
        130,
        [
            Track(
                f"{PH}bass/brazilian-808.adxrack",
                [(0, 8, line("0:3 0:3 0:2 3:3 3:3 5:2", midi("C2"), 8))],
            ),
            Track(
                f"{PH}drums/tamborzao-perc.adxrack",
                [(0, 8, drums({62: "x..x..x...x..x..", 76: "..x...x...x...x."}, 8))],
            ),
            Track(
                f"{PH}kits/phonk-kit.adxrack",
                [(0, 8, drums({36: "x..x..x...x.....", 38: "....x.......x..."}, 8))],
            ),
        ],
    ),
    Song(
        "trashwave_150",
        150,
        [
            Track(
                f"{PH}leads/drift-lead-screech.adxrack",
                [(0, 8, line("0:4 3:2 5:2 7:4 5:4", midi("C4"), 8))],
            ),
            Track(
                f"{PH}kits/phonk-kit.adxrack",
                [
                    (
                        0,
                        8,
                        drums(
                            {
                                36: "x...x...x...x...",
                                39: "....x.......x...",
                                46: "..x...x...x...x.",
                            },
                            8,
                        ),
                    )
                ],
            ),
            Track(f"{PH}bass/phonk-808-slide.adxrack", [(0, 8, line("0:16 -2:16", midi("C2"), 8))]),
        ],
        note="STAKILLAZ-style: four on the floor under a trashwave screech.",
    ),
]
PHONK_DEMO = Song(
    "phonk_demo",
    150,
    [
        Track(f"{PH}drums/drift-cowbell.adxrack", [(0, 16, line(COWBELL_LINE, midi("C5"), 16))]),
        Track(
            f"{PH}kits/phonk-kit.adxrack",
            [
                (
                    4,
                    12,
                    drums(
                        {36: "x.....x...x.....", 38: "....x.......x...", 42: "x.x.x.x.xxx.x.xx"}, 12
                    ),
                )
            ],
        ),
        Track(
            f"{PH}bass/phonk-808-growl.adxrack",
            [(4, 12, line("0:8 -:4 3:4 -2:8 5:8", midi("C2"), 12))],
        ),
        Track(
            f"{PH}pads/yabujin-pad.adxrack",
            [(0, 4, line("0,3,7:64", midi("C3"), 4)), (12, 4, line("0,3,7:64", midi("C3"), 4))],
        ),
    ],
    note="A drift-phonk cowbell melody, the growl 808 and the phonk kit.",
)

PHONK = Pack(
    "phonk",
    "Phonk",
    PLAN,
    "drift, Memphis and Brazilian phonk: cowbells, growl 808s, Memphis tape, chops.",
    requires=["core", "stakillaz", "classical", "breakcore"],
    racks=PHONK_RACKS,
    chains=PHONK_CHAINS,
    templates=PHONK_TEMPLATES,
    demo=PHONK_DEMO,
    readme="# phonk\n\nThe Phase 19 pack (plans/phase_19.md): drift phonk's cowbell melodies and "
    "growling 808s, Memphis tape and chops, Brazilian funk's slides and tamborzao - widening "
    "`stakillaz` (docs/STAKILLAZ.md), which is unchanged.\n\nBuilt by "
    "`tools/packs/build_phonk_vocal.py`; the files here are its output.\n",
)

# --- 5 vocal ----------------------------------------------------------------------------------

TETO = "Tuned for Kasane Teto; other banks may want gender or breathiness moved."


def voice(name: str, tags: str, **settings: float) -> Preset:
    base = {
        "gender": 0,
        "breathiness": 50,
        "peakCompression": 86,
        "vibrato.depth": 25,
        "vibrato.rate": 5.5,
        "vibrato.delay": 0.3,
    }
    params = {**base, **{k.replace("_", "."): v for k, v in settings.items()}}
    return Preset(
        name,
        "voice",
        "Choir/Vocal",
        f"voice, utau, {tags}",
        params,
        folder="voices",
        root="C4",
        note=TETO,
    )


VOICES = [
    voice("Natural", "natural"),
    voice(
        "Bright Pop",
        "pop, bright",
        gender=-15,
        breathiness=35,
        peakCompression=90,
        vibrato_depth=15,
    ),
    voice("Soft Whisper", "soft, whisper", breathiness=90, peakCompression=70, velocity=0.4),
    voice("Deep", "deep", gender=35, breathiness=45),
    voice("Child-like", "child-like", gender=-45, tuning=5),
    voice("Robotic", "robotic, hard tune", vibrato_depth=0, peakCompression=100, breathiness=20),
    voice(
        "Belt",
        "belt, power",
        gender=-5,
        breathiness=25,
        velocity=0.8,
        vibrato_depth=40,
        vibrato_delay=0.4,
    ),
    voice(
        "Ballad",
        "ballad, vibrato",
        breathiness=60,
        vibrato_depth=30,
        vibrato_rate=5,
        vibrato_delay=0.5,
    ),
]


def offset(ms: float) -> list[str]:
    return [f"Delay timeMs={ms:g} feedback=0 pingPong=0 dry=0 level=1"] if ms else []


STACKS = [
    Rack(
        "Double Track",
        "Choir/Vocal",
        "voice, double",
        [
            Layer("a", f"{V}Natural", pitch=-6, pan=-0.25),
            Layer("b", f"{V}Natural", pitch=6, pan=0.25, slots=offset(12)),
        ],
        folder="stacks",
        root="C4",
        note="Two takes: +-6 cents, 12 ms apart, panned 25 either way.",
    ),
    Rack(
        "Choir of One",
        "Choir/Vocal",
        "voice, choir, stack",
        [
            Layer(n, f"{V}Natural", pitch=p, pan=pan, params={"gender": g}, slots=offset(ms))
            for n, g, p, pan, ms in (
                ("a", -20, -8, -0.4, 0),
                ("b", -5, 4, -0.15, 8),
                ("c", 10, -4, 0.15, 17),
                ("d", 30, 8, 0.4, 25),
            )
        ],
        ["Ensemble voices=4 mode=2"],
        {"space": (-8.0, ["Hall size=0.8 decay=3"])},
        folder="stacks",
        root="C4",
        note="Four layers: four cache entries, the Voice cache's "
        "budget (voice_stack_cache_budget).",
    ),
    Rack(
        "Octave Stack",
        "Choir/Vocal",
        "voice, octave",
        [
            Layer("lead", f"{V}Natural"),
            Layer("high", f"{V}Natural", gain=-10, pitch=1200, params={"gender": -30}),
        ],
        folder="stacks",
        root="C4",
    ),
    Rack(
        "Harmony Third",
        "Choir/Vocal",
        "voice, harmony",
        [Layer("lead", f"{V}Natural"), Layer("third", f"{V}Natural", gain=-4, pitch=400)],
        folder="stacks",
        root="C4",
        note="A major third above; for the scale's own third use the piano "
        "roll's scale-degree transpose (+2 degrees).",
    ),
]
VOCAL_CHAINS = [
    Chain(
        "Hyperpop Hard Tune",
        "Chain/Vocal",
        [
            "PitchCorrect scale=1 retune=0 formant=1",
            "Compressor threshold=-18 ratio=4",
            "ParametricEq band1.type=3 band1.freq=12000 band1.gain=3",
            "Clipper mode=0 drive=1.5",
        ],
        "vocal, hard tune, voice",
        note="hyperpop's Hard Tune with a softer clip, for Voice.",
    ),
    Chain(
        "Vocaloid Duet",
        "Chain/Vocal",
        ["FormantFilter shift=-2 set=1 mix=0.6", "Delay sync=4 feedback=0.2 mix=0.2"],
        "vocal, duet, vocaloid",
        sends={"space": (-10.0, ["Hall size=0.7 decay=2.5"])},
        note="The robot-girl-and-human-boy duet idea: put it on the Voice part.",
    ),
    Chain(
        "Nightcore",
        "Chain/Vocal",
        ["PitchShifter semitones=4", "FormantFilter shift=-2 set=1 mix=0.5"],
        "vocal, nightcore",
    ),
    Chain(
        "Phonk Vocal",
        "Chain/Vocal",
        [
            "PitchShifter semitones=-5",
            "FormantFilter shift=3 set=1",
            MEMPHIS_TAPE,
            "Bitcrush bits=11 mix=0.3",
        ],
        "vocal, phonk, pitched down",
    ),
    Chain(
        "Radio",
        "Chain/Vocal",
        [
            "ParametricEq band1.type=4 band1.freq=400 band2.type=5 band2.freq=5000",
            "Saturation model=2 drive=8",
        ],
        "vocal, radio",
    ),
    Chain(
        "Airy Pop",
        "Chain/Vocal",
        [
            "Compressor threshold=-20 ratio=3",
            "ParametricEq band1.type=3 band1.freq=10000 band1.gain=4",
        ],
        "vocal, airy, pop",
        sends={"plate": (-12.0, ['Convolution ir="../irs/plate-short.wav" gain=0'])},
    ),
    Chain(
        "Distorted Scream",
        "Chain/Vocal",
        [
            "Clipper mode=1 drive=12",
            "Overdrive drive=20 tone=4000 level=-16",
            "Filter type=2 cutoff=1500 resonance=0.3",
        ],
        "vocal, scream, distorted",
    ),
    Chain(
        "Telephone",
        "Chain/Vocal",
        [
            "ParametricEq band1.type=4 band1.freq=500 band2.type=5 band2.freq=3400",
            "Clipper mode=0 drive=8",
            "Bitcrush bits=8 rate=8000",
        ],
        "vocal, telephone",
    ),
]
VOCAL_DEMO = Song(
    "vocal_demo",
    100,
    [
        Track(
            f"{V}voices/natural.adxpreset",
            [(0, 8, line("0:4 2:4 4:8 7:4 4:4 2:8", midi("C4"), 8))],
            name="Voice",
        ),
        Track(f"{V}stacks/harmony-third.adxrack", [(4, 4, line("0:8 4:8", midi("C4"), 4))]),
        Track("hyperpop/plucks/glass-pluck.adxpreset", [(0, 8, line("0 7 12 7", midi("C4"), 8))]),
    ],
    note="Needs a voicebank to sound: set Preferences > Paths > Default voicebank (docs/vocal.md).",
)
VOCAL = Pack(
    "vocal",
    "Vocal",
    PLAN,
    "Voice-instrument settings, vocal stacks and vocal chains; no voicebank is shipped.",
    requires=["core"],
    presets=VOICES,
    racks=STACKS,
    chains=VOCAL_CHAINS,
    demo=VOCAL_DEMO,
    readme="# vocal\n\nThe Phase 19 pack (plans/phase_19.md): the "
    "Voice instrument's singing styles "
    "as presets, layered stacks and chains for Voice or recorded vocals. The presets hold "
    "settings only - no voicebank ships, as their licences usually forbid it. Set "
    "Preferences > Paths > Default voicebank to your UTAU bank (docs/vocal.md). Tuned for "
    "Kasane Teto.\n\nBuilt by `tools/packs/build_phonk_vocal.py`; the files here are its output.\n",
)


def copy_irs() -> None:
    import shutil

    from packlib import PACKS, REPO

    src = REPO / "docs" / "examples" / "generated" / "irs" / "plate-short.wav"
    dst = PACKS / "vocal" / "irs"
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst / src.name)


if __name__ == "__main__":
    which = (
        sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] in ("phonk", "vocal", "both") else "both"
    )
    argv = [a for a in sys.argv[1:] if a not in ("phonk", "vocal", "both")]
    code = 0
    if which in ("phonk", "both"):
        code |= main(PHONK, argv)
    if which in ("vocal", "both"):
        copy_irs()
        code |= main(VOCAL, argv)
    sys.exit(code)
