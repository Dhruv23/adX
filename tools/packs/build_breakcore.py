"""Writes the `breakcore` pack (phase_18.md): ten original breaks performed in adX and
their Slicer racks, reese/neuro/sub basses, jungle drums and FX, pads, chains, six
templates (one in 7/4) and docs/examples/breakcore_demo.adx.

    python tools/packs/build_breakcore.py [--calibrate] [--check] [--render]

Each break is an `.adx` performance in breaks/src/ (the acoustic kit, ghost notes,
swing, a seeded humanize). --render renders them to the library store's
rendered/breakcore/ folder, slices each at its onsets (tools/packs/import_break.py) into
`<Break> Slices`, and writes breaks/src/renders.sha256. The committed breaks/src/hashes.txt
is each performance rendered with no library store (its fallbacks): what
breaks_render_deterministic holds every machine to.

No third-party break is shipped; the Amen break is not here, by design.
"""

from __future__ import annotations

import hashlib
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from packlib import (
    PACKS,
    REPO,
    STEP,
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

ID = "breakcore"
PLAN = "phase_18.md"
B = f"{ID}/"
SRC = PACKS / ID / "breaks" / "src"

# --- 4.1 the breaks: performances on the acoustic kit ----------------------------------------
# GM keys: 36 kick, 38 snare, 37 side stick, 42 closed hat, 46 open hat, 44 pedal hat,
# 49 crash, 51 ride, 53 ride bell, 45/47/50 toms. "X" accent, "x" hit, "g" ghost.

BREAKS: dict[str, tuple[int, str, dict[int, str], str]] = {
    "Think Funky": (
        112,
        "core/kits/acoustic-studio-kit.adxrack",
        {
            36: "x.....x...x.....x.........x.....x.....x...x.....x.........x...x.",
            38: "....X..g.g..X..g....X..g.g.gX...g...X..g.g..X..g....X..g.g..X.gg",
            42: "x.x.x.x.x.x.x.x.x.x.x.x.x.x.x.x.x.x.x.x.x.x.x.x.x.x.x.x.x.x.x...",
            46: "..............................x...............................x.",
        },
        "a four-bar funk break, ghost-snare heavy, swung 16ths",
    ),
    "Hot Pants Style": (
        105,
        "core/kits/acoustic-studio-kit.adxrack",
        {
            36: "x.x.......x.x...x.x.......x.x...",
            38: "...gX.......gX......gX.......gX..",
            42: "x.xxx.xxx.xxx.xxx.xxx.xxx.xxx.xx",
        },
        "tight and dry, snare on 2 and 4 with flams",
    ),
    "Ride Shuffle": (
        140,
        "core/kits/acoustic-studio-kit.adxrack",
        {
            51: "x..x.xx..x.xx..x.xx..x.xx..x.xx.",
            36: "x.........x.....x.........x.....",
            38: "....g.......x.......g.......x..g",
            44: "....x.......x.......x.......x...",
        },
        "a ride-led jazz break",
    ),
    "Gospel Crash": (
        136,
        "core/kits/acoustic-studio-kit.adxrack",
        {
            36: "x.x.......xx......x.......x.....",
            38: "....x..g.g..x..g....x..g.g..x.g.",
            42: "x.x.x.x.x.x.x.x.x.x.x.x.x.x.....",
            49: "X.............................X.",
        },
        "wide and roomy with crash accents: the idiom, original notes",
    ),
    "Tight Funk": (
        100,
        "core/kits/acoustic-studio-kit.adxrack",
        {
            36: "x..x..x...x.....",
            38: "....x..g.g..x...",
            42: "xxxxxxxxxxxxxxxx",
        },
        "one bar, very dry, for chopping",
    ),
    "Rock Room": (
        95,
        "core/kits/acoustic-studio-kit.adxrack",
        {
            36: "x.......x.x.....x.......x.x.....",
            38: "....X.......X.......X.......X...",
            42: "x.x.x.x.x.x.x.x.x.x.x.x.........",
            45: "........................x.x.....",
            47: "............................x.x.",
        },
        "big room toms and kick",
    ),
    "Brush Shuffle": (
        90,
        "core/kits/acoustic-studio-kit.adxrack",
        {
            38: "g.gg.gg.gg.gg.gg.gg.gg.gg.gg.gg.",
            36: "x.........x.....x.........x.....",
            44: "....x.......x.......x.......x...",
        },
        "a brushed shuffle (soft snare swirls)",
    ),
    "Machine Break": (
        120,
        "core/kits/909-kit.adxrack",
        {
            36: "x.....x...x.....x.....x.x.......",
            38: "....x..g.g..x.......x..g.g..x.g.",
            42: "x.xxx.x.x.xxx.x.x.xxx.x.x.xxx.x.",
        },
        "the 808 and 909 voices played as a break",
    ),
    "Rope Snare Break": (
        110,
        "core/kits/acoustic-studio-kit.adxrack",
        {
            38: "x.gx.gx.x.gx.gx.x.gx.gx.x.gxxxxx",
            36: "x.......x.......x.......x.......",
        },
        "march-ish, on the rope-tension snare",
    ),
}
BREAK_SWING = 0.18  # of a 16th, on the off-16ths


def performance(rows: dict[int, str], seed: int) -> list[tuple[int, int, int, int]]:
    """Notes from the grid with swing and a seeded humanize (+-20 ticks, +-8 velocity)."""
    rng = random.Random(seed)
    out = []
    for start, length, key, vel in drums(rows):
        step = start // STEP
        if step % 2 == 1:
            start += int(BREAK_SWING * STEP)
        start = max(0, start + rng.randint(-20, 20))
        vel = max(1, min(127, vel + rng.randint(-8, 8)))
        out.append((start, length, key, vel))
    return sorted(out)


def break_song(name: str) -> Song:
    tempo, kit, rows, _ = BREAKS[name]
    bars = max(1, max(len(r) for r in rows.values()) // 16)
    seed = int(hashlib.sha256(name.encode()).hexdigest()[:8], 16)
    return Song(slug(name), tempo, [Track(kit, [(0, bars, performance(rows, seed))], name="Kit")])


def write_breaks() -> list[Path]:
    out = []
    for name, (_tempo, _kit, _rows, feel) in BREAKS.items():
        song = break_song(name)
        out.append(
            song.write(
                SRC / f"{slug(name)}.adx", f"{PLAN} 4.1: {name}, {feel}. An original performance."
            )
        )
    # Lo-Fi Vinyl Break: Think Funky through tape, 12 bits and a 9 kHz low-pass.
    lofi = break_song("Think Funky")
    lofi.name = "lo-fi-vinyl-break"
    path = lofi.write(
        SRC / "lo-fi-vinyl-break.adx", f"{PLAN} 4.1: Lo-Fi Vinyl Break, Think Funky on tape."
    )
    text = path.read_text(encoding="utf-8")
    master = 'INSERT 1 name="Master"\n'
    slots = (
        "  SLOT 900 Tape age=0.6 hiss=0.08 wow.depth=0.3\n"
        "  SLOT 901 Bitcrush bits=12\n"
        "  SLOT 902 Filter type=1 cutoff=9000\n"
    )
    path.write_text(text.replace(master, master + slots, 1), encoding="utf-8", newline="\n")
    out.append(path)
    return out


ALL_BREAKS = [*BREAKS, "Lo-Fi Vinyl Break"]


def render_breaks() -> list[Path]:
    """The performances rendered into the store, sliced into `<Break> Slices` presets."""
    import import_break
    import render_multisample

    from adx import engine_bridge
    from adx.engine_bridge import Project

    store = render_multisample.default_out() / ID
    store.mkdir(parents=True, exist_ok=True)
    sums = []
    written = []
    for name in ALL_BREAKS:
        src = SRC / f"{slug(name)}.adx"
        project, diagnostics = Project.load(str(src))
        assert not diagnostics, (name, diagnostics)
        wav = store / f"{slug(name)}.wav"
        engine_bridge.render_to_file(project, str(wav), tail_seconds=0.0)
        sums.append(f"{hashlib.sha256(wav.read_bytes()).hexdigest()}  {ID}/{wav.name}")
        tempo = BREAKS.get(name, BREAKS["Think Funky"])[0]
        text, _points, _ = import_break.import_break(
            wav,
            f"{name} Slices",
            ID,
            bpm=tempo,
            lib_path=f"lib://rendered/{ID}/{wav.name}",
            fallback=f"{B}Break Fallback",
            comment=f"{PLAN} 4.1: {name}, rendered from "
            f"breaks/src/{src.name} and sliced at its onsets.",
        )
        target = PACKS / ID / "breaks" / f"{slug(name)}-slices.adxpreset"
        target.write_text(text, encoding="utf-8", newline="\n")
        written.append(target)
    (SRC / "renders.sha256").write_text("\n".join(sums) + "\n", encoding="utf-8", newline="\n")
    return written


def fallback_hashes() -> None:
    """Each performance rendered with an empty library store, hashed: breaks/src/hashes.txt."""
    import os
    import subprocess

    probe = (
        "import hashlib, sys, tempfile, pathlib\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from adx import engine_bridge\n"
        "from adx.engine_bridge import Project\n"
        "for src in sorted(pathlib.Path(sys.argv[2]).glob('*.adx')):\n"
        "    p, d = Project.load(str(src))\n"
        "    out = pathlib.Path(tempfile.gettempdir()) / ('adx-break-' + src.stem + '.wav')\n"
        "    engine_bridge.render_to_file(p, str(out), tail_seconds=0.0)\n"
        "    print(src.name, hashlib.sha256(out.read_bytes()).hexdigest())\n"
    )
    empty = REPO / "build" / "empty-library-store"
    empty.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "ADX_LIBRARY_STORE": str(empty)}
    done = subprocess.run(
        [sys.executable, "-c", probe, str(REPO / "app"), str(SRC)],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    lines = [ln for ln in done.stdout.splitlines() if ln.endswith(tuple("0123456789abcdef"))]
    header = "# breaks_render_deterministic: each performance rendered with no library store.\n"
    (SRC / "hashes.txt").write_text(
        header + "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
    )


BREAK_CHAIN = [
    "Compressor threshold=-18 ratio=6 attack=2 release=60",
    "Saturation model=1 drive=6",
    "Clipper mode=0 drive=3 ceiling=-1",
]
BREAK_MACROS = {
    "Pitch": ["layer.break.tune range=-1200..1200"],
    "Decay": ["layer.break.env.release range=0.005..0.4 curve=exponential(0.4)"],
    "Drive": ["chain.3.drive range=0..18"],
    "Space": ["send.room.level range=-40..-4"],
}
PRESETS: list[Preset] = [
    Preset(
        "Break Fallback",
        "drumsynth",
        "Drums/Kit",
        "kit, fallback",
        {"model": 5},
        root="C3",
        note="What the Slices presets play where their renders are missing: a General MIDI kit.",
    ),
]
RACKS: list[Rack] = [
    Rack(
        name,
        "Drums/Break",
        f"break, {BREAKS.get(name, BREAKS['Think Funky'])[3].split(',')[0]}",
        [Layer("break", f"{B}{name} Slices")],
        BREAK_CHAIN,
        {"room": (-18.0, ["Hall size=0.4 decay=0.8 predelay=6"])},
        BREAK_MACROS,
        root="C3",
        tempo=BREAKS.get(name, BREAKS["Think Funky"])[0],
        folder="breaks",
        note="The slices through the break chain; Pitch, Decay, Drive (crush) and Space (room).",
    )
    for name in ALL_BREAKS
]

# --- 4.3 basses -------------------------------------------------------------------------------

REESE = {
    "osc1.wave": 1,
    "osc1.fine": -25,
    "osc2.wave": 1,
    "osc2.fine": 25,
    "osc2.level": 1,
    "sub.level": 0.6,
    "filter.type": 0,
    "filter.cutoff": 900,
    "filter.resonance": 0.3,
    "env.sustain": 1,
    "env.release": 0.15,
    "voice.mode": 2,
    "glide": 0.08,
}
BASS = {
    "Brightness": ["layer.reese.filter.cutoff range=200..3000 curve=exponential(0.4)"],
    "Drive": ["chain.1.drive range=0..24"],
}
RACKS += [
    Rack(
        "Reese Classic",
        "Bass/Reese",
        "reese, dnb, jungle",
        [Layer("reese", type="va", params=REESE)],
        ["Overdrive drive=8 tone=3000 level=-12"],
        macros=BASS,
        root="C2",
        tempo=174,
    ),
    Rack(
        "Reese Wide",
        "Bass/Reese",
        "reese, wide",
        [Layer("reese", type="va", params={**REESE, "unison.voices": 2, "unison.spread": 0.8})],
        [
            "Overdrive drive=8 tone=3000 level=-12",
            "Phaser rate=0.15 depth=0.5",
            "StereoImager width=1.2 lowWidth=0 crossover=150",
        ],
        macros=BASS,
        root="C2",
        tempo=174,
    ),
    Rack(
        "Reese Dark",
        "Bass/Reese",
        "reese, dark",
        [Layer("reese", type="va", params={**REESE, "filter.cutoff": 400})],
        ["Saturation model=0 drive=10"],
        macros={"Brightness": BASS["Brightness"], "Drive": ["chain.1.drive range=0..24"]},
        root="C2",
        tempo=174,
    ),
    Rack(
        "Wobble Reese",
        "Bass/Reese",
        "reese, wobble",
        [
            Layer(
                "reese",
                type="va",
                params={**REESE, "lfo1.sync": 6, "lfo1.target": 2, "lfo1.depth": 0.6},
            )
        ],
        ["Overdrive drive=8 tone=3000 level=-12"],
        macros=BASS,
        root="C2",
        tempo=174,
    ),
    Rack(
        "Neuro Bass",
        "Bass/Synth",
        "neuro, growl, dnb",
        [
            Layer(
                "growl",
                type="wavetable",
                params={
                    "table": 0,
                    "position": 0.6,
                    "warp.mode": 6,
                    "warp.amount": 0.3,
                    "osc2.level": 0.5,
                    "osc2.semi": -12,
                    "mod.1.source": 1,
                    "mod.1.dest": 12,
                    "mod.1.amount": 0.5,
                    "modEnv1.decay": 0.4,
                    "modEnv1.sustain": 0.3,
                    "env.sustain": 1,
                    "voice.mode": 2,
                },
            ),
            Layer("reese", type="va", gain=-6, params=REESE),
            Layer("sub", "core/Sub Sine", gain=-3),
        ],
        [
            "Filter type=5 cutoff=500 resonance=0.6 lfo.sync=2 lfo.depth=1.5",
            "Clipper mode=1 drive=12",
            "OTT depth=0.5",
            "ParametricEq band1.type=6 band1.freq=800 band1.q=4",
            "Clipper mode=0 drive=3",
        ],
        macros={
            "Drive": ["chain.2.drive range=4..24"],
            "Movement": ["chain.1.lfo.depth range=0..3"],
        },
        root="C2",
        tempo=174,
    ),
    Rack(
        "Neuro Stab",
        "Bass/Synth",
        "neuro, stab",
        [
            Layer(
                "growl",
                type="wavetable",
                params={
                    "table": 0,
                    "position": 0.6,
                    "warp.mode": 6,
                    "warp.amount": 0.5,
                    "env.decay": 0.25,
                    "env.sustain": 0,
                },
            )
        ],
        ["Clipper mode=1 drive=12", "OTT depth=0.5"],
        root="C2",
        tempo=174,
    ),
    Rack(
        "Hoover DnB",
        "Bass/Synth",
        "hoover, dnb",
        [
            Layer(
                "hoover",
                type="va",
                params={
                    "osc1.wave": 1,
                    "osc2.wave": 4,
                    "osc2.level": 0.9,
                    "osc1.octave": -1,
                    "osc2.octave": -1,
                    "lfo2.rate": 6.5,
                    "lfo2.target": 5,
                    "lfo2.depth": 0.6,
                    "pitchEnv.amount": -12,
                    "pitchEnv.time": 0.18,
                    "filter.type": 0,
                    "filter.cutoff": 1500,
                    "filter.resonance": 0.4,
                    "env.sustain": 0.9,
                    "voice.mode": 2,
                },
            )
        ],
        ["Ensemble voices=4 mode=2 rate=0.8 depth=0.8"],
        root="C2",
        tempo=174,
        note="hardcore's Hoover (Juno A), an octave down and low-passed.",
    ),
    Rack(
        "808 Roller",
        "Bass/808",
        "808, roller, dnb",
        [Layer("808", "core/808 Long Glide")],
        ["Overdrive drive=22 tone=4000 level=-16", "Clipper mode=0 drive=6"],
        root="G1",
        tempo=174,
    ),
]
PRESETS += [
    Preset(
        "Jungle Sub",
        "va",
        "Bass/Sub",
        "sub, jungle, rolling",
        {
            "osc1.wave": 0,
            "osc2.level": 0,
            "pitchEnv.amount": 5,
            "pitchEnv.time": 0.04,
            "env.sustain": 1,
            "env.release": 0.1,
            "voice.mode": 2,
            "glide": 0.12,
        },
        root="C2",
    ),
    Preset(
        "Ragga Sub Slide",
        "va",
        "Bass/Sub",
        "sub, slide, ragga",
        {
            "osc1.wave": 0,
            "osc2.level": 0,
            "pitchEnv.amount": 5,
            "pitchEnv.time": 0.04,
            "env.sustain": 1,
            "env.release": 0.1,
            "voice.mode": 2,
            "glide": 0.3,
        },
        root="C2",
    ),
    Preset(
        "DnB Kick",
        "drumsynth",
        "Drums/Kick",
        "kick, dnb",
        {
            "model": 0,
            "character": 1,
            "tune": 3,
            "decay": 0.18,
            "click": 0.8,
            "pitchDrop": 26,
            "pitchTime": 0.02,
            "drive": 4,
        },
        root="C2",
    ),
    Preset(
        "Rimshot Snap",
        "drumsynth",
        "Drums/Perc",
        "rim, snap",
        {"model": 8, "tone": 0.8, "decay": 0.06},
        root="C2",
    ),
    Preset(
        "Ride Bell",
        "drumsynth",
        "Drums/Cymbal",
        "ride, bell",
        {"model": 7, "decay": 1.5, "tone": 0.95, "noise": 0.1},
        root="C2",
    ),
    Preset(
        "Vinyl Crackle Source",
        "va",
        "FX/Texture",
        "vinyl, crackle",
        {
            "osc1.level": 0,
            "osc2.level": 0,
            "noise.level": 1,
            "env.sustain": 1,
            "env.release": 0.5,
            "filter.type": 2,
            "filter.cutoff": 3000,
            "filter.resonance": 0.4,
        },
        root="C3",
    ),
]

# --- 4.4 drums and FX, 4.5 pads and textures ------------------------------------------------------

RACKS += [
    Rack(
        "Jungle Snare",
        "Drums/Snare",
        "snare, jungle",
        [Layer("snare", "core/Acoustic Snare", params={"tune": 400, "env.release": 0.08})],
        ["Compressor threshold=-18 ratio=4 attack=2"],
        fallback="core/909 Snare",
        root="D2",
    ),
    Rack(
        "Ghost Hat",
        "Drums/Hat",
        "hat, ghost",
        [Layer("hat", "core/Acoustic Hat", gain=-8, params={"velocity": 0.4})],
        fallback="core/808 Closed Hat",
        root="F#2",
    ),
    Rack(
        "Time-Stretch Smear",
        "FX/Texture",
        "granular, stretch, smear",
        [
            Layer(
                "grains",
                type="granular",
                params={
                    "source": 2,
                    "size": 60,
                    "scan": 0.05,
                    "density": 60,
                    "spray": 0.1,
                    "env.sustain": 1,
                    "level": 0,
                },
            )
        ],
        ["Bitcrush bits=12 mix=0.4"],
        root="C3",
        note="Grains of a saw tone, not a break render, so it plays "
        "anywhere; drop a break on the channel to smear it.",
    ),
    Rack(
        "Dub Siren",
        "FX/Riser",
        "dub, siren",
        [
            Layer(
                "siren",
                type="va",
                params={
                    "osc1.wave": 2,
                    "osc2.level": 0,
                    "lfo1.shape": 4,
                    "lfo1.rate": 6,
                    "lfo1.target": 1,
                    "lfo1.depth": 0.3,
                    "env.sustain": 1,
                },
            )
        ],
        ["Delay sync=5 feedback=0.8 mix=0.4"],
        {"space": (-8.0, ["Hall size=0.8 decay=3"])},
        root="C4",
    ),
    Rack(
        "Rave Stab",
        "Keys/Organ",
        "rave, stab, organ",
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
        root="C4",
    ),
    Rack(
        "Amen-Free Crash",
        "Drums/Cymbal",
        "crash, long",
        [Layer("crash", "core/Crash", params={"env.release": 4})],
        sends={"space": (-10.0, ["Hall size=0.8 decay=3"])},
        fallback="core/808 Cymbal",
        root="C#3",
    ),
    Rack(
        "Vinyl Crackle",
        "FX/Texture",
        "vinyl, crackle, bed",
        [Layer("crackle", f"{B}Vinyl Crackle Source")],
        ["Gate threshold=-14 hold=2 release=3 range=-60", "Tape age=0.6 hiss=0.05"],
        root="C3",
    ),
    Rack(
        "Tape Stop Break",
        "FX/Impact",
        "tape stop, break",
        [Layer("break", f"{B}Think Funky Slices")],
        ["GrossBeat pattern=4 length=3 depth=1", *BREAK_CHAIN],
        root="C3",
        tempo=112,
    ),
    Rack(
        "Reverse Break Swell",
        "FX/Riser",
        "reverse, break, swell",
        [Layer("break", f"{B}Think Funky Slices")],
        ["GrossBeat pattern=2 length=2 depth=1"],
        {"space": (-4.0, ["Hall size=0.9 decay=4"])},
        root="C3",
        tempo=112,
    ),
    Rack(
        "Jungle Pad",
        "Pad",
        "pad, jungle, strings",
        [Layer("strings", "classical/Violin Section Sustain")],
        ["Filter type=1 cutoff=2000"],
        {"space": (-6.0, ["Hall size=0.9 decay=5"])},
        fallback="classical/Violin Section (Synth)",
        root="C3",
    ),
    Rack(
        "Atmospheric Breakcore Pad",
        "Pad",
        "pad, atmospheric, breakcore",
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
        ["Tape age=0.4 wow.depth=0.3"],
        {"space": (-4.0, ["Hall size=1 decay=7 shimmer=0.3 shimmerInterval=1"])},
        root="C3",
        note="ambient's Juno Pad, on tape into a shimmer.",
    ),
    Rack(
        "Orchestral Hit",
        "FX/Impact",
        "orchestral hit, stab",
        [
            Layer("brass", "classical/Trumpet Staccato"),
            Layer("strings", "classical/Violin Section Spiccato"),
            Layer("low", "classical/Tenor Trombone Staccato", pitch=-1200),
        ],
        sends={"space": (-6.0, ["Hall size=0.9 decay=2.5"])},
        fallback="classical/Trumpet (Synth)",
        root="C4",
    ),
    Rack(
        "Choir Shard",
        "Choir/Vocal",
        "choir, stutter",
        [Layer("choir", "classical/Synth Choir (Synth)")],
        ["GrossBeat pattern=3 length=1 depth=1"],
        {"space": (-8.0, ["Hall size=0.8 decay=3"])},
        root="C4",
    ),
    Rack(
        "Glass Shatter",
        "FX/Impact",
        "glass, shatter",
        [
            Layer(
                "glass",
                "ambient/Glass Harmonica (Synth)",
                params={"exciter.hardness": 1, "env.attack": 0},
            )
        ],
        ["Clipper mode=1 drive=14"],
        {"space": (-6.0, ["Hall size=0.9 decay=4"])},
        root="C5",
    ),
]
CHAINS = [
    Chain("Break Bus", "Chain/Bus", BREAK_CHAIN, "break, bus, fat"),
    Chain(
        "Breakcore Destroy",
        "Chain/Bus",
        [
            "Clipper mode=1 drive=18",
            "Bitcrush bits=8 mix=0.4",
            "GrossBeat pattern=3 length=1 depth=0.8",
            "Limiter ceiling=-0.5",
        ],
        "breakcore, destroy",
    ),
    Chain("Jungle Room", "Chain/Space", ["Hall size=0.45 decay=0.8 predelay=4"], "room, jungle"),
    Chain(
        "Rolling Sidechain",
        "Chain/Bus",
        ["VolumeShaper length=1 shape=0 depth=0.7"],
        "sidechain, rolling",
    ),
    Chain(
        "Neuro Bus",
        "Chain/Bus",
        ["OTT depth=0.4", "Clipper mode=0 drive=6", "ParametricEq band1.type=4 band1.freq=30"],
        "neuro, bus",
    ),
    Chain(
        "DnB Master",
        "Chain/Master",
        [
            "Compressor threshold=-8 ratio=2 attack=20 release=150",
            "Clipper mode=0 drive=2 ceiling=-0.5",
            "Limiter ceiling=-0.3",
        ],
        "master, dnb",
    ),
]

# --- 5 templates and the demo -----------------------------------------------------------------

BK = "breakcore/breaks/"
CHOP = "0 1 2 2 3 - 4 - 5 6 7 7 8 - 9 -"
RUSH = "0 0 0 0 0 0 0 0 2 - 3 - 4 4 4 4"


def chops(pattern: str, base: int = 48, bars: int = 8) -> list:
    """A chop line over the slices: slice numbers from C3, a step each."""
    return line(pattern, base, bars=bars)


TEMPLATES = [
    Song(
        "jungle_165",
        165,
        [
            Track(f"{BK}think-funky.adxrack", [(0, 8, chops(CHOP))]),
            Track(
                f"{B}bass/jungle-sub.adxpreset", [(0, 8, line("0:12 -:4 -2:8 3:8", midi("C2"), 8))]
            ),
            Track(f"{B}pads/jungle-pad.adxrack", [(0, 8, line("0,3,7:64", midi("C3"), 8))]),
        ],
    ),
    Song(
        "dnb_174",
        174,
        [
            Track(
                f"{B}drums/dnb-kick.adxpreset",
                [
                    (
                        0,
                        8,
                        drums(
                            {
                                60: "x.........x.....",
                            },
                            8,
                        ),
                    )
                ],
            ),
            Track(
                f"{BK}tight-funk.adxrack", [(0, 8, chops("0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15"))]
            ),
            Track(f"{B}bass/reese-classic.adxrack", [(0, 8, line("0:16 -2:8 3:8", midi("C2"), 8))]),
        ],
    ),
    Song(
        "neuro_174",
        174,
        [
            Track(f"{BK}machine-break.adxrack", [(0, 8, chops(CHOP))]),
            Track(
                f"{B}bass/neuro-bass.adxrack", [(0, 8, line("0:4 -:4 0:2 3:2 -:4", midi("C2"), 8))]
            ),
        ],
    ),
    Song(
        "breakcore_7_4_180",
        180,
        [
            Track(
                f"{BK}think-funky.adxrack",
                [
                    (
                        0,
                        4,
                        line(
                            " ".join(
                                ["0 1 2 2 3 - 4 0 0 0 5 6 7 7 8 - 9 9 9 9 - 10 11 12 13 14 15 -"]
                                * 4
                            ),
                            48,
                        ),
                    )
                ],
            ),
            Track(
                f"{B}bass/reese-dark.adxrack",
                [(0, 4, line("0:14 -5:14 0:14 -5:14 0:14 -5:14 0:14 -5:14", midi("C2")))],
            ),
        ],
        meter=(7, 4),
        note="7/4, as Venetian Snares favours: the tempo map's meter sets the bar lines.",
    ),
    Song(
        "atmospheric_breakcore_170",
        170,
        [
            Track(f"{BK}gospel-crash.adxrack", [(0, 8, chops(RUSH))]),
            Track(
                f"{B}pads/atmospheric-breakcore-pad.adxrack",
                [(0, 8, line("0,3,7,10:64", midi("C3"), 8))],
            ),
        ],
    ),
    Song(
        "orchestral_breakcore",
        175,
        [
            Track(f"{BK}think-funky.adxrack", [(0, 8, chops(CHOP))]),
            Track(
                "classical/strings/violin-section-sustain.adxpreset",
                [(0, 8, line("0,3,7:32 -2,2,5:32", midi("D4"), 8))],
            ),
            Track(
                f"{B}fx/orchestral-hit.adxrack", [(0, 8, line("0:2 -:30 0:2 -:30", midi("D4"), 8))]
            ),
        ],
        note="Breaks and classical strings together (the Rossz Csillag idea).",
    ),
]
DEMO = Song(
    "breakcore_demo",
    172,
    [
        Track(f"{BK}think-funky.adxrack", [(0, 8, chops(CHOP)), (12, 4, chops(RUSH, bars=4))]),
        Track(
            f"{BK}machine-break.adxrack",
            [(8, 4, chops("0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15", bars=4))],
        ),
        Track(f"{B}bass/reese-classic.adxrack", [(4, 12, line("0:16 -2:8 3:8", midi("C2"), 12))]),
        Track(
            f"{B}pads/atmospheric-breakcore-pad.adxrack",
            [(0, 16, line("0,3,7,10:64", midi("C3"), 16))],
        ),
        Track(f"{B}fx/dub-siren.adxrack", [(7, 1, line("12:16", midi("C4")))]),
    ],
    note="Chopped Think Funky and Machine Break over a reese and an atmospheric pad.",
)

README = """# breakcore

The Phase 18 pack (plans/phase_18.md): the breakbeat as an instrument. Ten original
breaks performed in adX (breaks/src/), rendered and sliced at their onsets into Slicer
racks; tools/packs/import_break.py does the same to your own breaks. Around them: reese,
neuro and sub basses, jungle drums and FX, pads, chains and templates - one in 7/4.

No third-party break is shipped (not the Amen, by design): every sound here is adX's own
render or CC0. Clearing the breaks you import is yours to do.

Built by `tools/packs/build_breakcore.py`; the files here are its output.
"""

PACK = Pack(
    ID,
    "Breakcore / Jungle / DnB",
    PLAN,
    "original breaks and their slicer kits, the break-import workflow, "
    "reese/neuro/sub basses, jungle textures, chains, odd-meter templates.",
    requires=["core", "classical", "ambient"],
    libraries=["vcsl"],
    assets=[
        'ASSET "lib://vcsl/" licence=CC0-1.0 redistributable=yes credit="Versilian Studios"',
        'ASSET "lib://rendered/breakcore/" licence=CC0-1.0 redistributable=yes '
        'credit="adX (rendered)"',
    ],
    presets=PRESETS,
    racks=RACKS,
    chains=CHAINS,
    templates=TEMPLATES,
    demo=DEMO,
    readme=README,
)

if __name__ == "__main__":
    want_render = "--render" in sys.argv
    argv = [a for a in sys.argv[1:] if a != "--render"]
    slices = PACKS / ID / "breaks"
    kept = (
        {p: p.read_text(encoding="utf-8") for p in slices.glob("*-slices.adxpreset")}
        if slices.is_dir()
        else {}
    )
    # The Slices presets exist before the racks that name them are checked.
    for name in ALL_BREAKS:
        PACK.presets.append(
            Preset(
                f"{name} Slices",
                "slicer",
                "Drums/Break",
                "break, sliced",
                {"choke": 1},
                folder="breaks",
                fallback=f"{B}Break Fallback",
            )
        )

    # Before calibration: the Slices presets must hold their zones when they are measured.
    def prepare() -> None:
        write_breaks()
        if want_render:
            render_breaks()
            fallback_hashes()
        else:
            for path, text in kept.items():
                path.write_text(text, encoding="utf-8", newline="\n")

    sys.exit(main(PACK, argv, prepare=prepare))
