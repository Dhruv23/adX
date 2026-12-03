# Phase 20.5 — FM-1 instrument, patch builder and `adx.fm1` · XL

| | |
|---|---|
| **Status** | Planned 2026-12-01 |
| **Governs** | `app/adx/hardware/fm1/` (live edit, `Fm1Instrument` glue), `app/adx/panels/instrument/fm1/` (new editor), `app/adx/fmbuild/` (graph model, device compiler), `engine/instruments/fmx/` (new free-routing FM engine), `app/adx/scripting/fm1.py`, `docs/fm1.md` |
| **FINAL_PLAN refs** | §7 Phase 11.5 (the device layer this builds on), §9 (hardware halves) |
| **Entry criteria** | [phase_11.5.md](phase_11.5.md) Done. Independent of Phase 20 (macOS), which can resume after this phase or alongside it |
| **Hardware** | A real FM-1 on stock **V15** is at hand (STATE P11.5-5, P11.5-6). Unlike earlier phases, its checks run during this phase, with the owner there |

---

## 1. Objective

The FM-1's buttons and dials are hard to edit on. The owner wants to do all of
it from adX:

1. **An FM-1 instrument on a track.** Every voice setting the hardware exposes
   is on screen at once: operators, algorithm, envelopes, pitch envelope, LFO,
   effects and mono/poly. Notes on the track play the device. Presets are saved
   in adX's library. Edits go one way, from adX to the device. That is accepted
   as long as presets save in adX.
2. **A from-scratch patch builder.** You draw oscillators and arrows ("a sine
   modulated by a saw"), with two modes:
   - **Device mode** compiles the drawing to a real DX7/FM-1 voice. It marks
     anything that is only approximated, shows what will be used instead, and
     never approximates silently.
   - **Free mode** allows any waveform, any routing (feedback loops included)
     and any number of operators. It plays from adX's own new `fmx` engine
     until custom firmware can run it.
3. **`adx.fm1` in the Python console.** Everything the editor and builder do is
   scriptable.

Out of scope: a VST3/CLAP build, and an external API (the owner chose
in-adX only). The device-only controls (GLO global, HOME, SEL, Master) are also
out, because stock V15 has no MIDI path for them.

## 2. What stock V15 actually accepts (measured 2026-12-01, STATE P11.5-6)

| Path | Result | Consequence |
|---|---|---|
| DX7 single-voice SysEx (163 bytes) | **Accepted**: the sound and the name change | Every voice edit is sent as a **whole voice** |
| DX7 voice parameter change (group 0) | **Ignored** | `LiveEdit`'s per-parameter mode is wrong for V15 (§4.1) |
| DX7 function parameter, mono (group 2, #64) | **Works** | Mono/poly is a live control |
| Glide (#65 on, #67 time) | No effect | Shown disabled, with the note "needs firmware" |
| Dump request (single/bank) | No answer | adX is the source of truth. Import is from `.syx` files only |
| FX CCs 0–23 on channel 2 | CC 10 is a clear change, CC 12 is distinct, the rest sound like 12 | §4.4: numbered knobs, with names only where confirmed |
| Device-side knob changes | Not reported | Stated plainly in the editor: the next push overwrites them |

Each path a future firmware adds (parameter change, glide, waveforms, free
routing) is a **capability flag** in the `.adxdevice` profile. The UI and the
compiler read the flags, so new firmware needs only a profile, not new code
(§4.7).

## 3. Deliverables

```
app/adx/hardware/fm1/live.py           whole-voice live edit (coalesced), replaces per-param on V15
app/adx/hardware/fm1/profiles/*.adxdevice  + [CAPS] section (param_change, glide, waveforms, free_routing)
app/adx/panels/instrument/fm1/
    editor.py                          the FM-1 instrument editor (one screen, tabs below)
    operators.py                       6 operator strips (level, ratio/fixed, detune, on/off, vel, KLS)
    envelope.py                        draggable 4-rate/4-level EG (per op) and pitch EG
    algorithm.py                       32-algorithm picker with diagrams, feedback
    lfo.py, fx.py                      LFO; FX knobs 0-23 (names from the profile)
    presets.py                         browser: library, .syx import/export, morph, randomize
app/adx/fmbuild/
    graph.py                           the builder model: Osc(wave, ratio, level, env), Mod(src, dst, depth)
    compile_dx7.py                     graph -> nearest DX7 voice + a per-node report
    waves.py                           waveform -> operator recipes (saw/square/tri via feedback & stacks)
    canvas.py                          the boxes-and-arrows UI (shared by both modes)
engine/instruments/fmx/                free FM: N operators, any waveform, any routing matrix
    FmxInstrument.{h,cpp}, FmxParams.{h,cpp}, FmxWaves.h
app/adx/scripting/fm1.py               adx.fm1
docs/fm1.md                            updated: the editor, the builder, what stock firmware can't do
tools/fm1_checks.py                    the hands-on checks (exists); + `fx1` (one CC at a time, slow)
tests/python/test_fm1_live.py, test_fmbuild.py, test_fm1_editor.py, test_scripting_fm1.py
tests/engine/fmx_*.cpp                 engine tests and goldens
```

## 4. Design

### 4.1 Whole-voice live edit

- Each edit marks the voice dirty. A 33 ms tick sends the **whole voice**
  (single-voice SysEx) if it is dirty and the last send was at least 40 ms
  earlier. The final state is always sent.
- A knob drag therefore produces about 25 voice sends a second. That is
  4 KB/s, well within USB MIDI.
- Function parameters that do work (mono) are sent as function parameter
  changes. They are not part of the voice.
- The mode is chosen from the profile: `param_change=1` uses the existing
  per-parameter `LiveEdit`, and anything else uses whole-voice. V15's profile
  says 0.
- Side effect: every send resets the device's playing envelopes, so a held
  note retriggers. The editor shows this on V15 as "notes retrigger while
  editing (stock firmware)".

### 4.2 The FM-1 instrument

- A track instrument named **FM-1**. Underneath it is a `dx7` channel, so it
  can also play adX's own dx7 engine for offline render. It also has an
  external-instrument send to the FM-1 port. Choose **Device**, **adX engine**
  or **Both** (for A/B comparison).
- The voice lives in the project. Opening the project or switching to the track
  pushes it to the device.
- The editor is on one screen:
  - the algorithm diagram, which is clickable;
  - 6 operator strips;
  - the selected operator's envelope, with handles you drag;
  - the pitch envelope, the LFO, the effects and the global settings.
- It reuses `panels/instrument/dx7/editor.py`'s drawing code. The generic
  parameter grid stays available behind "All parameters".
- Mapping from device controls: OP1–6 → strips; Algorithm → picker;
  ENV/PIT/LFO/FX → panels; MONO/POLY → switch; Oct± → track transpose;
  ARP/SEQ/PLAY/REC → adX's arp and pattern editor plus clock start/stop
  (Phase 11.5 §4.6); Presets/SAVE → browser.
- Presets are `.adxpreset` files in the user library (Phase 8 preset store).
  They hold the voice, the FX snapshot and the builder graph if there is one.
  `.syx` import and export of single voices and banks are kept.
- Morph (between two presets, by amount) and randomize (amount, with locks per
  section) are both undoable.

### 4.3 The builder

- **The model (`graph.py`).** Nodes are `Osc(wave, ratio|fixed_hz, detune,
  level, env)`. Edges are `Mod(src, dst, depth)` and `Out(node, level)`. Waves:
  sine, saw, square, triangle, pulse(width), noise, and a drawn wave of 64
  points.
- **Canvas.** Boxes and arrows. Drag from a box to another box to modulate it,
  or to Out. The preview plays through the current mode.
- **Device mode (`compile_dx7.py`):**
  1. Expand each non-sine wave into an operator recipe (`waves.py`):
     - **saw**: one operator with self-feedback 6–7;
     - **square**: stacked odd ratios 1 + 3 (+5) at 1/n levels;
     - **triangle**: odd ratios at 1/n² levels;
     - **noise**: high feedback on a high ratio;
     - **pulse/drawn**: nearest by harmonic fit.
     The recipes are fitted once, offline, against the dx7 engine's output by
     spectral error, and stored as data.
  2. Count the operators. More than 6 is an error that names the node to
     simplify.
  3. Search the 32 algorithms, plus the operator assignments, for a topology
     that contains the graph's edges with the fewest extra or missing
     connections. DX7 feedback is a single loop, and a recipe needing a second
     loop is flagged.
  4. Emit the voice and a **report row per node and per edge**: exact /
     approximated (what was used) / dropped (why). The canvas colours each one
     to match.
  - Deterministic: the same graph always gives the same voice (golden test).
- **Free mode.** The same graph plays on `fmx` (§4.5) exactly as drawn. The
  canvas shows "adX engine only" until the profile's `free_routing` capability
  says the device can run it.

### 4.4 Effects

- `fx.py` shows 24 knobs (CC 0–23 on V15/V14; CC 70–93 on V16). Each knob is
  labelled from the profile's `[FX_CC]` names where they have been
  **confirmed**, and "FX n" otherwise.
- `tools/fm1_checks.py fx1 <n>` sweeps a single CC slowly with on/off A/B. The
  owner names what they hear, and each answer is recorded in the V15 profile
  and in STATE.md. That closes P11.5-3's CC half.
- The FX state is a project snapshot, as in Phase 11.5 §4.6.

### 4.5 `fmx`, the free FM engine

- N ≤ 16 operators per voice. Each has a waveform (band-limited tables with
  mip levels for saw, square, triangle and pulse, a drawn table, and white
  noise), ratio or fixed frequency, detune, level, a DX7-style 4-rate/4-level
  EG, velocity and key scaling.
- An N×N modulation matrix, in which feedback is just the diagonal or any
  cycle. A cycle reads its source operator's previous sample (one-sample
  delay), as DX7 feedback does. Each output level feeds the mix.
- Phase modulation, as in the DX7. The modulation index is scaled so that a
  sine→sine graph at matching settings sounds like dx7 (a correlation test).
- Engine rules: no allocation on the audio thread, deterministic offline
  render, and per-block parameter smoothing.
- Cost gate: 32 voices × 8 operators on one core at 48 kHz/64 frames, measured
  by `bench_fmx.py`.
- Its parameters are ordinary `ParamRef`s, so automation, MIDI learn and macros
  work without extra code.

### 4.6 `adx.fm1`

```python
fm1 = adx.fm1                          # the connected device + the FM-1 track's voice
fm1.voice.algorithm = 5
fm1.voice.op[3].ratio = 2.0
fm1.voice.op[3].env.rate[1] = 80
fm1.voice.op[3].env.level = [99, 80, 60, 0]
fm1.fx[10] = 64                        # or fm1.fx.reverb once named
fm1.mono = True
fm1.push()                             # explicit send (edits also auto-send if live)
fm1.load("bass.syx"); fm1.save("My Bass")   # adX preset library
fm1.morph("Bass A", "Bass B", 0.3)
fm1.randomize(0.2, lock=["algorithm", "op1"])
g = fm1.build()                        # builder
g.osc("A", "sine").osc("B", "saw", ratio=2).mod("B", "A", depth=40).out("A")
report = g.compile()                   # device mode: voice + report rows
g.play(mode="free")                    # fmx
```

- Every call goes through the same undoable edit operations as the editor.
- On a device without the needed capability, a call raises a `ScriptError`
  that names that capability.

### 4.7 Capabilities and custom firmware

- `[CAPS]` in `.adxdevice` holds `param_change`, `glide`, `waveforms`,
  `free_routing` and `max_ops`. V15 has `0, 0, sine, 0, 6`.
- Custom firmware gets its own profile, matched by its identity reply. Turning
  on `free_routing` makes free mode send a graph to the device; the format will
  be defined with the firmware. That transport is **not** built in this phase.
- Flashing stays behind `ota.PROTOCOL_VERIFIED` and the owner's go-ahead in
  their own words (Phase 11.5 §4.11).

## 5. Tests

- **Live edit:**
  - a burst of 200 edits sends at most 26 voices a second, and the last voice
    equals the final state;
  - mono goes out as a function change;
  - a profile with `param_change=1` uses the per-parameter path.
- **Editor:**
  - every control round-trips to the voice bytes, using an offscreen widget
    test for each section;
  - dragging an envelope handle changes the right bytes;
  - morph and randomize are undoable, and locks hold.
- **Builder:**
  - each wave recipe is within the stored spectral error;
  - graphs that are already DX7 algorithms compile exactly (all 32);
  - a 7-operator graph gives a node-named error;
  - goldens of voice bytes and reports for 12 sample graphs, including the
    owner's "sine modulated by saw".
- **fmx:**
  - sine↔dx7 correlation is above 0.95;
  - band-limiting: saw at 5 kHz has no alias above −60 dB;
  - a cycle is stable;
  - offline equals live;
  - there is no allocation on the audio thread (existing harness);
  - bench gate.
- **Scripting:** the §4.6 example runs against `tools/virtual_fm1.py`, and the
  emulator's received voice matches.
- **Hardware (owner present, V15):**
  - the editor drives the device live;
  - a builder patch in device mode sounds as reported;
  - the FX names are confirmed.
  These are judgement checks, recorded in the owner's words.

## 6. Definition of done

Evidence 2026-12-02, local (Windows, emulated stock V15 via `tools/virtual_fm1.py --stock`):

- [~] §4.1 whole-voice live edit, on by profile: `test_fm1_live.py`, scenario `test_fm1_live_edit` (asserts `voice_sends`). Hardware half pending
- [x] §4.2 FM-1 instrument and editor, presets in the library, `.syx` in and out, morph and randomize; Play on adX / FM-1 / Both (dx7 `out.*`, NoteForward; `dx7_play_on_device_only_is_silent`): `test_fm1_editor.py`, `test_scripting_fm1.py`, scenario `test_fm1_stock_v15_editor`
- [x] §4.3 builder canvas; device-mode compiler with report (golden `tests/golden/fmbuild.json`); free mode on fmx: `test_fmbuild.py`
- [~] §4.4 FX knobs: labels from `[FX_NAMES]`; CC10/CC12 confirmed by ear 2026-12-01, the rest need `fm1_checks.py fx1 <cc>`
- [x] §4.5 fmx engine: `[fmx]` tests, golden `instrument/fmx` added (dx7 unchanged), Release cost gate 19.1 % of a core for 32 voices × 8 ops
- [x] §4.6 `adx.fm1`, documented (docs/fm1.md, docs/scripting.md), examples `scripting/examples/fm1_voice.py`, `fm1_builder.py`
- [x] §4.7 `[CAPS]` in all profiles; editor, manager and script read them
- [~] §5 local: Debug `adx_tests` full exit 0; Release fmx + cost gate exit 0; clang-tidy 460 files clean (one modernize-use-auto fixed); ruff and mypy clean; launcher check green; FM-1 scenarios 8/9 green run one by one. Open: `test_fm1_capture_sequencer` transport never starts in this session, and the file run in one process hits an access violation in `dx7_read` at the 6th-7th emulator fixture (also without the 20.5 tests; see STATE P20.5-1). CI pending (P20.5-0)
- [ ] Hardware: the owner's verdicts on live edit, a builder patch and the FX names, in their words

## 7. Order of work

1. Live edit (§4.1) and `[CAPS]`. Visible on the device on day one.
2. `adx.fm1` voice, FX and presets (§4.6 first half). These are thin over the
   existing `dx7` helpers.
3. The editor (§4.2).
4. FX naming session with the owner (§4.4).
5. `graph.py`, `waves.py`, the compiler and the canvas (device mode).
6. The `fmx` engine, then free mode, then builder scripting.
7. Docs, CI, launcher, ledger.

## 8. Risks

- **Retrigger on every voice send (V15).** This may make live editing
  unpleasant on held notes. The fallback is to send on mouse release only (a
  toggle). Firmware with `param_change` removes the problem.
- **Wave recipes are approximations.** A DX7 "saw" is a feedback saw. The
  report says so, and free mode is the exact path.
- **FX CC meaning.** The meaning of most CCs is unknown until the naming
  session. The knobs work before they are named.

## 9. Corrections found building it (2026-12-01)

- **Wave recipes are each wave's own Fourier series, not fitted against a render**
  (§4.3 step 1 asked for an offline spectral fit). A saw becomes one operator with
  feedback 6, or partials 1-4 at 1/n when the feedback loop is taken. A square becomes
  1, 3, 5 at 1/n, and a triangle 1, 3 at 1/n² (5 falls under the 4 % floor). A pulse or
  a drawn wave becomes its three strongest harmonics, and noise becomes feedback 7. The
  report states each approximation, so a fit can replace the numbers later without
  changing anything else.
- **fmx has 8 operators, not 16.** Each operator is a set of scalar parameters (21 of
  them) plus a row of the matrix: 8 gives 234 parameters, and 16 would give 594. The
  cost gate in §4.5 was already stated for 8.
- **fmx envelopes are ADSR, not DX7 four-rate/four-level.** The builder keeps the DX7
  envelope. Free mode fits it to fmx's ADSR with the fit that "Convert to FM" already
  uses (`dx7._rate_seconds`). Device mode uses the envelope exactly.
- **fmx's drawn wave is eight harmonic amplitudes (`opN.h1..h8`), not a 64-point
  table.** A parameter is a scalar, so a table cannot be automated or saved as
  parameters. The builder keeps the 64 points and passes their first eight harmonics.
  fmx drops any harmonic above Nyquist.
- **The cost gate is a C++ `[.perf]` case (`fmx_cost_gate`), not `tools/bench_fmx.py`.**
  It uses the same harness and allocation guard as `instrument_cpu_cost`.
- **There is no separate "FM-1" instrument type.** Every dx7 channel opens in the FM-1
  editor. `adx.fm1` makes a dx7 channel named "FM-1". §4.2's **Device / adX engine /
  Both** choice is the dx7 instrument's new `out.port`, `out.channel` and `out.local`
  parameters, plus the editor's **Play on** box:
  - The engine forwards the channel's notes to the FM-1's MIDI output slot.
    `engine/instruments/midiout/NoteForward` follows the same rules as the midiout
    instrument.
  - `out.local` 0 silences adX's own engine.
  - The manager re-points `out.port` when the device reconnects
    (`point_dx7_outputs`).
  - Without a connected device, "FM-1" is refused, so a track is never left silent.
- **Live edit sends at most every 30 ms, not 40.** With the manager's 33 ms tick, a
  40 ms interval sent on every other tick only, about 15 voices a second.
- **Every shipped profile, V16's included, has `PARAM_CHANGE=0`.** Only V15 was
  measured. The others are assumed to behave like stock until checked. The
  `fm1_live_edit` scenario therefore now asserts whole voices on its emulated V16.
- **A preset's effects and builder graph live in a sidecar, `<name>.fm1.json`**, next
  to the `.adxpreset`. The preset format holds only channel parameters.
- **The old dx7 overview's buttons are in the FM-1 editor:**
  - Export `.syx` and Save preset are in Presets.
  - Convert to FM is in the Overview.
  - Send to FM-1 is in the Overview.

  `Dx7Overview` itself is kept, because its tests use it.
