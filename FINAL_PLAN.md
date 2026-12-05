# adX — FINAL PLAN

**This file is the sole source of truth for what adX is and where it is going.**
Any other document in this repository is either reference data (`docs/`) or a
historical artifact of the first iteration (`_archive/`). If this file and any
other file disagree, this file wins. If a decision is not written here, it has
not been made.

---

## 1. What we are building

**adX is a music production environment with the feature surface of FL Studio,
built from scratch, whose project format is a human-readable, hot-reloadable,
git-diffable text file.**

Two halves, and the tension between them is the whole point of the project:

- **A complete DAW.** Channel rack, patterns, playlist, piano roll, a real
  mixer with arbitrary routing, native instruments, native effects, automation,
  audio recording, time-stretching, offline export. Mouse-first. Fast.
- **A text-first project format (`.adx`).** Every project is a plain text file
  you can open in an editor, diff in git, generate from a script, hot-reload
  while it plays, and write in a Tidal-style mini-notation instead of clicking
  notes. Nothing you can do in the GUI is unrepresentable in text, and nothing
  you can write in text is invisible to the GUI.

No DAW does the second half properly. That is the reason for adX to exist. The
first half is the price of admission — a text format is worthless if the tool
around it cannot actually make music.

### Non-goals

Written down so they never get relitigated:

- **Not a DAW clone in appearance.** FL Studio's *capability* is the target,
  not its skin, its keyboard map, or its project compatibility.
- **Not a plugin.** adX is a host, never a VST/AU/CLAP guest.
- **Not cross-platform on day one.** Windows x64 first. The engine stays
  portable C++20 with no Win32 in it, so macOS/Linux is later work, not a
  rewrite. The audio backend abstraction exists from day one for this reason.
- **Not collaborative/multi-user.** Single user, local files.

Live performance is **in** scope — see §5.11 and Phase 11. It is deliberately
the last thing built, and §7's Phase 3 carries a checkpoint so the transport
does not foreclose it.

---

## 2. Architecture

### 2.1 The split

**Engine: C++20. Frontend: Python 3.12 + PySide6 (Qt 6). Bridge: pybind11.**

```
┌──────────────────────────────────────────────────────────────┐
│  app/   Python + PySide6/QML                                 │
│         window layout, menus, dialogs, tool logic,           │
│         browser, undo UI, preferences, scripting console     │
│                                                              │
│    ┌──────────────────────────────────────────────────┐      │
│    │  hot surfaces (piano roll, playlist, mixer,      │      │
│    │  waveforms, meters, scope, spectrum)             │      │
│    │  → geometry built in C++, uploaded once,         │      │
│    │    drawn by Qt's scene graph on the GPU          │      │
│    └──────────────────────────────────────────────────┘      │
└────────────────────────────┬─────────────────────────────────┘
                             │  pybind11 · GIL released in every
                             │  call · zero-copy numpy views
┌────────────────────────────┴─────────────────────────────────┐
│  bindings/   adx_engine (native extension module)            │
├──────────────────────────────────────────────────────────────┤
│  engine/     C++20 static lib — no Qt, no Python, no UI      │
│                                                              │
│    main thread          │  audio thread (RtAudio, ~5 ms)     │
│    project model        │  graph render · voices · DSP       │
│    commands/undo        │  ZERO allocation, ZERO locks,      │
│    .adx parse/write     │  ZERO Python, ZERO exceptions      │
│         └── lock-free SPSC queues + shared ring buffers ─────┤
└──────────────────────────────────────────────────────────────┘
```

### 2.2 Why this split, and the three rules that make it survivable

Python + Qt was chosen for iteration speed on a UI surface that will be large
and will change constantly, and for native access to numpy/scipy/ML tooling in
the analysis features. It is the right call **only if** the following three
rules are treated as non-negotiable invariants, because a DAW UI is the one
application class where Python's weaknesses bite hardest.

> **Rule 1 — The audio thread never touches Python.**
> No callbacks into Python from `process()`. No Python object lifetime
> reachable from the audio thread. The GIL does not exist below the binding
> layer. A violation here is an audible dropout, not a slow frame.

> **Rule 2 — The FFI boundary is crossed O(interactions), never O(notes) or
> O(frames×notes).**
> Dragging a note is *one* call. Drawing 10,000 notes is *one* call returning a
> zero-copy `numpy` view over a C++-owned vertex buffer — not 10,000 Python
> objects. Any API that returns a `list` of per-note Python objects is a bug.

> **Rule 3 — Every engine call that does real work releases the GIL.**
> `py::gil_scoped_release` around parsing, rendering, decoding, analysis,
> geometry building. Python must never block the Qt event loop waiting on C++.

The practical consequence for rendering: **Python owns layout, C++ owns
geometry.** The piano roll is a `QQuickItem` whose `QSGGeometryNode` vertex
buffer is filled by the engine. Panning and zooming are transform changes on
retained GPU geometry — zero repaint cost, zero Python per frame. Python only
re-asks the engine for geometry when the *data* changes, and handles hit
testing, selection, and tool behavior at interaction rate (tens of events per
second, not tens of thousands).

Meters, playhead, scope, and spectrum are read on a 60 Hz `QTimer` as a single
zero-copy array read from the engine's shared ring buffers. One FFI call per
frame, total.

### 2.3 Repository layout

```
adX/
├── FINAL_PLAN.md              ← this file; the source of truth
├── README.md                  ← build/run instructions (created in Phase 0)
├── plans/                     ← per-phase execution plans, phase_0..phase_19 (§9)
├── engine/                    ← C++20 static lib. No Qt. No Python. No UI.
│   ├── core/                  ids, time, tempo map, fixed-capacity containers
│   ├── rt/                    lock-free queues, arenas, RT-safety assertions
│   ├── dsp/                   oscillators, filters, envelopes, FFT, resampling
│   ├── instruments/           additive, sampler, VA, drumsynth, granular
│   ├── effects/               the insert-effect library
│   ├── graph/                 node graph, mixer routing, PDC
│   ├── transport/             playhead, loop, scheduling, sync
│   ├── project/               Project/Channel/Pattern/Playlist/Mixer + commands
│   ├── format/                .adx read/write, MIDI I/O, audio file I/O
│   ├── analysis/              melody extraction, timbre fit, BPM, form cleanup
│   ├── render/                offline render, stems, encoders
│   └── geometry/              UI geometry builders (Rule 2 lives here)
├── bindings/                  pybind11 → adx_engine
├── app/                       Python + PySide6/QML frontend (source root)
│   └── adx/                   the importable package
│       ├── panels/            piano roll, playlist, mixer, rack, browser, …
│       ├── widgets/           knobs, faders, meters, scope
│       ├── theme/             QML styling
│       └── scripting/         user-facing Python API + console
├── tests/
│   ├── cpp/                   Catch2 — DSP, parser, scheduler, commands
│   ├── python/                pytest — bindings, UI logic, round-trips
│   └── golden/                render-hash regression corpus
├── docs/
│   ├── adxFormat.md           ← v1 spec (HISTORICAL — see §6)
│   ├── C418.md                ← sound-design reference, still current
│   ├── STAKILLAZ.md           ← sound-design reference, still current
│   └── examples/              *.adx corpus — the parser's regression fixtures
└── _archive/                  ← first iteration, read-only reference
    ├── src-cpp/               all previous C++ + its CMakeLists
    ├── plans/                 plan.md, live-PLAN.md, UI-Refactor.md, …
    ├── assets/                samples/, reference mp3s, reference .mid
    ├── scratch/               loose junk from the old root
    └── build/                 old CMake cache (gitignored; safe to delete)
```

---

## 3. What survives from iteration one

The first iteration is in `_archive/src-cpp/`. It is a reference to port *from*,
never a tree to build. Nothing links against it. Every item below is a
deliberate port with a stated reason, not a copy-paste.

### 3.1 Port with high fidelity — this code is genuinely good

| From `_archive/src-cpp/` | Goes to | Why it survives |
|---|---|---|
| `src/AdxParser.cpp`, `include/AdxParser.h` | `engine/format/adx/` | The reason the project exists. Comment-stripping that correctly distinguishes `# comment` from `F#5`, unknown-key tolerance, deferred `PATTERN=` compilation so section order doesn't matter. Rewrite the *grammar* for v2 (§6); keep the *lexing discipline* exactly. |
| `include/AudioEffect.h`, `src/AudioEffects.cpp` | `engine/effects/` | Freeverb, tanh distortion, bitcrush, chorus, 3-band RBJ EQ. Clean interface: `processSample` / `typeName` / `isEquivalent` / `clone`. The `clone()`-for-offline-render discipline is exactly right and gets kept. Atomic params, main-thread-only construction. |
| `src/PatternCompiler.cpp`, `include/PatternCompiler.h` | `engine/format/mininotation/` | 762 lines of working Tidal/Strudel mini-notation: subdivision, alternation, `*n` `/n` `!n` `@n`, Euclidean `(k,n,r)`, stacking, seeded-PRNG probability, scale degrees, `rev`/`fast`/`every` transforms. Deterministic by design so hot-reload and offline export agree. This is a differentiator; do not rewrite it from scratch. |
| `src/AudioEngine.cpp` — the *synthesis* half | `engine/instruments/additive/` | polyBLEP VA oscillators, unison/detune/spread, TPT state-variable filter, formant bank, pink noise, pitch-drop sub, vibrato, glide, dual ADSR. The DSP math is sound. The *scheduling* half around it is not — see §3.3. |
| `include/AudioEngine.h::AudioTap` | `engine/rt/` | Correct overwrite-style SPSC ring: release-store cursor, acquire-load read, no dequeue, drops rather than blocks. Generalize to N typed rings (meters, scope, spectrum, per-track peaks). |
| `src/ExportRenderer.cpp` | `engine/render/` | Renders through a *fresh engine instance on the same DSP path* as realtime — the only way offline and realtime stay identical. WAV16/24/f32, MP3 (shine), FLAC. Keep the architecture verbatim; extend to stems. |
| `src/SimpleFFT.cpp`, `include/SpectrogramHistory.h` | `engine/dsp/` | Self-contained radix-2 FFT + Hann + log-magnitude, and a clean fixed-capacity spectrogram ring. No dependency needed. |
| `src/ParticleVisualizer.cpp` | `engine/geometry/` | Pre-allocated particle pool, envelope-follower onset detection, no per-frame allocation. Becomes a geometry builder feeding a QML scene-graph node. |
| `src/ClipPeakCache.cpp` | `engine/geometry/` | Mipmap-tiered min/max waveform peaks with correct invalidation on `(path, pitch, stretch, reversed)`. Exactly the right structure for zoomable waveforms; feeds Rule 2's vertex buffers directly. |
| `src/TrackCleaner.cpp` | `engine/analysis/` | Phrase segmentation → similarity → clustering → form matching → Markov blueprint → quantized rebuild. Deliberately written as pure, testable, side-effect-free stages. Unusual and worth keeping. |
| `src/TimbreAnalyzer.cpp` | `engine/analysis/` | Derives an additive patch from a reference mixdown using MIDI notes as ground truth — Goertzel probes at known harmonic multiples, median across notes so reverb averages out. Smarter than blind ML timbre guessing. |
| `src/MidiImporter.cpp` | `engine/format/midi/` | Dependency-free SMF parser, exact tick→beat conversion, per-channel splitting. Needs a writer added. |
| `src/MelodyExtractor.cpp` | `engine/analysis/` | basic-pitch ONNX audio→MIDI. Port as-is but make ONNX **optional** at build time (§8.2). |
| `src/BpmDetector.cpp`, `src/AudioFileLoader.cpp`, `src/AudioClipProcessor.cpp`, `src/PatchLibrary.cpp` | `engine/analysis/`, `engine/format/audio/` | Small, correct, no reason to rewrite. RubberBand offline pitch/stretch stays. |

### 3.2 Port the *ideas*, discard the code

| Concept | Where it came from | What changes |
|---|---|---|
| Lock-free UI→audio event queue | `AudioData.h::AudioEvent` | The `trivially_copyable` + `static_assert` discipline is right and stays. The event set is rebuilt for the new project model. |
| GC bin for retired snapshots | `AudioEngine::m_sequenceGarbageBin` | Right instinct (audio thread never calls `delete`), wrong mechanism. Becomes a proper deferred-reclaim queue drained by a reaper on the main thread. |
| Breakpoint automation w/ shared evaluator | `EvaluateAutomationLane` | The "one evaluator shared by engine and UI so they cannot disagree" rule is excellent and becomes a general principle. The dotted-path string targets (`"effect.Reverb.mix"`) get replaced by resolved integer parameter IDs — string comparison per block is not acceptable. |
| Hot reload | `main.cpp::CheckForHotReload` | Keep the behavior, drop the 500 ms `stat()` poll for a real filesystem watcher, and make reload *diff-and-patch* rather than *rebuild-and-replace* so playing voices are not cut. |
| In-app live-code editor | `LiveCodeEditor.cpp` | The concept is core to adX. The implementation (ImGui text box scanning for `PATTERN=` lines by string prefix) is replaced by a proper editor panel with real syntax highlighting over an engine-side incremental parser. |

### 3.3 Do not port — these are the reasons the rewrite is happening

Each of these is a real defect in the archived engine, not a stylistic
complaint. They are listed so the rewrite is measured against them.

1. **The audio thread allocates.** `AudioEngine::process()` constructs
   `std::vector<ScheduledEvent> scheduledEvents` and
   `std::vector<ActiveClipRef> activeClips` on **every callback**. This is a
   malloc on the realtime thread and it is the single worst defect in the
   codebase. → Fixed-capacity RT arenas; a debug allocator hook that asserts
   if the audio thread allocates at all.

2. **Event dispatch is O(frames × events).** For every one of 512 frames, the
   code linearly rescans the entire `scheduledEvents` vector looking for
   `sampleOffset == i`. → Events sorted by offset once, consumed by a single
   advancing cursor.

3. **Note scheduling is O(all notes in the project) per block.** Every track's
   entire note vector is scanned every callback to find the handful that start
   in this block. At 86 callbacks/sec against a full arrangement this does not
   scale. → Per-track events pre-sorted with a resume cursor, invalidated only
   on seek.

4. **Note-off matches by pitch alone.** `handleNoteOff` searches voices by MIDI
   pitch with no track or note identity, so two tracks playing the same pitch
   cross-release each other's voices. The archived code documents this as an
   "accepted consequence" — it is not acceptable in a DAW. → Voices keyed by
   `(channelId, noteId)`.

5. **Hard 16-track cap.** `kMaxEngineTracks = 16`; track 17+ is silently folded
   onto bus 16. → Dynamic bus count, sized on the main thread at commit time.

6. **One global 64-voice pool shared by all instruments.** A busy pad steals
   the kick's voice. → Per-channel polyphony limits and per-instrument pools.

7. **The project model conflates everything.** `Track { patchName, notes,
   audioClips, effects, arp, volume, pan, sends }` is simultaneously an
   instrument, a pattern, a playlist lane, and a mixer strip. This is the
   structural reason the app cannot grow into a DAW. → §4.

8. **No undo. Anywhere.** Table stakes, entirely absent. → Command pattern over
   the project model, from commit one.

9. **No tests. Zero.** 9,205 lines of DSP and parsing with no test of any kind.
   → §9.

10. **UI is three monolithic files.** `DrawSequencerUI()` is one 1,219-line
    function; `main.cpp` is 1,871 lines of mutable globals
    (`attackMs`, `draftPatch`, `g_melodyJob`, …) interleaved with ImGui calls.
    → Panels as classes, state in the engine, no module-level mutable globals.

11. **`std::stof` + `try/catch` per token in the parser.** Throwing on every
    malformed field is slow and loses column information. →
    `std::from_chars`, structured diagnostics with line *and* column.

12. **Patch envelope curve shape is unrepresentable on disk.** The Bézier
    handles in the patch editor are UI-only; `.adx` stores only ADSR
    milliseconds, so saving and reloading silently flattens every curve to a
    linear ramp. → Curves are first-class in the format (§6).

> **Items 1–6 closed in Phase 3 (2026-10-01),** each by a test that reproduces the
> defect: 1 by `render_no_alloc_under_load` and `arena_high_water_under_load` (zero
> allocations rendering 200 channels and 100k notes, realtime and offline); 2 and 3 by
> `scheduler_cursor_is_amortized` (identical event work for 1k and 100k notes); 4 by
> `voice_identity_cross_channel`; 5 by `bus_count_dynamic` (200 strips, no ceiling);
> 6 by `voice_pool_per_channel_isolation`. Items 7, 8, 11 and 12 closed in Phase 2.

---

## 4. The project model

FL Studio's power comes from one specific decomposition. adX adopts the
decomposition (not the UI), because the archived flat `Track` is precisely what
blocks every feature below.

```
Project
├── TempoMap            tempo + time-signature changes over time
├── Channel[]           an instrument instance + its settings  (FL: Channel Rack)
│   ├── Instrument      additive / sampler / VA / drumsynth / granular
│   └── routing         → which mixer insert it feeds
├── Pattern[]           a named, reusable bundle of musical data (FL: Patterns)
│   ├── NoteClip[]      notes for one channel        (edited in the Piano Roll)
│   └── AutomationClip[] breakpoint curves for one parameter
├── Playlist            the arrangement (FL: Playlist)
│   └── PlaylistTrack[]
│       └── Item[]      a placed PatternRef | AudioClip | AutomationClip
├── Mixer
│   ├── Insert[]        strip: gain, pan, mute, solo, effect slots, sends
│   │   └── Slot[]      one effect + wet/dry + on/off
│   └── Route[]         insert → insert, arbitrary DAG (not just → master)
└── Resources           sample pool, patch library, plugin scan cache
```

**Why each separation earns its place:**

- **Channel ≠ Pattern.** One instrument can appear in fifty patterns. The
  archived model forced a 1:1 binding, which is why you cannot reuse a riff.
- **Pattern ≠ Playlist item.** A pattern placed eight times in the playlist is
  one piece of data, and editing it updates all eight. This is FL's central
  ergonomic advantage and it is impossible without the split.
- **Channel ≠ Mixer insert.** Many channels routing into one insert is how
  drum-bus processing and grouped sidechaining work.
- **Route[] as a DAG.** Arbitrary insert→insert routing (with cycle detection)
  is what makes real submixing and parallel processing possible. The archived
  fixed `send → master delay/reverb` pair is a special case of this.

**Every mutation goes through a command.** `Command { apply(Project&),
revert(Project&), coalesceWith(Command&) }`. Undo/redo is a stack of these; a
note drag coalesces into one entry. The `.adx` writer, the GUI, and the Python
scripting API all mutate the project through the *same* command set — which is
what guarantees they can never drift apart.

**Commit protocol (main → audio thread).** A command mutates the main-thread
project, then publishes an immutable render snapshot to the audio thread via
the lock-free queue. The audio thread swaps the pointer between blocks and
hands the retired snapshot to the reaper. The audio thread never allocates,
never frees, never locks, never waits.

---

## 5. Feature target — FL Studio parity, mapped

The complete surface, grouped by area. §7 sequences it; this section is the
definition of "done".

### 5.1 Sequencing & editing
Channel rack with step sequencer · piano roll (draw/paint/slice/**cut**/glue/strum,
velocity + per-note pan/cutoff/resonance/pitch lanes, **slide notes and a
freeform per-note pitch curve (A glides into C), a lyric lane for the Voice
instrument**, ghost notes, scale
highlighting + snapping — **30 presets, a user-defined custom scale, and a lock
that re-snaps existing notes, not only ones being drawn (added 2026-11-08,
§5.1 amendment; Phase 11.6)** —, chord and arp tools, quantize/humanize, riff
generator) · playlist with pattern/audio/automation clips, per-track mute,
grouping, time markers, arrangement snapshots · automation clips, envelope
controllers, LFO tool, peak controller, parameter linking with MIDI learn ·
multi-level undo with a visible history list.

### 5.2 Mixer & routing
Unlimited insert tracks · effect slots per insert with drag-reorder and
per-slot wet/dry + bypass · arbitrary insert→insert routing DAG · sends with
independent levels · sidechain routing as an explicit connection ·
automatic plugin delay compensation · per-insert EQ, gain, pan, polarity,
stereo separation · solo/mute/record-arm · per-insert and master metering
(peak, RMS, LUFS) · master limiter.

### 5.3 Native instruments
Additive (ported, extended past 16 harmonics) · multi-layer sampler with
loop modes, zones, velocity layers, round-robin · slicer (beat-sliced audio →
playable pads, BPM-aware) · virtual-analog subtractive (polyBLEP osc bank,
unison, filters — ported) · drum synth (kick/snare/hat/clap/tom models;
absorbs the archived hardstyle kick generator) · granular · FM operator synth ·
wavetable synth · sample-pool playback channel · **Voice** (sung vocals from
UTAU voicebanks: `oto.ini` + WAV, lyric per note, WORLD-based resampling rendered
off the audio thread and cached — see Phase 4 §4.13). **Kasane Teto (重音テト)
is the reference voicebank** the instrument is designed and accepted against; she
is non-commercial-licensed and non-redistributable, so she is never in the repo.

### 5.4 Native effects
Ported: reverb, distortion, bitcrush, chorus, 3-band EQ, ping-pong delay,
compressor, sidechain ducker.
New: **overdrive** (oversampled, tone-shaped, soft-clip/tube/hard-clip
characters — distinct from the ported tanh `Distortion`) · **vocoder**
(16–32 band, carrier from a sidechain input, built-in saw/noise carrier,
sibilance passthrough) · parametric EQ with spectrum overlay · multiband compressor · limiter ·
gate/expander · transient shaper · flanger · phaser · tremolo/auto-pan ·
convolution reverb (IR loading) · saturation/tube models · vocoder · pitch
shifter · formant filter · stereo imager · frequency shifter · ring modulator ·
"gross beat"-style time/volume manipulator · spectral freeze.

### 5.5 Audio
Multi-format decode (WAV/MP3/FLAC/OGG/AIFF) · audio recording with
monitoring and punch-in · clip time-stretch and pitch-shift, independent
(RubberBand, ported) · beat detection and warp markers · slip editing,
fades, crossfades · reverse, normalize, trim, DC offset removal · destructive
clip editor · sample pool management with project-relative paths and
collect-and-save.

### 5.6 Plugins & I/O
VST3 host (scan, sandbox, parameter automation, state save/load) · CLAP host ·
VST2 host, 64- and 32-bit (a 32-bit sandbox child) · AU on macOS (Phase 21 G5) ·
the folders FL Studio scans, and free stand-ins for FL Studio's plugins (Phase 21 G) ·
ASIO/WASAPI with device + buffer selection and a latency readout · MIDI input
with device routing, channel filtering, and MIDI learn · MIDI file import
(ported) and export · MIDI clock/MTC sync.

### 5.7 Export
WAV 16/24/32f · MP3 · FLAC · OGG · stem export per channel/insert/pattern ·
MIDI export · project bundle (collect all samples) · tail length, dithering,
normalization, loop-region-only, split-at-markers · offline render through the
identical DSP path as realtime (ported), verified by golden-hash tests.

### 5.8 Text-first — adX's differentiator
`.adx` v2 as the canonical format (§6) · bidirectional GUI↔text (edit either,
both update) · filesystem-watch hot reload that patches rather than rebuilds ·
in-app code editor with syntax highlighting, inline diagnostics, and
playhead-synced step highlighting · mini-notation patterns (ported) ·
a documented Python scripting API over the same command set the GUI uses ·
headless CLI (`adx render`, `adx validate`, `adx fmt`, `adx diff`).

### 5.9 Analysis & generation
Audio→MIDI melody extraction (ported) · timbre analysis → patch (ported) ·
BPM and key detection · form analysis and structural cleanup (ported) ·
chord detection and suggestion · the C418 and STAKILLAZ genre suites
(`docs/C418.md`, `docs/STAKILLAZ.md`) as first-class preset + generator packs.

### 5.10 Visualization
Per-track and master metering · oscilloscope · spectrum analyzer (ported) ·
spectrogram waterfall (ported) · transient particle visualizer (ported) ·
zoomable clip waveforms from mipmapped peaks (ported) · loudness/LUFS meter ·
stereo vectorscope · phase correlation.

### 5.11 Live performance
Session view — a clip-launching grid alongside the arrangement · per-clip
independent playback positions, lengths and loop states · quantized launch
(next beat / bar / N bars / instant) with a queued-next indicator · scene
rows that fire a column of clips together · clip follow-actions (stop, next,
random, repeat N) · MIDI-controller pad mapping with velocity-sensitive
triggering and LED feedback where the device supports it · performance
recording that captures a live session back into the arrangement as ordinary
playlist items · tempo nudge and tap tempo · live mini-notation patterns as
launchable clips, which is where this joins §5.8 rather than duplicating it.

### 5.12 Sound library (added 2026-10-25)
The instruments, kits and chains that make adX useful on first launch, built
only from adX's own engine and redistributable data.

- **Rack presets** (`.adxrack`: layers, insert chain, sends, macros) with up to 8 macros each.
- **Per-voice modulation** (mod matrix, mod and pitch envelopes, tempo-synced LFOs, mono/legato).
- **A `physical` instrument**: plucked and bowed strings, modal bars/bells/pans, blown tubes.
- **New DrumSynth models** (808 cowbell, cymbal, rim, clave, shaker, conga).
- **New effects:** clipper, shaper, resonant filter, resonator, OTT, volume
  shaper, ensemble, tape, FDN hall with shimmer, rotary, pitch correction.
- **Sampler keyswitches, release triggers and dynamics crossfades**, plus SFZ, SF2 and DLS import.
- **A General MIDI player** (`gm`) that plays SF2/DLS banks by program number.
- **A pinned, licence-checked sample-library store** (CC0 VSCO 2 CE and VCSL,
  Salamander, Iowa MIS fetch-only; ≤ 100 GB).
- **Pack tooling:** multisample rendering, the Kick Lab, wavetable and IR
  generators, audition and the loudness window.
- **Seven packs:** Core Drums & Machines, Hyperpop, Hardcore, Classical
  (orchestra and band), Ambient, Breakcore/Jungle/DnB, and Phonk + Vocal.
  Every preset has a golden hash and a human listening verdict.

### 5.13 Hardware device integration — M-Vave FM-1 (added 2026-11-05, rewritten 2026-11-08)
Everything the M-Vave FM-1 does from its hardware side. The centrepiece is
that patches made on it come into adX as **editable native synths**.

- **A DX7-exact native instrument, `dx7`.** The FM-1's engine is a port of
  msfa, the Dexed core. adX ports the same Apache-2.0 code, so every DX7
  voice parameter is an automatable, MIDI-learnable `ParamRef`, with an editor
  panel. The port is tested bit-identical to upstream msfa and against Dexed.
  An "FM-1 rate" mode renders at the device's 44 118 Hz.
- **Patch import and export.** Patches come from `.syx` single voices and
  banks, from a live SysEx dump, or from the V16 Bank Export. Each opens as a
  dx7 channel. Voices and banks go back out, and DX7 parameter changes let the
  editor drive the device live. SysEx input reaches the main thread through an
  RT-safe queue (adX dropped SysEx before).
- **The device as an external instrument.**
  - It plays as an 8-part multitimbral instrument (V16), with program change,
    bend range, part CCs and its effects by name, through versioned
    `.adxdevice` profiles.
  - Its USB audio comes back into a channel with measured latency.
  - adX sends it clock, and its sequencer and arp record as takes.
  - The FM-1's effects chain is matched by a native `Fm1Effects`.
- **Its keys as a Phase 11 launcher**, with the V16 key LEDs as pad feedback.
- **A firmware catalog and updater** for `thefirmwarehub.com`. The updater
  speaks the device's documented device-pull OTA over USB-MIDI SysEx, verifies
  the hash, and requires typed confirmation before every write. It detects
  the UBOOT recovery mode and guides the user to the community recovery tools;
  it never writes in that mode.

### 5.14 Keyboard shortcuts and rebinding (added 2026-11-08; Phase 11.6)
Every user action with a key is in the one action registry (Phase 6 §4.10),
panel tool keys included: the playlist's and the piano roll's. **Preferences >
Shortcuts** lists every registered action with its scope, the key in force and
the shipped default. A row is rebound by pressing the new key; the change goes
through `ActionRegistry.remap`, is persisted at once, and survives a restart.
Two actions that clash where both work are marked. Reset puts one key back,
Reset all every key. `docs/keyboard.md` is generated from the same registry.

---

## 6. The `.adx` format, v2

`docs/adxFormat.md` documents **v1, and does so incompletely** — it predates
`NOISE`, `RESFILTER`, `FILTERENV`, `FORMANT`, `VIBRATO`, `GLIDE`, `OSC`, `MIX`,
`SEND`, `PATTERN`, `LOOP`, `MARKER`, the `[AUTOMATION]` section, and the
Bitcrush/Chorus/EQ effects, all of which the archived parser actually accepts.
It is retained as a historical reference. **The v2 specification will be written
as `docs/adx-format-v2.md` as the first deliverable of Phase 2 and is the only
normative spec thereafter.**

### Design rules

1. **Text is canonical.** Not an export target, not a sidecar. The `.adx` file
   *is* the project. Binary blobs (recorded audio, IRs) live beside it in a
   project folder and are referenced by relative path.
2. **Round-trip is lossless and stable.** Parse → write → parse is byte-identical
   for a canonically-formatted file. Enforced by a property test. This is what
   makes git diffs meaningful and is why §3.3.12 (unrepresentable Bézier curves)
   must be fixed.
3. **Diff-friendly.** Stable ordering, one musical event per line, no
   reflowing on save. Adding a note changes one line.
4. **Forward-tolerant.** Unknown keys and sections are preserved verbatim
   through a load/save cycle and reported as warnings — never dropped. A newer
   adX's file degrades gracefully in an older one, exactly as v1 intended.
5. **Diagnostics carry line and column.** Every warning and error is
   addressable by an editor.
6. **v1 loads.** A compatibility shim reads every v1 file, including
   `docs/examples/suffocation.adx` (551 lines exercising nearly the whole
   extended grammar), and upgrades it to the v2 model in memory. Those four
   example files are permanent parser regression fixtures.

### Structural shape

v2 mirrors the §4 model. New sections — `[CHANNEL]`, `[PATTERN]`,
`[PLAYLIST]`, `[MIXER]`, `[INSERT]`, `[ROUTE]`, `[TEMPO]` — join the existing
`[GLOBAL]`, `[PATCH]`, `[TRACK]`, `[AUTOMATION]`. Automation targets become
stable named parameter paths that resolve to integer IDs at load, so nothing
compares strings at block rate. The full grammar, with a normative EBNF, is the
Phase 2 deliverable.

---

## 7. Roadmap

Twenty-one phases: 0 through 19, plus 10.5 (added 2026-11-01). 0–11 build the DAW,
10.5 makes every software check agent-runnable (§9), and 12–19 (added 2026-10-25)
build its sound library (§5.12) on top. Every phase ends in something runnable and tested;
no phase is a pure refactor with nothing to show. Phase numbering is the order
of execution.

Sizes: **S** ≈ days · **M** ≈ 1–2 weeks · **L** ≈ 3–6 weeks · **XL** ≈ months.
These are relative, not commitments.

Each phase below is a summary. Its **execution plan** — file manifest, design,
port map, named tests, definition of done, handoff — is `plans/phase_N.md`,
linked from each heading. Those files are subordinate to this one (§9): this
file owns *what* and *why*, they own *how*. Between them they cover every item
in §5 exactly once, so completing all twelve completes the repository.

### Phase 0 — Foundation · S · [plan](plans/phase_0.md)
Build system (CMake + `vcpkg`/`FetchContent`, one `cmake --preset` command),
Python packaging (`pyproject.toml`, `scikit-build-core`), CI on Windows x64,
Catch2 + pytest wired, `clang-format`/`clang-tidy`/`ruff`/`mypy` enforced.
**Done when** an empty engine builds, imports as `adx_engine` in Python, and a
trivial test passes in CI.

### Phase 1 — RT core · M · [plan](plans/phase_1.md)
`engine/rt/`: lock-free SPSC queue, typed shared rings (generalized `AudioTap`),
fixed-capacity RT containers, deferred-reclaim reaper, and a debug allocator
hook that **fails the test suite** if the audio thread allocates. RtAudio
backend abstraction; device enumeration; a stream that outputs silence.
**Done when** an RT-safety test runs a 60-second stream under the allocator
hook with zero violations and zero dropouts.

### Phase 2 — Project model, commands, `.adx` v2 · L · [plan](plans/phase_2.md)
The §4 model. Command pattern with undo/redo and coalescing. `docs/adx-format-v2.md`.
The v2 parser/writer (`from_chars`, line+column diagnostics, unknown-key
preservation) and the v1 compatibility shim. Headless CLI: `adx validate`,
`adx fmt`, `adx diff`.
**Done when** all four `docs/examples/*.adx` load, round-trip losslessly, and
survive a randomized command sequence with undo-to-empty restoring byte-identical
output.

### Phase 3 — Audio graph & scheduling · L · [plan](plans/phase_3.md)
Node graph with topological scheduling and PDC. The mixer: inserts, slots,
sends, arbitrary routing DAG with cycle detection. Sample-accurate transport
with a tempo map, loop, and seek. **Scheduling rewritten to fix §3.3 items
1–6**: sorted per-track events with resume cursors, cursor-consumed dispatch,
`(channelId, noteId)` voice identity, dynamic bus count, per-channel voice
pools.

> **Checkpoint — do not foreclose Phase 11.** Performance Mode (§5.11) needs
> *N* independent playback positions, not one. The archived engine has a single
> `double m_currentSamplePosition` and a single loop region, and that scalar is
> exactly what makes clip launching impossible to add later without a transport
> rewrite. So Phase 3 must model time as a **set of time sources** — the
> arrangement playhead is simply the first one — even though Phases 3–10 only
> ever instantiate one. Concretely: no code outside `engine/transport/` may
> assume a global "current position"; scheduling takes its time source as a
> parameter. Enforced by a test that runs two independent time sources through
> the scheduler at different positions and tempos. This costs very little now
> and is the whole cost of Phase 11 if skipped.

**Done when** a synthetic 200-track / 100k-note project renders offline
bit-identically to its realtime capture with zero audio-thread allocations,
and the two-time-source scheduler test passes.

### Phase 4 — Instruments & effects · XL · [plan](plans/phase_4.md)
`engine/dsp/` primitives, then **all of §5.3 and all of §5.4** onto the new
graph, plus multi-format decode, the sample pool, per-insert processing and
metering, and the patch/preset system with the C418 and STAKILLAZ packs. Run in
three tranches (see the plan): A is parity with iteration one — additive, VA,
sampler, the five archived effects, delay, compressor, limiter, parametric EQ,
gate; B is the rest of §5.3; C is the rest of §5.4. The whole DSP library lives
in one phase because it is pure DSP against a stable `Node` interface with no UI
dependency, and splitting it costs two rounds of the same review and test
scaffolding. A tranche A0 runs first: additive amendments to the finished Phase 2 model and
Phase 3 scheduler (slide/pitch-curve/lyric note fields, clip envelopes, a 32-byte
`ScheduledEvent`, sample-accurate parameter ramps), gated on the Phase 2 and 3 gates
re-passing unchanged. A fourth tranche, D, adds the **Voice** instrument (UTAU) and the
voice-render cache. Slide notes / pitch curves (instrument side) and Overdrive and
the full Vocoder spec also land here. Phase 5 may begin once tranche A is done; B,
C and D run in parallel.
**Done when** (tranche A) `suffocation.adx` (v1, via the shim) renders and is
A/B-comparable to the archived build's output, and (full phase) every §5.3 and
§5.4 item exists with a numerical test and a golden hash.

### Phase 5 — Frontend foundation · L · [plan](plans/phase_5.md)
`app/` skeleton: PySide6 shell, dockable panels, theme, transport bar, browser.
The Rule-2 geometry pipeline end to end: `engine/geometry/` → pybind11
zero-copy buffers → `QSGGeometryNode`. First hot surface: the **piano roll**,
with full editing, and the mipmapped waveform renderer.
**Done when** the piano roll holds 60 fps while panning and zooming a
10,000-note pattern, measured, with a CI performance gate.

### Phase 6 — The DAW proper · XL · [plan](plans/phase_6.md)
Playlist, channel rack, mixer UI with live meters, plugin/instrument editor
panels, automation editing, browser with drag-and-drop, undo history panel,
preferences. The bulk of the GUI work.
**Done when** a complete track can be written, arranged, mixed and exported
without ever opening a text editor.

### Phase 7 — Text-first layer · M · [plan](plans/phase_7.md)
Bidirectional GUI↔text sync. Filesystem-watch hot reload that diffs and patches
(playing voices survive). In-app code editor with highlighting, diagnostics,
and playhead-synced step highlighting. Mini-notation ported and wired live.
Python scripting API + console over the same command set.
**Done when** a project can be edited in the GUI and an external editor
simultaneously, with changes flowing both ways and no dropouts on reload.

### Phase 8 — Audio & export · M · [plan](plans/phase_8.md)
Recording with monitoring and punch-in. Clip editing: stretch, warp markers,
slip, fades, reverse, normalize. Full export matrix, stems, project bundling,
MIDI export.
**Done when** golden-hash tests cover every export format and the corpus
renders identically across three consecutive builds.

### Phase 9 — Plugins & MIDI · L · [plan](plans/phase_9.md)
VST3 host (out-of-process scanning, sandboxed instantiation, parameter
automation, state persistence). CLAP host. MIDI input, routing, MIDI learn,
clock sync. ASIO.
**Done when** a VST3 instrument and effect can be loaded, automated, saved,
and reloaded, and a hardware MIDI keyboard plays a channel with measured
round-trip latency under 10 ms. (The keyboard and ASIO interface are hardware halves,
deferred to the final review under §9; a virtual MIDI port and a software ASIO driver
stand in until then.)

### Phase 10 — Analysis, visualization, polish · L · [plan](plans/phase_10.md)
Port the analysis suite (melody extraction, timbre fit, BPM, form cleanup) and
the visualizers (spectrum, waterfall, particles, meters, vectorscope, LUFS).
Key and chord detection, chord suggestion, the C418/STAKILLAZ generators.
Optimization pass, docs, installer.

**Done when** the benchmark project (64 channels, 200k notes, 8 plugins, all
analyzers open) holds every performance target with zero dropouts and zero
allocator-hook violations, every golden hash is unchanged by the optimization
pass, the full suite passes with `ADX_ENABLE_ONNX=OFF`, and the installer is
verified on a clean VM. **The performance targets are a hard entry criterion for
Phase 11** — §7's Phase 11 depends on them. The clean machine is a fresh GitHub-hosted
Windows runner in the full check: this development machine runs Windows 11 Home, which
has no Windows Sandbox or Hyper-V.

### Phase 10.5 — Agent-run testing · L · [plan](plans/phase_10.5.md)
Added 2026-11-01, at the user's request, to carry out §9's rule that every phase-ending
check is agent-run. It builds the tools the rule needs:
- a control channel into the running app (off by default);
- a driver library (`adx.testing`) and the `adx drive` CLI, so an agent can launch adX
  through `adX.cmd`, click, drag, type, trigger actions and read state back;
- a master capture tap, the xrun count in Python, and a glitch detector, so "no glitches"
  is measured;
- headless CLI commands (`plugins`, `analyze`, `describe`, `compare`, `glitch`, `midi`);
- a `tools/lint.py plans` gate that fails when a definition of done asks the user for a
  software check.

With those it closes Phase 9's two user-run gates in software: real open-source plugins
fetched by pinned hash (P9-2), and the live crash during playback (P9-3). It also writes
software stand-ins for Phase 6's and Phase 7's closed human gates, so the final review
can re-check them. It may run beside Phase 10's remaining work. Phase 11 needs both.
**Done when** every check in phase_10.5.md §4.1 runs without the user, P9-2 and P9-3 are
closed by scenarios, and the plans gate is in CI, seen to fire, and clean.

### Phase 11 — Live performance · L — **the final stage** · [plan](plans/phase_11.md)
Everything in §5.11. Last on purpose: it is the only feature that depends on
*all* of the others being finished and stable. Session view needs the playlist
(6) to have something to launch and to record back into; pad triggering needs
MIDI in and MIDI learn (9); launchable mini-notation clips need the text layer
(7); and performing on an engine that still drops out under load is pointless,
so it needs Phase 10's optimization pass behind it.

Because Phase 3's checkpoint already made time a set of sources, this phase is
mostly composition rather than surgery: a launch scheduler that quantizes
trigger requests to musical boundaries, a per-clip state machine (stopped →
queued → playing → queued-stop, with follow-actions), the session-view UI, and
a performance recorder that writes fired clips back as ordinary playlist items.
The one genuinely new engine concept is voice and effect-tail handling across a
clip stop — a launched clip that stops must release rather than cut, which the
archived engine's note-off handling already gets right and can be reused.

**Done when** a set can be performed end to end from a hardware pad controller
— clips launched and stopped on quantized boundaries, scenes fired, follow-
actions honoured — with no dropouts under the Phase 1 allocator hook, and the
recorded performance reopens as an editable arrangement that renders identically
to what was heard. (The physical pad controller is a hardware half, deferred to the
final review under §9; an emulated controller on a virtual MIDI port, speaking a
shipped profile's notes and receiving its LED feedback, stands in until then.)

### Phase 11.5 — M-Vave FM-1: full hardware support and native DX7 voices · XL · [plan](plans/phase_11.5.md)
Added 2026-11-05 for §5.13, and rewritten 2026-11-08 at the user's request to
cover everything the device's hardware supports.

- **Dependencies.** The hard dependency is Phase 9: MIDI I/O, clock, learn,
  the plugin host for the Dexed comparison, and external audio input. Phase 11
  is a soft dependency, needed only for the keys-as-launcher and LED feedback.
  It neither blocks nor waits for Phases 12–19.
- **The core work** is a native `dx7` instrument ported from msfa, the
  Apache-2.0 core that the FM-1 and Dexed both run. Every DX7 voice parameter
  is editable, so the user's FM-1 patches open in adX as native synths that
  sound like the device.
- **Around it:** SysEx transport, the DX7 codec, the librarian (`.syx`, dump,
  Bank Export), live editing of the device, 8-part external-instrument use
  with USB audio return, clock and sequencer capture, a native match of its
  effects, and a hash-verified, confirmation-gated firmware updater.

The first draft's "lossless onto `FmInstrument`" was wrong, because
`FmInstrument` has no LFO, pitch EG or 4-stage EG (phase_11.5.md §9).

**Done when** the dx7 port is bit-identical to upstream msfa, every voice
parameter is editable and automatable, and a Bank Export from the emulated
device opens as playable dx7 channels. The device must also work emulated as
a part-based external instrument with clock-locked capture, and the firmware
install and interrupted install must complete against the emulator.

The real device is a hardware half deferred to the final review under §9. It
covers import, the sound-alike capture with a listening verdict, external
parts, the sequencer, LEDs, USB audio, and one real flash cycle, which is a
combined hardware-and-judgement gate.

### Phase 11.6 — Editor polish: scale parity, a piano-roll cut tool, a shortcuts page · S · [plan](plans/phase_11.6.md)
Added 2026-11-08, for §5.1's amendment and §5.14. Pure software, no functional
dependency on anything after Phase 6 — it closes three FL Studio-parity gaps
found reviewing Phases 5 and 6 after the fact, not something either phase was
blocked on. Independent of Phase 11, 11.5 and 12–19.

Scale highlighting (Phase 5) gains the rest of FL's ~30 presets, a
user-defined custom scale, and a lock that re-snaps notes already on the grid.
The piano roll gets a tenth tool, Cut, that discards notes after a clicked bar
in their row instead of keeping both halves the way Slice does — which in turn
is why piano-roll tool switching, previously a bare `QKeySequence` outside the
action registry, is migrated onto the same registered-`ActionSpec` pattern
Phase 6 already used for the playlist's tools. That migration is also what
makes the third piece honest: a Shortcuts page in Preferences, built over the
`ActionRegistry`/`Keymap` pair Phase 6 §4.10 already shipped (declared
defaults, scopes, persisted overrides, conflict detection) but never gave a UI
to, as `actions.py`'s own docstring already promised.

**Done when** the Cut tool passes its three row/bar tests, every piano-roll
tool key is a registered, remappable, conflict-checked action, 30 scales are
available alongside a working custom-scale editor and a lock that re-snaps
existing notes, and the Shortcuts page lists, rebinds, flags conflicts in and
resets every action in the registry.

### Phases 12–19 — the sound library (§5.12)

Phase 11 completes the DAW. These phases make it sound like something on first
launch. Their order follows dependency: the engine gaps first, then the drums
every pack leans on, then the synthetic packs (cheap to verify, fast to iterate),
then the sample-heavy orchestral pack, then the packs that reuse it. Every pack
phase ends in a **human listening gate** recorded in the user's own words,
because "does this sound like a hardstyle kick?" is a question no test answers.

### Phase 12 — Sound-design foundation · XL · [plan](plans/phase_12.md)
Closes the seven gaps the pack research found in the post-Phase-11 engine, plus
an eighth the user added (SF2/DLS banks and a General MIDI player):
- rack presets with macros;
- per-voice modulation and mono/legato;
- the `physical` instrument;
- the DrumSynth models;
- eleven effects;
- sampler keyswitch/release/dynamics zones, SFZ import and the library store;
- SF2 and DLS import with per-zone articulation, and the `gm` instrument (a
  16-part General MIDI player that defaults to the Windows `gm.dls`);

then builds the pack tooling.
**Done when** every pre-Phase-12 golden hash is unchanged, a demonstration rack
per gap renders, and the user approves the set.

### Phase 13 — Core Drums & Machines · M · [plan](plans/phase_13.md)
808/909/707 machines from circuit-level recipes, VCSL acoustic and marching
kits, the 808 bass family, transitions, bus chains, pattern templates.

### Phase 14 — Hyperpop · L · [plan](plans/phase_14.md)
Supersaws, gliding distorted 808s, plucks and bells, emo/digicore guitars, the
General-MIDI nostalgia set, hard-tune and vocal-to-synth chains. Artist
references: Porter Robinson, Ninajirachi, Madeon, glaive, Tiffany Day, underscores.

### Phase 15 — Hardcore · L · [plan](plans/phase_15.md)
A kick rack for every hard-dance style plus per-note Kick Lab renders. Also
euphoric leads, rawstyle screeches, hoovers, happy-hardcore pianos, and tekk,
jumpstyle and frenchcore basslines.

### Phase 16 — Classical · XL · [plan](plans/phase_16.md)
Every orchestral, concert/marching-band and rock/jazz-band instrument. The
most realistic source wins per instrument (CC0 libraries, Iowa MIS, rendered or
physical), each with a synthesized fallback and a recorded A/B verdict.

### Phase 17 — Ambient · M · [plan](plans/phase_17.md)
Steel pan and handpan, felt pianos, Wurlitzer, Juno/Prophet pads, granular and
spectral textures, tape and shimmer chains. Extends the C418 pack; Dorian Concept.

### Phase 18 — Breakcore / Jungle / DnB · M · [plan](plans/phase_18.md)
Original performed breaks sliced into Slicer kits, a break-import workflow,
reese and neuro basses, odd-meter templates. No third-party breaks are shipped.

### Phase 19 — Phonk + Vocal · M · [plan](plans/phase_19.md)
Drift/Memphis/Brazilian phonk (cowbells, growl 808s, tape) extending STAKILLAZ.
Voice-instrument singing presets, stacks and vocal chains, tuned against Kasane
Teto; a bank is never shipped.

### Phase 20 — macOS on Apple Silicon · L · [plan](plans/phase_20.md)
Added 2026-11-27. M1 and later only, macOS 14.4+. Covers the build, CoreAudio and
CoreMIDI, arm64 denormal control, audio workgroups for real-time threads, the
sandbox's Darwin half (`shm_open`, `os_sync` events, `posix_spawn`, bundle loading),
child-owned floating plugin editors, Mac conventions in the app, `adX.command`, an
ad-hoc signed `.app`/`.dmg`, and a Mac CI job with BlackHole. Windows stays the
reference: its golden hashes don't change, and the Mac has its own set plus a
band-level cross-check. Doesn't depend on the final review.

### Phase 21 — Close the code debt · XL · [plan](plans/phase_21.md)
Added 2026-12-03. Closes every open issue that code, tests, assets or CI can close:
finishes Phase 20's Mac work, export latency, phase seeding and tempo-exact recording,
idle helper CPU, the CI stalls, audio cells and session drag, the break drop target,
deterministic docks, the shortcut audit, Iowa MIS, a Dexed cross-check. Afterwards
only hardware halves and the owner's listening gates remain.

### Final review — after Phase 21
Every phase marked Done is reviewed once more, after Phase 21 is done. First, every hardware
half deferred under §9's hardware rule is run on real hardware, in the order STATE.md
lists them. Then every Done phase is checked against its own definition of done on the
finished tree. A hardware half that fails, or a box that no longer holds, reopens as an
open issue against its phase. A phase marked Done (hardware deferred) becomes Done once
its hardware halves pass.
**Done when** every deferred hardware half has passed on real hardware, its output is
recorded in its phase log, and §10 shows no phase as Done (hardware deferred).

---

## 8. Technology decisions

| Concern | Decision | Reasoning |
|---|---|---|
| Engine language | C++20 | Ported code is C++20; concepts/ranges/`from_chars` all earn their place. |
| Frontend | Python 3.12 + PySide6 (Qt 6) | Chosen for UI iteration speed and the numpy/ML ecosystem. Viable **only** under §2.2's three rules. |
| Bridge | pybind11 | Mature, header-only, first-class numpy buffer protocol — which is what Rule 2 is built on. |
| Hot-surface rendering | QML + custom `QSGGeometryNode` | Retained GPU geometry. Pan/zoom is a transform, not a repaint. The only approach that survives Python at 60 fps. |
| Audio I/O | RtAudio (ported) + ASIO in Phase 9 | Already in use and working; abstracted behind an interface so it is replaceable. |
| Build | CMake + presets, `scikit-build-core` | One `pip install -e .` builds engine, bindings, and app together. |
| C++ tests | Catch2 | Fast, header-light, good matchers for float comparison. |
| Python tests | pytest + pytest-qt | Standard; pytest-qt covers the panel logic. |
| Time-stretch | RubberBand v4.0.0 (ported) | Already integrated and working. Offline engine only (phase_8.md §3.3). **Licence: GPL-2.0-or-later** (or a commercial licence from its authors); linking it makes a distributed adX binary GPL. Recorded in Phase 8 because the earlier rows did not say so. |
| Voice synthesis | WORLD (modified BSD) for UTAU-style resampling; DiffSinger via the optional ONNX flag later | A UTAU voicebank is only samples plus `oto.ini`; the synthesis is the *resampler*. WORLD is the engine behind tn_fnds/moresampler and is permissively licensed. Vocaloid has no third-party SDK, so it is reached only through the Phase 9 VST3 host, never natively. |
| MP3 / FLAC | shine 3.1.1, libFLAC 1.4.3 (ported) | Already integrated. libFLAC is BSD-3-Clause. shine is **LGPL-2.0**, not permissive as this row used to say (corrected in Phase 8): it is linked statically, so a distributed binary owes its users the means to relink against a modified shine. |
| OGG export | libvorbis 1.3.7 + libogg 1.3.5 — **new in Phase 8** | Justified before it was added (§9): OGG is in the §5.7 feature target; writing a Vorbis encoder is out of the question; the reference encoder is BSD-3-Clause, small, and depends on nothing but libogg. Encode only - decoding stays with miniaudio's stb_vorbis. Compiled from source as two static libraries, like shine. |
| Decode | miniaudio (ported) | Single header, decode-only, no device layer. |
| FFT | `SimpleFFT` (ported) | Sufficient for UI-rate analysis. Swap for pffft only if profiling demands it — not preemptively. |
| ONNX | **Optional** build flag | See §8.2. |
| Plugin hosting | VST3 SDK 3.8.0 (MIT since 3.8.0) + CLAP 1.2.6 (MIT) — **added in Phase 9** | Phase 9. Every scan and every instance runs in a sandbox child (`adx_plugin_host.exe`), so a bad plugin cannot take down the host. CLAP is header-only. The VST3 SDK is fetched as just the two repositories hosting needs (`vst3_pluginterfaces`, `vst3_public_sdk`) and its hosting sources compiled as one static library, not through its own CMake project, which builds VSTGUI and the validator and links plugins into system folders: the Phase 0 §3.4 escape hatch, used without vendoring. Both are reached only from `engine/plugin/`. |
| ASIO | RtAudio's own ASIO path (`ADX_ENABLE_ASIO`, on) — **Phase 9** | RtAudio ships the ASIO host files, so no SDK path is needed. The backend names its API explicitly: WASAPI unless ASIO is asked for, because RtAudio's own default would otherwise move every user to ASIO. |
| MIDI devices | RtMidi 6.0.0 — **new in Phase 9** | Justified before it was added (§9): MIDI device input and output are §5.6. RtMidi is RtAudio's sibling, from the same author, with the same MIT-style licence, and on Windows it is a thin layer over WinMM with no dependencies of its own. It is hidden behind `engine/midi/MidiBackend.h`, as RtAudio is behind `AudioBackend`, so it is replaceable. Static, no tests, no install rules. |
| Test plugins | Dexed 1.1.0 (GPL-3.0), Surge XT 1.3.4 (GPL-3.0), Airwindows Consolidated 2026-10-31-d013e10 (MIT) — **Phase 10.5**, test fixtures only | Real third-party plugins are how P9-2 and P9-3 are checked without the user (phase_10.5.md 4.6). Pinned by URL and SHA-256 in `tools/test_plugins.toml`, fetched by `tools/fetch_test_plugins.py` into `%LOCALAPPDATA%/adx-test-plugins` (cached in the full check), never committed, linked or shipped, so their GPL does not reach adX: they are separate programs adX loads in its sandbox child during tests. Between them, VST3 and CLAP instruments and effects, each with an editor. |
| Sample libraries | VSCO 2 CE, VCSL (CC0); Salamander (CC BY 3.0); Iowa MIS (fetch-only) | Data, not code: nothing links against them. Pinned commits + SHA-256 manifests, a ≤ 100 GB store outside git, a licence gate on the installer (phase_12.md §4.8). |
| FM-1 DX7 engine | msfa (google/music-synthesizer-for-android), **Apache-2.0** — **new in Phase 11.5** | Justified before it was added (§9): the FM-1's own engine is an msfa port, so the only way an imported FM-1 patch sounds like the device is the same engine. It is ported into `engine/instruments/dx7/msfa/` under the RT rules. The pinned upstream commit is declared in `AdxDependencies.cmake` with its `adx-license` line and also serves as the bit-exact test oracle. Dexed's GPL-3 additions are never used; Dexed stays a test fixture only. |
| FM-1 firmware catalog | `thefirmwarehub.com`'s published manifest — **new in Phase 11.5**, data only | Fetched and cached outside git, never vendored, with the same pinned-URL + SHA-256 pattern as the row above and as Phase 10.5's test plugins. No library dependency: the updater implements the device's documented device-pull OTA over USB-MIDI SysEx, and adX never writes in UBOOT recovery mode, leaving that to the community recovery tools (phase_11.5.md §4.11). |

### 8.2 ONNX is optional

The archived `CMakeLists.txt` unconditionally downloads a 200 MB ONNX Runtime
zip and a model file to support one feature (audio→MIDI melody extraction).
That is most of the 833 MB build directory now sitting in `_archive/build/`.
In the rewrite, `ADX_ENABLE_ONNX` defaults **off**; the melody extractor is
compiled out and the UI entry point is hidden when it is off. A clean clone
must build in minutes, not in a download.

---

## 9. Engineering standards

These exist because iteration one had none of them, and that — more than any
individual defect — is why it stopped being pleasant to work in.

**Realtime safety.** The audio thread must not allocate, free, lock, block,
throw, log, touch Python, or call anything unbounded. Enforced by a debug
allocator hook that fails CI, not by convention.

**Testing.**
- Every DSP primitive has a numerical test (impulse response, frequency
  response, or known-value comparison).
- The parser has round-trip property tests and a fixture corpus
  (`docs/examples/`) that must never regress.
- The command system has a randomized-sequence test: apply N random commands,
  undo all N, assert the project is byte-identical to its initial state.
- Rendering has **golden-hash tests**: the corpus renders to a stable hash, so
  any unintended DSP change is caught immediately.
- The scheduler has sample-accuracy tests against hand-computed offsets.
- Performance gates in CI: the Phase-5 piano-roll frame budget is a *test*,
  not an aspiration.

**Code organization.**
- No module-level mutable globals. Ever. (`main.cpp` had ~15.)
- No function over ~150 lines. (`DrawSequencerUI` was 1,219.)
- One class or one coherent free-function group per file.
- Headers declare; implementation files implement. No 500-line headers.
- Comments explain *why*, never *what*. The archived code did this well and it
  is the single best thing about it — keep the habit.

**Dependencies.** Every new dependency must be justified in this file before it
is added. Prefer a small, well-understood implementation over a large,
general one.

**Hardware testing is done at the end.** (Set 2026-10-30, at the user's request.)
A check that needs physical hardware - an audio interface, a loopback cable, a
MIDI keyboard, a pad controller, an ASIO device - is split in two in its phase's
definition of done:
- the **emulated half**: the same check against a software stand-in (a virtual
  audio cable, a virtual MIDI port, a software ASIO driver, a scripted or on-screen
  controller). It is run, it must pass, its output is recorded in the phase log,
  and the log says what the stand-in does not cover;
- the **hardware half**: deferred to the final review (§7), listed in
  `plans/STATE.md` under "Final review".

A box whose emulated half has passed is **half checked**, written `- [~]`, and
counts as checked when deciding whether a phase is done; such a phase is marked
**Done (hardware deferred)**. A box with no emulated half, or whose emulated half
fails, stays unchecked. Nothing else changes: CI, the slow suite and the launcher
are still required in full. Until the final review, agents do not ask the user to
run hardware checks.

**Every phase-ending check is agent-run.** (Set 2026-11-01, at the user's request.)
A check that tests the software has to be one an agent can run alone, end to end,
with no one at the keyboard. That covers checks that need the GUI up, the app
launched through `adX.cmd`, panels wired to each other, files and paths linked
together, plugins loaded, or playback watched for glitches. Where such a check
used to need the user, it gets a software path instead: a CLI command, the control
channel and driver library (Phase 10.5), a capture and a glitch measurement. The
check is then written against that path. Two kinds of check are exempt:
- **hardware halves**, deferred to the final review as above;
- **judgement gates**: listening sessions, approving a pack or a preset, A/B
  verdicts, whether something sounds right. These test taste, not the software, and
  stay with the user, recorded in their own words. The software they stand on (the
  preset loads, renders clean, appears in the browser) is still checked by an agent
  first.

In a phase file, a definition-of-done box that needs the user is tagged
`(hardware half)` or `(judgement)`; any other box an agent cannot run is a plan bug.
`tools/lint.py plans` enforces this (phase_10.5.md §4.7). Any test in which the
agent writes music uses *WannaCry* (Ninajirachi & Porter Robinson), set 2026-11-01:
the user's MIDI `wanna_cry_human.adx`, the agent's piano transcription
`output/transcription/wannacry_piano.adx`, and the piano-tutorial `.mp4` as reference
audio. All three are local and uncommitted, so these runs are local, labelled
`[wannacry]`, with a committed stand-in project in CI (phase_10.5.md §4.8). Gates the user closed
before this rule (P6-1, P7-1) stay closed on the user's word. Phase 10.5 adds
software stand-ins for them, so the final review can re-check them.

**Documentation.** This file is updated whenever the plan changes. Phase
completion is recorded in §10.

There is exactly one permitted family of planning documents besides this one:
`plans/phase_0.md` … `plans/phase_19.md`, `plans/phase_10.5.md`,
`plans/phase_11.5.md` and `plans/phase_11.6.md`, one per §7 phase.
They are **subordinate and non-overlapping** — this file owns *what* and *why*, each
phase file owns *how* for its phase alone, and where they disagree this file
wins. Every §5 feature is assigned to exactly one phase file, so the twenty-two
together are a complete specification of the remaining work. A phase file is
updated only by the phase that owns it; scope moving between phases is a change
to *this* file first.

Alongside that family sits exactly one status document, `plans/STATE.md` — a
ledger, not a plan. It is the per-phase checklist each implementing agent marks
done, recording what open issues that phase left for the next one to fix. It
owns no scope and never becomes a place to plan work: §10 below stays the
permanent record of phase completion, and STATE.md must agree with it.

No other parallel plan documents. The first iteration accumulated five
(`plan.md`, `live-PLAN.md`, `UI-Refactor.md`, `INTERLEAVED-PLAN.md`,
`context.md`) with overlapping scope and no ownership rule, and they drifted out
of sync with each other and with the code.

---

## 10. Status

| Phase | State | Notes |
|---|---|---|
| Analysis & archive | **Done** | 2026-09-10. Iteration one analyzed; keepers identified (§3.1); tree moved to `_archive/`; `docs/` established. |
| Phase plans | **Done** | 2026-09-10. `plans/phase_0.md` … `plans/phase_11.md` written; §5 fully assigned, no gaps. |
| [0 — Foundation](plans/phase_0.md) | **Done** | 2026-09-13. One build, install and test command, green in CI on Windows x64 across Debug, RelWithDebInfo and Release. Six lint gates, each deliberately broken and observed to fail; five of the six also seen going red in CI. Three §3–§4 statements in the phase plan were wrong and are corrected in its §10. |
| [1 — RT core](plans/phase_1.md) | **Done** | 2026-09-13. The allocator hook has been observed to fail when disabled, which is what makes every later realtime test mean something. 33 tests green in CI on Debug, RelWithDebInfo and Release; 60 s of silence with zero violations on both the null backend and real hardware (11258 callbacks against 11250 expected, zero xruns, 5.33 ms latency). The clang-tidy realtime ban turned out not to apply transitively through headers; `tools/lint.py` now walks the include graph. Five open issues for Phase 2 in `plans/STATE.md`. |
| [2 — Project model, commands, `.adx` v2](plans/phase_2.md) | **Done** | 2026-09-25. The flat `Track` is replaced by Channel/Pattern/Playlist/Mixer with a routing DAG; every mutation is a command, the parser included (`parser_uses_commands`). `.adx` v2 is specified in `docs/adx-format-v2.md`, round-trips byte for byte at the document layer and idempotently through the writer; all four v1 examples migrate with zero errors. `undo_to_empty_random` passes 100 seeds × 10,000 commands on text as well as model, after finding two real bugs. 112 ctest tests green on all three configurations locally; When CI did finish (run 36207438185, same code) it was green except `clang-tidy` on Release and RelWithDebInfo - one `NDEBUG`-only finding the local Debug-database run could not see; fixed in Phase 3. Fourteen corrections to the phase plan in its §10; five Phase 1 issues re-carried with reasons and five new ones for Phase 3 in `plans/STATE.md`. |
| [3 — Audio graph & scheduling](plans/phase_3.md) | **Done** — CI green (run 36835905774; one Debug flake, P3-8) | 2026-10-01. A project renders through a compiled node graph - slot chains, sends, a routing DAG with cycle paths, PDC - on a cursor-walking scheduler that splits blocks at loop and tempo boundaries. Time is a set of sources; `two_time_sources_independent` and the new `positions` lint gate hold the Phase 11 checkpoint. The phase gate: 200 channels / 100k notes, realtime capture vs offline, identical hashes at block sizes 64, 256 and 1024 (and identical *across* them), zero allocations. It found a real bug first - the arena overflowing at 1024 frames. §3.3 items 1–6 closed. Golden corpus started (9 hashes, identical in all three configurations). Inherited P2-0 and P1-2..P1-5 fixed, P2-1 wired; open issues for Phase 4 in `plans/STATE.md`. |
| [4 — Instruments & effects](plans/phase_4.md) | **Done** 2026-10-04 — CI green (run 37269752424); full check green (run 37273504347) | Owns all of §5.3 and §5.4; three tranches. Tranche A (the gate Phase 5 waits on): the DSP primitives, Additive, VA, Sampler with decode and a deduplicating sample pool, eleven effects, sidechains, BS.1770-4 metering checked against EBU TECH 3341, the C418 and STAKILLAZ preset packs. `suffocation.adx` through the v1 shim is within 1.5 dB of v1 in all 31 third-octave bands, measured against v1 with two of its scheduling bugs fixed (phase_4.md §11). Golden hashes identical in all three configurations, now one per instrument, preset and effect setting. Tranches B-D (2026-10-04): the rest of §5.3 and §5.4 - Slicer, sample pool, DrumSynth with the hardstyle kick, Granular, FM, Wavetable; fifteen more effects and Overdrive; and Voice, singing UTAU banks through WORLD, accepted against Kasane Teto locally. Both human gates passed: the suffocation A/B on parity (the file itself is a poor recreation, P4-10) and the Teto demo intelligible. 13 instrument and 27 effect types, each with golden hashes identical in all three configurations. |
| [5 — Frontend foundation](plans/phase_5.md) | **Done** 2026-10-06 — CI green (run 37509766570); full check green (run 37512932612) | **The §2.2 bet held.** On real hardware (Direct3D 11), panning and zooming a 10,000-note pattern: frame time p99 0.22 ms against 16.6 ms, display vsync-locked at 60.0 fps (one missed vsync in 1,189 frames). A pan is 0 engine calls, a UI frame exactly 1; the three rules are a CI gate (`tools/lint.py rules`), seen to fire. A dockable shell with transport, browser, waveform and meters; the piano roll as a C++ scene-graph item over `engine/geometry/` with nine tools, six lanes and a lyric lane, every gesture one undoable command; the waveform view over the ported `ClipPeakCache`, never blocking. The plugin builds against a Qt SDK matching PySide6 (`tools/fetch_qt.py`) - PySide6 ships none. Twenty corrections in phase_5.md §10. |
| [6 — The DAW proper](plans/phase_6.md) | **Done** 2026-10-21 — CI green (run 39422153732); full check green (run 39430247203); human gate closed by the user (P6-1) | The rest of the application: channel rack, playlist, mixer with routing matrix, generic parameter editor (every Phase 4 instrument and effect editable, eighteen hand-built overviews beside it), automation lanes and engine-side controllers, browser with typed drag-and-drop, history, inspector, preferences, one action registry and one global selection with the clipboard as `.adx` text. The gate, `test_workflow_end_to_end`, writes, arranges, mixes and exports a 32-bar track through the real panels and re-renders it bit-identical after save and reopen. The mixer holds 60 fps with 200 inserts metering on real hardware at one engine call per frame. Undo coalescing is bounded by gestures (each press), not a clock: a slow drag is one step, two quick ones are two. The user made a track with it (§6 box 2, closed 2026-10-21); three sessions of usability fixes are phase_6.md §11. Fifteen corrections in phase_6.md §10. |
| [7 — Text-first layer](plans/phase_7.md) | **Done** 2026-10-25 — CI green (run 40243278857), full check green (run 40248449713); human gate (P7-1) closed by the user | The half no other DAW has (§1). A project edits in the GUI, the in-app editor and an external editor at once: a re-parsed file becomes the narrowest commands, one undo step, with ids remapped so every surviving entity keeps its engine node; a watcher reloads on save; conflicts are raised, never guessed. A reload never cuts a voice - effect swaps crossfade, changed or removed instruments ring out. The gates: 200 interleaved GUI and external edits while playing, converging after each (it found two data-loss bugs first), and 100 reloads under a playing pad with output bit-identical to none. Mini-notation ported (and its Euclid fixed), live and lit step by step in the editor; a scripting API over the GUI's commands with a console. Nineteen corrections in phase_7.md §11. |
| [8 — Audio & export](plans/phase_8.md) | **Done** 2026-11-05 (hardware deferred) — every §6 box observed; the latency gate `[~]` on a virtual cable (P8-1, hardware half in the final review); per-push CI green, run 41991668112; full check green, run 42017826073 on tag `phase-10.5-r4` | adX records, edits and delivers: audio clips with slip, fades, crossfades, envelopes, non-destructive edits, RubberBand stretch, pitch and warp markers; freeze bit-identical; export to WAV/RF64, MP3, FLAC and OGG with stems that sum to the master, ranges, tails, normalise and dither, as a background job; MIDI file I/O exact at 3840 PPQ; collect-and-save; recording with punch, count-in, takes, comping and loopback calibration; `adx render` with no Qt in the process. The golden corpus covers every format. Twenty-two corrections in phase_8.md §11, among them three real bugs the gates found (a capture drain that could swap left and right, a slice tool that dropped clip properties, waveforms never drawn for unpinned clips). |
| [9 — Plugins & MIDI](plans/phase_9.md) | **Done** 2026-11-05 (hardware deferred) — MIDI latency `[~]` at 5.9 ms in WASAPI exclusive mode; ASIO `[~]` through FlexASIO over VB-Cable; real plugins and the live crash green in CI's scenarios job; per-push CI green, run 41991668112; full check green, run 42017826073 on tag `phase-10.5-r4` | Largest risk; out-of-process plugin sandbox. CLAP and VST3 effects and instruments in sandbox children (crash, hang, late, NaN contained; state, automation, learn, PDC); MIDI input, routing, learn and clock; ASIO compiled in. Hardware halves (a MIDI keyboard, a real ASIO interface) deferred to the final review. |
| [10 — Analysis, visualization, polish](plans/phase_10.md) | **Done** 2026-11-05 — CI green (run 41991668112); full check green, run 42017826073 on tag `phase-10.5-r4` | Its performance targets gate Phase 11. Chroma, key, chord, tempo, timbre and form analyses run as undoable jobs; six GPU analyzers on one engine call per frame; docs, installer script, benchmark and profiler. Optimization (P10-5) closed: a parallel scheduler that keeps the summation order bit-exact, plus DSP work in six effects and FM (19 hashes re-blessed, listens passed). Audio-thread CPU 8.3 %, worst block 24.2 %. The one-hour soak is flat. Every hot surface is a native Quick window rendered off the GUI thread, which took the display from about 45 to 60 fps with every panel animating (P10-6). Key accuracy on recordings is 51.7 % weighted (P10-1 revised, P10-4). |
| [10.5 — Agent-run testing](plans/phase_10.5.md) | **Done** 2026-11-05 — CI green (run 41991668112); full check green, run 42017826073 on tag `phase-10.5-r4` | Added 2026-11-01 (§9, "Every phase-ending check is agent-run"). Control channel, driver, capture and glitch detector, headless CLI, the `plans` lint gate; closes P9-2 and P9-3 in software. Every §5 test observed locally on 2026-11-03, the 26 scenarios included (P9-2 and P9-3 closed locally); P10.5-2 and P10.5-3 carried to Phase 11. Test windows open on the second monitor behind the user's (ADX_SCREEN, ADX_BEHIND). |
| [11 — Live performance](plans/phase_11.md) | **Done** 2026-11-08 — CI green, run 42530467288; full check green, run 42530469039 on tag `phase-11-r2` | Final DAW stage. Session view, quantized launch, scenes, follow actions, pads with LED feedback and learn mode, mini-notation cells, tempo nudge and tap, performance recording that reopens as an arrangement and renders bit-identically. 30-minute live set on the benchmark project: 0 xruns, UI p99 0.33 ms. The physical pad controller is in the final review; audio cells and playlist dragging carried to Phase 12 (STATE.md P11-9). |
| [11.5 — M-Vave FM-1: full hardware support and native DX7 voices](plans/phase_11.5.md) | **Done** 2026-11-09 (hardware deferred) | Built 2026-11-09: `dx7` bit-identical to upstream msfa at both rates, every voice byte a parameter; SysEx in and out; librarian, live edit, `midiout` parts, `Fm1Effects`, keys and LEDs, an OTA updater that writes only to the emulator until the protocol is checked on a device; 8 scenarios against `tools/virtual_fm1.py`. CI green, run 42587701796; full check green, run 42592502730 on tag `phase-11.5-r2`. The device itself is in the final review; open issues P11.5-1..4. | Added 2026-11-05; rewritten 2026-11-08 to cover the whole device, size L → XL. Needs Phase 9 (Phase 11 is soft, for keys and LEDs). Adds a native msfa-port `dx7` instrument so FM-1 patches import as editable native synths, plus SysEx transport, a librarian, live device editing, 8-part external-instrument use with USB audio return, clock and sequencer capture, a native FX match, and a hash-verified OTA updater. |
| [11.6 — Editor polish: scale parity, piano-roll cut, shortcuts page](plans/phase_11.6.md) | **Done** 2026-11-08 — CI green, run 42549504391; full check green, run 42554232881 on tag `phase-11.6` | Built 2026-11-08: Cut tool (`0`), every piano-roll tool key in the registry, 31 scales + custom scales + Lock, Preferences > Shortcuts; corrections in phase_11.6.md §9. Added 2026-11-08 at the user's request; §5.1 amended, §5.14 added. Pure software, no functional dependency past Phase 6; independent of Phase 11, 11.5 and 12–19. 30 scale presets + a custom-scale editor + a re-snap lock; a piano-roll Cut tool that discards notes after a bar instead of splitting them, which forces piano-roll tool keys into the action registry the way the playlist's already are; and the Shortcuts preferences page Phase 6 §4.10 built the backend for but never gave a UI. |
| Sound-library plans | **Done** | 2026-10-25. `plans/phase_12.md` … `plans/phase_19.md` written from per-pack research; §5.12 added. |
| [12 — Sound-design foundation](plans/phase_12.md) | Done 2026-11-13 | Engine gaps + pack tooling; gates every pack. |
| [13 — Core Drums & Machines](plans/phase_13.md) | Human gate closed 2026-11-21; retuned; CI waits for the commit | |
| [14 — Hyperpop](plans/phase_14.md) | Built 2026-11-21 (local); human gate pending | |
| [15 — Hardcore](plans/phase_15.md) | Built 2026-11-21 (local); human gate pending | |
| [16 — Classical](plans/phase_16.md) | Built 2026-11-21 (local); human gate pending | Largest asset set; ≤ 100 GB library budget. |
| [17 — Ambient](plans/phase_17.md) | Built 2026-11-21 (local); human gate pending | |
| [18 — Breakcore / Jungle / DnB](plans/phase_18.md) | Built 2026-11-21 (local); human gate pending | |
| [19 — Phonk + Vocal](plans/phase_19.md) | Built 2026-11-21 (local); human gate pending | |
| [20 — macOS on Apple Silicon](plans/phase_20.md) | Planned 2026-11-27 | M1+ only, macOS 14.4+. |
| [20.5 — FM-1 instrument, builder, `adx.fm1`](plans/phase_20.5.md) | Built 2026-12-02 (local); CI and hardware half pending | Stock V15 FM-1; whole-voice live edit, fmx engine. |
| [21 — Close the code debt](plans/phase_21.md) | Planned 2026-12-03 | Every code-fixable open issue; leaves hardware halves and listening gates. |
| Final review (§7) | Not started | After Phase 21: every deferred hardware half run on real hardware, then every Done phase re-checked. List in `plans/STATE.md`. |

### Honest assessment of scale

FL Studio is roughly twenty-five years of work by a funded team. Phases 0–6
produce a genuinely usable DAW with a text-first workflow that nothing else
has. Phases 7–10 close the gap on parity. Phase 11 is the capstone and is last
because it depends on every phase before it being finished and stable.

Phase 9 (plugin hosting) is the single largest risk, because it is the only
phase whose failure modes are controlled by third-party code. Its plan
(`plans/phase_9.md`) is correspondingly the most detailed, and it is the
document this file previously anticipated Phase 9 would need.

The scope is enormous. Sequencing it so there is always something that plays
music is how it stays worth doing.
