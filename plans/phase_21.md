# Phase 21 — Close the code debt · XL

| | |
|---|---|
| **Status** | Planned 2026-12-03; re-prioritised 2026-12-04: workstream G (free stand-ins for FL Studio's plugins) comes first, then optional H (clones of the simple FL plugins) |
| **Governs** | **G first:** sound comes from FL Studio's stock plugins and any FL Studio-compatible plugin, and adX stops making its own sounds and free stand-ins replace FL Studio's plugins (plugin host: VST2, 32-bit bridge, AU on the Mac; the stand-in manifest and fetch script; the browser; the pack phases' gates). Then every open issue in STATE.md that a change to code, tests, assets or CI can close. Touches the engine (render, scheduler, recorder, `dx7` capture path), the app (session grid, browser, docks, shortcuts, theming), the test harness and CI |
| **FINAL_PLAN refs** | §5.6 Plugins & I/O (widened by G: VST2, AU), §7 Final review (this phase runs just before it), §9 (hardware halves stay deferred; agent-run checks) |
| **Entry criteria** | Phases 0–13, 11.5, 11.6 and 20.5 Done or built; Phases 14–19 committed (ebc139f). Phase 20 does not have to be Done: workstream A finishes it. G needs internet for the downloads and the owner once for account-gated freeware |
| **Hardware** | None. Every box here is agent-run. Anything that needs a device is listed in §2 and stays out |

---

## 0. The owner's change of direction (2026-12-04): highest priority, do next

The owner's words, verbatim:

> ive changed my mind. i want adx to not actually make the samples. i think the quality
> of recreation and need for a listening gate is wayyyyy too long. instead find the
> defauly plugins fl studio ships with for sound, and integrate those into adx. adx must
> also be able to support any other fl studio compatible synth/instrument
>
> Add this to phase 21, as the highest priority fix that must be done next. include my
> reasoning and requirements verbatim and address every part of them. remember adX is
> only for me.

The owner's review answers, 2026-12-04 (verbatim where quoted):

- Route through the FL Studio plugin: approved at first, then superseded by the next answer.
- Existing packs: "Freeze, hide".
- FL Studio edition: "i wont actually own FL Studio at any point of this, therefore, can you
  switch th the closest free equivalents of every fl studio? itll be the equivalent of the
  Produceer / Signature grade, so match as many of those as possible, and bring in as many
  free options fl studio offers as well."
- Formats: "VST2 (64-bit), 32-bit plugins, AU on Mac, whatevers needed for my previous answer."
- Second round: allow freeware that needs an account (the closest match wins); install into
  adX's own folder (`%LOCALAPPDATA%\adX\Plugins`); each plugin starts on the maker's
  factory preset closest to the FL default, chosen from its description, not by ear;
  build from the G3 table as written.

So FL Studio itself is never on this machine. Image-Line hasn't sold VST/AU versions of its
plugins since 2021 and offers none for free. Its only route into another host is the FL
Studio plugin, which needs FL Studio. So adX gets **free plugins that stand in for each
FL Studio plugin**, as close as can be found.

How this plan meets each part:

| Owner's words | What it means here | Where |
|---|---|---|
| "i want adx to not actually make the samples" | adX stops building, recreating and tuning its own sounds. No new pack, no recreation of a sampled instrument, no more loudness or tuning work on pack sounds. The packs already in the tree are frozen and hidden (owner's answer): still there so old projects and goldens open and render, but out of the browser's front page | G6 |
| "the quality of recreation and need for a listening gate is wayyyyy too long" | Every listening gate and the pick that rides on it is **withdrawn by the owner**: P12-2, P13-1, P14-1, P15-1, P16-2, P17-1, P18-2, P19-2. They close as "withdrawn 2026-12-04", not as passed. The sound work that only existed to feed them is dropped: E1, E2, B4, C2. No item in G needs the owner's ears: the free plugins are judged by their makers, and adX only checks they load, play and save | §2, G6 |
| "find the defauly plugins fl studio ships with for sound" + "closest free equivalents of every fl studio … Produceer / Signature grade … as many free options fl studio offers as well" | G3 lists every instrument and effect in FL Studio's Fruity, Producer and Signature editions. Each gets the closest free plugin, and the table records why it was picked. All Plugins-only extras (Harmor and others) get a free stand-in too where one exists. FL features that are part of FL itself rather than a sound source (Patcher, Layer, Edison, Wave Candy, Spectroman, MIDI Out) map to the adX feature that already does that job | G3 |
| "integrate those into adX" | `fetch_free_plugins.py` downloads each one from a pinned URL with its SHA-256 and installs it. Each gets a browser entry named for the FL plugin it stands in for ("Sytrus → OctaSine"), plus a default patch so it makes sound when dropped. New projects start from them | G4 |
| "adx must also be able to support any other fl studio compatible synth/instrument" + formats answer | FL Studio hosts 32- and 64-bit VST 1/2, VST3, CLAP and its own native format on Windows, plus AU on macOS. adX already hosts 64-bit VST3 and CLAP (Phase 9). G adds VST2, 32-bit plugins through the bridge, AU on the Mac, and the folders FL Studio scans. Several of the free stand-ins are VST2-only or 32-bit-only, so G1 and G2 are needed for G3 anyway. **FL-native-format plugins can't be supported**: only FL Studio loads them, and FL won't be here. Third-party plugins almost never ship only in that format | G1, G2, G5 |
| "Add this to phase 21, as the highest priority fix that must be done next" | G is first in §7 and gets nothing in front of it. The rest of the phase follows it | §7 |
| "remember adX is only for me" | Nothing is redistributed, so freeware licences that forbid bundling don't matter: adX downloads and installs for this one machine. A plugin SDK's redistribution terms don't matter either, because adX ships to nobody. Freeware that needs an account to download is fetched by the owner once, and the script then checks its hash | G1, G4 |

## 1. Objective

After this phase:

- adX's sounds come from free stand-ins for every FL Studio plugin, and adX loads any plugin
  format FL Studio loads except FL's own native one (§3 G).
- The only open items in STATE.md are the **hardware halves** in the Final review list
  (P8-1, P9-1, P9-4, P11, P11.5, P20.5-2, and Phase 20's real-Mac box), plus the FM-1
  device facts only a device can give (P11.5-3, P11.5-5, P11.5-6's FX naming).

The listening gates are no longer open items: the owner withdrew them on 2026-12-04 (§0).

Nothing else may remain open. Each issue is closed by its own **Fixed when** in STATE.md,
or by the stricter test given here. "Accepted" is not a closing state in this phase:
P11-11 was accepted in Phase 11, and here it gets fixed.

## 2. What stays out, and why

| Item | Why it is not code | Where it goes |
|---|---|---|
| P8-1, P9-1, P9-4, P11, P11.5, P20.5-2 | real interface, keyboard, pad controller, FM-1 | Final review, unchanged |
| P11.5-3 FX CC order, OTA layout | only a real FM-1 can confirm the byte layout | Final review FM-1 run |
| P11.5-5 V14/V16 identity bytes | needs those firmware versions on a device | Final review, if one is at hand |
| P11.5-6 remaining FX CCs named | told apart by ear on the device | Final review (`fm1_checks.py fx1 <cc>`) |
| Phase 20 §6: real Mac 30 min, trackpad feel | hardware half and a judgement box | Final review |
| Phase 20 Developer ID + notarisation | needs the owner's Apple Developer account | owner, when they want to distribute; ad-hoc signing ships |
| P12-2, P13-1, P14-1, P15-1, P16-2, P17-1, P18-2, P19-2 | listening gates and picks | **withdrawn by the owner 2026-12-04** (§0); closed as withdrawn, not passed |
| E1 (P16-1), E2 (P13-1's second chain), B4 (P15-2), C2 (P19-5) | sound-making work that only fed the gates | dropped with them (§0); each issue closes as "withdrawn: adX no longer makes its own sounds" |

## 3. Deliverables, by workstream

### G. Free stand-ins for FL Studio's plugins are adX's sound source · do first

FL Studio will never be installed (§0). G1 and G2 come first, because several stand-ins
need them.

- **G1 · VST2 hosting.** Phase 9 left VST2 out (phase_9.md §7). FL Studio loads it, and
  several stand-ins in G3 are VST2-only.
  - Add `engine/plugin/vst2/Vst2Module.cpp` beside `clap/` and `vst3/`, running in the
    existing out-of-process bridge like the other two.
  - It covers scan, instantiate, process (32-bit float, and 64-bit where the plugin offers
    it), MIDI events, parameters and automation, chunk state through `StateBlob`, the
    editor through `EditorWindow`, and `audioMasterTimeInfo` transport.
  - Use a small VST2 header of our own. Steinberg no longer licenses its VST2 SDK to new
    hosts, and adX ships to nobody, so this is a build matter, not a legal one.
  - Scan the folders FL Studio scans: `C:\Program Files\VstPlugins`,
    `C:\Program Files\Steinberg\VstPlugins`, `C:\Program Files\Common Files\VST2`, their
    `(x86)` twins, and adX's own install folder from G4.
- **G2 · 32-bit plugins.** FL Studio loads 32-bit VST on 64-bit Windows, and some classic
  freeware stand-ins only exist as 32-bit builds. adX supports them like this:
  - build a 32-bit bridge child (`adx_plugin_host_x86`, the same source as `adx_plugin_host`);
  - pick it by reading the DLL's PE machine field during the scan;
  - use the same shared-memory audio link (`SharedAudio.h` needs fixed-width fields only).
- **G3 · The stand-in table.**
  - Each row is a candidate. Before it's pinned, check it: it's free, it still downloads,
    it's 64-bit, it loads in adX, and it's the closest match. Record the final pick and the
    reason in §9, and swap a candidate out if a closer free one turns up.
  - Prefer, in order: open source; VST3 or CLAP; a direct download over one that needs an
    account.
  - Edition: **F** = in every edition (including Fruity), **P** = Producer, **S** =
    Signature, **A** = All Plugins only (stand-in where one exists).

  | FL plugin | Ed. | What it is | Free stand-in (candidate) |
  |---|---|---|---|
  | 3x Osc | F | 3-oscillator subtractive | Surge XT (already pinned) |
  | FLEX | F | preset-player synth | Decent Sampler + free libraries; Spitfire LABS |
  | FPC | F | drum pads | Sitala |
  | Fruity DX10 | F | 2-op FM | Dexed (already pinned) |
  | Sampler / Audio Clip | F | one-shot sampler | Sitala; TX16Wx |
  | Fruity Slicer | F | beat slicer | Shortcircuit XT |
  | Fruity Kick | F | sine kick | Punch BD (VST2, 32-bit; also tests G2) |
  | BooBass | F | bass guitar | Ample Bass P Lite II |
  | FL Keys | F | piano | Keyzone Classic; LABS Soft Piano |
  | MiniSynth / SimSynth | F | simple VA | TAL-NoiseMaker |
  | Fruity Soundfont Player | F | SF2 player | Juicysfplugin; sforzando (already installed) for SFZ |
  | Fruity Granulizer | F | granular | Argotlunar |
  | Plucked! | F | Karplus-Strong | RipplerX |
  | Sytrus | P | FM / additive / subtractive | OctaSine; Dexed for DX patches |
  | DirectWave | P | multisampler | Decent Sampler; TX16Wx |
  | Slicex | P | slicer | Shortcircuit XT |
  | Drumaxx | P | drum modelling | Drumatic 3 (VST2, 32-bit) |
  | GMS | P | subtractive/FM groove synth | Surge XT |
  | PoiZone, Sawer | P | VA | OB-Xf (OB-Xd successor); TAL-NoiseMaker |
  | Toxic Biohazard | P | FM + subtractive | Surge XT |
  | Sakura | P | physical string | RipplerX; Surge XT string osc |
  | Transistor Bass | P | 303 | JC303 |
  | Harmless | P | additive/subtractive | Vital (free tier) |
  | Morphine, Ogun | P | additive | Vital |
  | Kepler / Kepler Exo | P | big multi-osc / wavetable | Vital |
  | Autogun | S | Sytrus preset player | Vital presets |
  | Vocodex | S | vocoder | TAL-Vocoder |
  | Gross Beat | S | time/volume gate | Kilohearts Essentials (Trance Gate, Tape Stop) |
  | NewTone / Pitcher | S | pitch correction | MAutoPitch (Melda free bundle); Graillon free |
  | Hardcore | S | guitar FX | Ignite Amps set |
  | Harmor | A | additive resynth | Vital (resynth via wavetable import) |
  | Fruity Reeverb 2 | F | reverb | Dragonfly Reverb; Valhalla Supermassive (installed) |
  | Fruity Delay 3 | F | delay | Valhalla Freq Echo (installed); Airwindows |
  | Parametric EQ 2 | F | EQ | TDR Nova |
  | Fruity Limiter / Maximus | F / P | dynamics | LoudMax; TDR Kotelnikov; Melda MMultiBandCompressor free tier |
  | Soundgoodizer | F | OTT-style upward/down comp | Xfer OTT |
  | Fruity chorus, flanger, phaser, filters | F | modulation and filters | Kilohearts Essentials; Airwindows (already pinned) |
  | Blood Overdrive, Distructor, Fast Dist | F | distortion | Airwindows; ChowTapeModel (already pinned) |
  | Love Philter | F | filter sequencer | Kilohearts Essentials filters |
  | Stereo Shaper / Enhancer | F | stereo | Ozone Imager |
  | Vintage Chorus | P | Juno chorus | TAL-Chorus-LX |
  | Patcher, Layer, MIDI Out | F | routing | adX racks, layers and MIDI out (Phases 4, 9) |
  | Edison, Wave Candy, Spectroman | F / P | editor, analysers | adX audio editor and analysers (Phases 8, 10) |

- **G4 · Install and integrate.**
  - `tools/fetch_free_plugins.py` reads a checked-in manifest
    (`tools/free_plugins_manifest.json`: URL, SHA-256, format, bitness, licence, which FL
    plugin it replaces). It downloads, verifies and unpacks into
    `%LOCALAPPDATA%\adX\Plugins\{VST2,VST3,CLAP}`, which adX always scans.
  - Plugins that need an account to download (marked `manual` in the manifest) are
    downloaded by the owner once into `%LOCALAPPDATA%\adX\Downloads`; the script verifies
    their hash and installs them.
  - Installer-only freeware is run silently when it supports that, otherwise once by
    hand.
  - Each plugin gets a browser entry labelled with the FL name it stands in for, plus a
    shipped default state that makes sound when dropped (the plugin's own init patch, or
    its maker's factory preset closest to the FL plugin's default). The browser can search
    by FL name: typing "Sytrus" finds OctaSine.
  - New projects start from these.
  - A project that uses one opens without it installed, shows the missing-plugin dialog
    (A8) with a "fetch it" button that runs the script, and keeps the state blob untouched.
- **G5 · AU on the Mac.** FL Studio on macOS loads AU. Add `au/AuModule.mm` (AUv2 through
  AudioToolbox) to the Mac bridge, scheduled with workstream A. The manifest carries the
  Mac builds of each stand-in, where the maker offers one.
- **G6 · Stop making sounds.**
  - The built-in packs move under a collapsed "adX packs (frozen)" group in the browser.
  - Built-in instruments stay, because old projects, goldens and `dx7`/FM-1 depend on them.
  - Move the sound-making tooling to `tools/legacy/`: `tools/packs/listening_pack.py`,
    `listen_gui.py` and the pack build scripts. Drop their CI jobs; goldens that already
    exist still run.
  - Delete the `build/listening-all` junctions.
  - Close the gates and dropped items in §2 as withdrawn in STATE.md, quoting §0.
  - Update FINAL_PLAN §5.6 and phase_9.md §7 to name VST2, 32-bit and AU.
- **G7 · Tests.**
  - In CI:
    - `vst2_fixture_instrument`: a tiny VST2 synth we build, like the Phase 9 VST3 and
      CLAP fixtures. Note on gives the expected sine, state round-trips, and parameter
      automation is sample-accurate.
    - The same as a 32-bit build (`vst2_fixture_x86`).
    - VST2 crash isolation.
    - A scan test for the PE machine pick and the folder list.
    - `free_plugins_manifest_valid`: schema, every FL row in G3 has a stand-in or a named
      adX feature, and no hash is missing.
  - On this machine (`[freeplugins]`, local like `[wannacry]`, because some downloads need
    an account):
    - `stand_in_inventory`: every installed stand-in loads, its default state makes
      non-silent audio from a C4 (or passes audio, for effects), and it saves and reloads
      bit-identical.
    - A driver scenario that searches "Sytrus", drops the result, plays it and saves.
  - On the Mac: `au_fixture_instrument`.

### H. Optional: clones of the simple FL plugins, checked against the FL trial · after G

Approved by the owner 2026-12-04, as the follow-up to G. It is optional: **G is the
default sound source and is not held up by H**. H starts only when G's §6 box is ticked.

**Why only the simple ones.** For adX to load FL `.fst` patches and sound like FL, two
things are needed per plugin: a reverse-engineered patch format and a rebuilt DSP engine.
For small, well-understood designs that is weeks of work. Sytrus (6-op FM with filters and
a modulation matrix) and Harmor (additive resynthesis) would take months each, and they
already have close free stand-ins in G (OctaSine, Dexed, Vital). FLEX, FPC and DirectWave
play Image-Line's sample content, which can't leave FL. NewTone, Pitcher and Gross Beat
aren't worth it. So H covers only these:

| Clone | FL plugin | Notes |
|---|---|---|
| H1 | 3x Osc | 3 oscillators (shapes, coarse/fine, pan, phase, detune), stereo phase offset, "invert", plus FL's channel envelope and filter where the preset stores them |
| H2 | Fruity Kick | sine with pitch sweep, decay, click, distortion |
| H3 | BooBass | 3-knob bass, tone and velocity |
| H4 | Plucked! | Karplus-Strong with decay, colour, normalize, gate, widen |
| H5 | Fruity DX10 | 2-op FM; the patch maps onto adX's existing `dx7` engine where it can, own small engine otherwise |
| H6 | Simple effects | Fruity Delay 3, Parametric EQ 2, Limiter, Chorus, Reeverb 2 (last; closest match only) |

**The oracle: the FL Studio trial, installed by the owner when H starts.** It has no time
limit, every stock plugin works in it, and it saves presets. It just can't reopen `.flp`
projects. The owner still never buys FL; the trial is only a reference to compare against,
never part of a project. Before relying on it, check two things and record both in §9:
whether the trial **loads** `.fst` presets, and whether the FL Studio VSTi it installs
works inside adX. If the trial can't load presets, the rest of H still works with
presets saved fresh in the trial.

Per clone, in order:

1. **Patch format.** Save the plugin's default preset in the trial, then change one control
   at a time and save again. Diff the `.fst` files: FL presets are event streams like
   `.flp`, and the plugin's own data is a blob inside. Write
   `tools/fl/fst_<plugin>.md` (the byte map) and `engine/instruments/flclone/<Plugin>Patch.cpp`
   (parser). Unknown bytes are kept and reported, never guessed.
2. **Engine.** `engine/instruments/flclone/<Plugin>Instrument.cpp`, a normal adX instrument
   (registered in `engine/instruments/Factory.cpp`). It loads `.fst` through the parser,
   and saves its state in `.adx` like any instrument.
3. **Automatic comparison. No listening gate, ever.**
   - Render the same `.fst` and the same MIDI through the trial (the FL Studio VSTi hosted
     by adX, or FL's own export) and through the clone.
   - The test `flclone_matches_fl[<plugin>-<preset>]` (local only, marker `[fltrial]`)
     checks envelope correlation > 0.98, spectral centroid within 2 %, loudness within
     0.5 LU, and pitch within 1 cent. These are the same kind of checks as `dx7_matches_dexed`
     (F1).
   - Use every factory preset of that plugin, and keep the FL renders as hashed reference
     WAVs under `build/fl_reference/` (local, not committed). A clone that can't reach the
     bar on a preset gets that preset listed in §9 with the measured numbers.
   - The owner is never asked to listen.
4. **Browser.** Clones appear in the browser under their FL name, ahead of the G stand-in
   for the same plugin. Each clone's FL factory presets, read from the trial install, sit
   under it in the browser. A user `.fst` dropped on the browser opens in its clone.

What H does **not** do: load FL-native plugin DLLs, ship any Image-Line file, or make a
project depend on the trial. Bounced audio as a fallback for FL tracks (one proposal the
owner pasted) is not needed, because nothing in a project ever runs FL.

H's tests: `fst_<plugin>_parses` (CI, on checked-in synthetic `.fst` files built from the
byte map, not Image-Line's presets) and `flclone_matches_fl` (local, `[fltrial]`).

### Handoff for the agent starting G

What exists already (don't rebuild it):

- **Plugin host, Phase 9:**
  - `engine/plugin/`: `Scanner.cpp`, `PluginCache.cpp`, `PluginHost.cpp`,
    `PluginInstrument.cpp`, `PluginNode.cpp` and `StateBlob.cpp`. `StateBlob` already saves
    and restores each plugin's state inside `.adx`, so VST2 chunks only need to plug into
    it.
  - Format modules: `vst3/Vst3Module.cpp` and `clap/ClapModule.cpp`. Add
    `vst2/Vst2Module.cpp` beside them, following the same interface (`Module.cpp`,
    `Instance.h`).
  - Out-of-process bridge: `engine/plugin/Bridge/`. The child executable is
    `adx_plugin_host` (`engine/plugin/CMakeLists.txt:44`), with `ChildMain.cpp`,
    `HostProcess.cpp`, `SharedAudio.h`, `AudioLink.cpp` and `EditorWindow.cpp`. The
    32-bit child in G2 is a second target of the same source, `adx_plugin_host_x86`.
  - Search paths: `defaultSearchPaths()` in `engine/plugin/Scanner.cpp`, around line 170.
    It covers CLAP/VST3 in Common Files and `%LOCALAPPDATA%\Programs\Common`, plus
    `ADX_PLUGIN_PATH`. Add the VST2 folders and `%LOCALAPPDATA%\adX\Plugins\*` there. On a
    Mac it says "Audio Units are not hosted"; G5 changes that.
- **Test fixtures:** `tests/fixtures/plugins/Vst3TestPlugin.cpp` and `ClapTestPlugin.cpp`
  (CMake in the same folder), C++ tests in `tests/cpp/plugin/`, and Python in
  `tests/python/test_plugin_lifecycle.py` and `tests/scenarios/test_real_plugins.py`. The
  VST2 fixture goes next to them as `Vst2TestPlugin.cpp`.
- **Pinned real plugins:** `tools/fetch_test_plugins.py` (URL plus SHA-256). Copy its
  pattern for `tools/fetch_free_plugins.py`.
- **Local-only pytest markers:** `pyproject.toml` `markers` (around line 76), where
  `wannacry` is declared. Add `freeplugins` and `fltrial` the same way, and exclude them
  in CI's `-m` expression (`.github/workflows/ci.yml`).
- **Browser:** `app/adx/panels/browser/panel.py` and `drag.py`.
- **Missing-plugin dialog:** this is A8, not built yet. G4's "fetch it" button lands with
  A8; build A8's Windows half inside G if G gets there first.
- **Already installed on this machine:** Valhalla Supermassive, Freq Echo and Space
  Modulator, and sforzando (VST3). Plogue has a CLAP folder too.
- **Build and test conventions:** the memory notes and `plans/STATE.md` "How this file
  works". Builds and CI run in the background. Python is 3.12 at the system level, not
  the repo venv. Test windows go on the ASUS monitor. No co-author trailers in commits.
  Long runs never poll in the foreground.

Decisions already made by the owner (don't ask again):

- FL Studio is never owned. The trial is allowed only as H's comparison reference.
- Freeware that needs an account to download is allowed; the owner downloads it once.
  Ask the owner for those downloads in a single batch, at the end of a work session.
- Plugins install into `%LOCALAPPDATA%\adX\Plugins`.
- A dropped plugin starts on the maker's factory preset closest to the FL default, chosen
  from the preset's description, not by ear.
- The G3 table is approved; swaps go in §9 with a reason.
- Packs are frozen and hidden, not deleted.
- Listening gates are withdrawn. Never add a listening gate, an "owner hears it" box, or
  a judgement box for sound.

Open questions for the first G session, to answer from the machine and record in §9:

- The exact download URL and current version of each G3 candidate, and whether it is 64-bit.
- Which candidates need an account (expected: Vital, Spitfire LABS, Kilohearts
  Essentials, Xfer OTT, TDR Nova/Kotelnikov, the Melda free bundle).
- Which candidates are VST2-only or 32-bit-only, which sets the order of G1 and G2.

### A. Finish macOS (Phase 20)

Work through phase_20.md §10's "Left" column and its §6 Definition of done, except the
two boxes in §2. Phase 20 is marked Done (hardware deferred) when that is complete; its
plan stays the authority, this section only schedules it.

- **A1 Numerics:** `no_fma_contraction` across our code (third-party already done in
  13f2b42); first Mac golden run decides whether `hashes-macos-arm64.txt` is needed
  (phase_20.md §11 correction 3); `golden_cross_platform` green.
- **A2 Audio/MIDI:** audio workgroup join for render helpers; microphone permission
  request and the denied state in the UI; WASAPI/ASIO rows hidden on a Mac.
- **A3 Sandbox:** quarantine diagnostic; every phase_20.md §5 sandbox test, including
  `sandbox_late_blocks_mac` (correction 4 decides whether `waitAny` needs a doorbell word).
- **A4 Editors:** `EditorWindowMac.mm`, the child's run loop, `hostActivated`.
- **A5 App:** shortcuts with Cmd, trackpad pinch and scroll, menu roles (About, Preferences,
  Quit), `QFileOpenEvent`, `grab()` screenshots for the driver.
- **A6 Packaging:** `adX.app` and `adX.dmg`, ad-hoc signed inside out, entitlements;
  `test_installer_macos`.
- **A7 CI:** full-check jobs on the Mac, BlackHole in `macos-scenarios`. When both Mac
  jobs and the full check are green twice running, remove `continue-on-error`
  (`.github/workflows/ci.yml`, the BRING-UP block) so a Mac failure fails the run.
- **A8 Moving projects (§4.11):** plugin-path rescan rule, the missing-items dialog, the
  GM fallback warning, the MIDI device fallback.
- **A9** `docs/macos.md`.

### B. Engine correctness

- **B1 · P19-4, export starts late with a Voice channel.** `renderOffline` trims the graph's
  `latencySamples` from the head of the render and renders that much extra at the tail, so
  the file starts on the timeline whatever the latency. Test `export_starts_on_timeline`:
  a Voice note and a synth note at the same tick land on the same sample in the export.
  Goldens that move are regenerated in one commit with the reason.
- **B2 · P11-10, phase seeding follows the placement.** VA and DrumSynth seed oscillator
  start phase from (source pattern id, note id), not the placement id, so a recorded
  performance renders sample-identically. `scenario_scripted_set_20min` compares samples
  instead of RMS envelopes. Every VA and DrumSynth golden moves: regenerate them in one
  commit, and back it with a band-level check (spectral centroid and loudness per
  golden within 0.5 % and 0.1 LU) so the re-baseline cannot hide a real sound change.
  Do this first in the phase, so the owner's listening gates hear the final engine.
- **B3 · P11-11, bit identity with rate changes.** The recorder writes tempo events whose
  sample positions reproduce the live rate exactly (store the rational step, not a
  rounded BPM; or add a sample-anchored tempo event to `.adx` if it can't be expressed).
  `performance_record_roundtrip_with_nudges` becomes bit-identical.
- **B4 · P15-2, Raw Kick sharp at G1.** Find why only G1 is off by 5.2 cents (likely the
  pitch envelope's end point against the key's fundamental at low keys), fix it, drop the
  xfail on `kick_lab_per_key_tuning`.
- **B5 · P11.5-2, clocked-device takes 11.7 ms late.** Takes from a device following adX's
  clock are shifted by the measured MIDI round trip; `fm1_capture_sequencer` holds 1 ms
  against `tools/virtual_fm1.py`. The real-device number is checked in the Final review.

### C. Performance and test-harness stalls

- **C1 · P11-15, idle helpers.** A piece wakes at most as many crew helpers as its plan is
  wide; a one-step piece runs inline; no 50 µs spin when there is no work. Test
  `crew_wakes_only_plan_width` (counts wakes), and the stand-in on the timer backend under
  1.2 cores with workers on.
- **C2 · P19-5, pack CPU over budget.** Rerun `pack_hyperpop_cpu` and `pack_hardcore_cpu`
  on a quiet machine (no WSL VM, no stray `pythonw`, see the leaked-instances check). If
  still over, profile and fix the regression; do not raise the limits.
- **C3 · P12-1, GPU frame tests hang.** The driver checks that its target screen is awake
  and producing vsync before it starts, and fails in 10 s with "display asleep" instead of
  hanging. Then measure `test_perf_frames_gpu` and `test_perf_mixer_gpu` with the display
  on and record the numbers. If they still hang with the display on, it is an adX bug and
  is fixed here.
- **C4 · P20.5-3, Windows Release theme-switch stall.** Find why `setStyleSheet` stalled
  for over 4 minutes on the Windows Release runner (96c33ef worked around it). Add timing
  around each theme switch in the test and a faulthandler dump at 60 s, run the six-theme
  version on CI until it reproduces or ten runs pass, then fix the cause (likely an
  app-wide restyle polishing every widget, including hidden ones; restyle per top-level or
  cache the polished style). Restore all six themes in `test_edit_undo_save_and_theme`.

### D. App features and consistency

- **D1 · P11-9, audio in the session grid.** Audio cells launch, loop and follow quantize
  like pattern cells; a playlist item dragged into the grid becomes a cell, and a cell
  dragged to the playlist becomes a placement (phase_11.md §4.9). Tests:
  `audio_cell_launches_quantized`, `playlist_session_drag_roundtrip` (driver scenario).
- **D2 · P18-1, break drop target.** Dropping an audio file on the browser runs
  `import_break.py` and the sliced preset appears in the browser without a Preferences
  path. Driver scenario `browser_drop_break`.
- **D3 · P10.5-3, docks tab differently.** Find the race (likely `restoreState` before every
  dock is registered, or a dock's size hint depending on font load), make the default
  layout deterministic. Test: ten fresh launches give an identical dock tree.
- **D4 · P11.6-1, shortcuts outside the registry.** `test_no_unregistered_shortcuts` walks
  every panel's QActions and QShortcuts; each one with a key is a registry action. Fix
  what it finds.

### E. Library and assets

- **E1 · P16-1, Iowa MIS.** Add Iowa MIS to `fetch_libraries.py` with hashes and its license
  note, verify, and sample the rows (alto flute, E-flat and bass clarinet, soprano and
  alto sax, bass trombone, crotales). Drop their "known weak" tags. The owner hears them
  in the Phase 16 gate.
- **E2 · P13-1, quiet kits.** Build the alternative chain for Hyper Kit and Lo-Fi Kit
  (final clipper ceiling 0 dB and a true-peak limiter at -1 dBTP) as a selectable variant
  that reaches -10 LUFS ±2. Keep the approved chain as the default. The owner picks by ear;
  `pack_loudness_window` checks whichever is default (xfail removed either way: the
  approved chain gets its own documented window if the owner keeps it).

### F. Verification debt

- **F1 · P11.5-1, check `dx7` against Dexed.** Write Dexed 1.1.0's plugin state with a chosen
  cartridge and voice (the state holds the cart as SysEx; build it, don't reverse private
  fields we don't need). Realplugin test `dx7_matches_dexed`: five fixture voices,
  envelope correlation > 0.98, centroid within 2 %.
- **F2 · P11.5-4.** `fetch_fm1_firmware_catalog.py` reads a checked-in, hash-pinned manifest
  (`tools/fm1_firmware_manifest.json`) since no machine-readable list exists. Try the
  fm1-emu oracle: if it builds, add `dx7_matches_fm1emu`; if not, record why in §9 and the
  issue closes on the record.
- **F3 · P19-3 and the full check.** Per-push CI and the full check green on Windows and
  macOS on the finished tree, tag `phase-21`. This is the first full check that covers
  Phases 14–19.

## 4. Tests

New, by workstream: `export_starts_on_timeline` (B1), `phase_seed_follows_source` and the
sample-compare `scenario_scripted_set_20min` (B2), bit-identical
`performance_record_roundtrip_with_nudges` (B3), `kick_lab_per_key_tuning` without xfail
(B4), `fm1_capture_sequencer` at 1 ms (B5), `crew_wakes_only_plan_width` (C1),
`driver_display_awake_check` (C3), six-theme `test_edit_undo_save_and_theme` (C4),
`audio_cell_launches_quantized`, `playlist_session_drag_roundtrip` (D1), `browser_drop_break`
(D2), `dock_layout_deterministic` (D3), `test_no_unregistered_shortcuts` (D4),
`iowa_mis_rows_sampled` (E1), `pack_loudness_window` without xfail (E2), `dx7_matches_dexed`
(F1), plus Phase 20's own §5 list (A).

Every xfail in the tree is either removed or points to a §2 item. `lint.py` gets a rule:
an `xfail` or `skip` reason must name a STATE.md id that is open.

## 5. Golden discipline

B1 and B2 move goldens; nothing else in this phase may. Each moves them in its own commit
whose message names the issue and the reason, with the band-level check (B2) green before
and after. Any other golden change is a bug.

## 6. Definition of done

- [~] **G** (2026-12-05: everything but AU; G5 waits for workstream A's Mac bridge, as
      §7 schedules it. CI run on dc3de12: every G test green on Windows and macOS):
      VST2 and 32-bit hosting pass their CI tests. AU passes on the Mac. Every G3 row has
      a pinned stand-in or a named adX feature, and `stand_in_inventory` is green on this
      machine. The browser finds each one by its FL name. The packs are frozen and hidden. The
      withdrawn gates are closed in STATE.md.
- [ ] Phase 20's §6 is complete except its hardware half and its judgement box; Phase 20
      marked Done (hardware deferred); Mac CI jobs no longer `continue-on-error`.
- [ ] P19-4, P11-10, P11-11, P15-2, P11.5-2 closed by the tests in §3 B.
- [ ] P11-15, P19-5, P12-1, P20.5-3 closed by §3 C; all six themes back in the theme test.
- [ ] P11-9, P18-1, P10.5-3, P11.6-1 closed by §3 D.
- [ ] P16-1 closed; P13-1's second chain built and selectable (the pick stays the owner's).
- [ ] P11.5-1 and P11.5-4 closed by §3 F.
- [ ] No xfail or skip without an open STATE.md id from §2; the lint rule enforces it.
- [ ] `adX.cmd` and `adX.command` rebuilt and checked (`tools/check_launcher.py`).
- [ ] Per-push CI and the full check green on Windows and macOS, tag `phase-21`; runs in
      STATE.md.
- [ ] STATE.md's open-issue lists hold only §2 items.

- [ ] **H (optional, not needed to close the phase):** each clone H1–H6 that's started either
      passes `flclone_matches_fl` on every factory preset or lists its misses in §9 with the numbers.

## 7. Order of work

0. **G, before anything else:** G1, G2, then G3 and G4 (check, pin, fetch, browser), then G6
   and G7. G5 goes alongside A.
0b. **H** (optional FL clones), once G's box is ticked. It runs alongside B–F and never
   blocks them.
1. **B2, then B1** (they move goldens; land them before the owner listens to 14–19).
2. **C4 and C3** (test stalls make every later CI run less trustworthy).
3. B3, B4, B5, C1, C2.
4. D1–D4.
5. E1, E2, F1, F2.
6. A1–A9 alongside, as CI time allows; A7's `continue-on-error` removal last.
7. F3: full check on both platforms, ledger, launcher.

## 8. Risks

- **B2 re-baselines many goldens.** A real sound regression could hide inside it. The
  band-level check is the guard; if any golden fails it, stop and find out why.
- **C4 may not reproduce.** Ten clean CI runs of the six-theme version with timing in place
  closes it as "not reproduced, instrumented"; the instrumentation stays so a recurrence
  dumps a stack.
- **B3 may need a format change.** A sample-anchored tempo event is an `.adx` v2 addition;
  older files must still parse (`crlf_parses_like_lf` and the golden projects).
- **F1 depends on Dexed's state format.** If it cannot be written reliably, render Dexed
  from SysEx sent over its MIDI input instead.
- **A is the biggest unknown**; it can run long without blocking B–F.

## 9. Corrections found building it

### G, 2026-12-04/05 (overnight run)

- **Account-gated downloads (owner, once):** Vital, Splice INSTRUMENT, Kilohearts
  Essentials, iZotope Ozone Imager 2 and Decent Sampler (an email gate, not an account).
  All five installed by the owner 2026-12-04; each installer's SHA-256 and Authenticode
  signer checked (Vital Audio, Distributed Creation, Kilohearts AB, Native Instruments;
  the Decent Sampler zip is unsigned). Every installed plugin scans through adX's sandbox:
  Vital (VST3 2983 params, CLAP 903), Splice INSTRUMENT (2657), Decent Sampler (2115),
  Ozone Imager 2 (4), kHs Trance Gate/Tape Stop/Chorus/Filter.
- **Swap: Spitfire LABS → Splice INSTRUMENT** (FLEX, FL Keys). Spitfire discontinued the
  LABS plugin on 2026-10-31; its presets moved to Splice INSTRUMENT (free Splice account).
- **Swap: Keyzone Classic dropped** (FL Keys). It is now free only to Bitsonic customers;
  INSTRUMENT's Soft Piano covers FL Keys.
- **Expectation corrected:** Xfer OTT, TDR Nova/Kotelnikov and Graillon download directly,
  no account. The Melda free bundle installs only through MPluginManager (an interactive
  app), so MAutoPitch is replaced by **Graillon 3 Free** for NewTone/Pitcher (direct zip,
  pitch correction; closer to NewTone's default than an auto-tuner bundle installer).
- **G1 built:** `engine/plugin/vst2/` - adX's own VST 2.4 ABI header (`Vst2Abi.h`,
  written from the ABI's layouts and numbers, not Steinberg's SDK) and `Vst2Module.cpp`:
  scan, instantiate, 32-bit process with a 64-bit path for double-only plugins and the
  VST 1 accumulating fallback, MIDI through effProcessEvents, parameters (0..1, like
  VST3's normalised), chunk state (or every parameter when the plugin has no chunks) in
  an `AXV2` blob through StateBlob, the editor in EditorWindow, audioMasterGetTime
  transport, editor gestures through BeginEdit/EndEdit. VST2 has no timed parameter
  events, so the block is cut at every parameter change: automation lands on its sample.
  Shell plugins (several in one DLL) are refused with a reason.
- **VST2 limitation:** per-note tuning (adX slides, pitch curves, the channel's pitch
  offset) has no VST2 equivalent and is dropped for VST2 instruments; CLAP and VST3 keep
  it. AllNotesOff sends a note-off for every held key, then CC 123 on all 16 channels.
- **Scanner:** a `.dll` is a candidate only if its PE export table has VSTPluginMain or
  `main` (`PeFile.cpp`, plain file reading), so a VST2 folder full of helper DLLs costs no
  scan processes. Search paths now include FL Studio's VST2 folders (`Program Files` and
  `(x86)`: `VstPlugins`, `Steinberg\VstPlugins`, `Common Files\VST2`), the `(x86)` VST3
  and CLAP folders, and `%LOCALAPPDATA%\adX\Plugins\{VST2,VST3,CLAP}`.
- **Real VST2 plugins:** Vital.dll (instrument, 903 params, editor) and Ozone Imager 2.dll
  (effect, 4 params) scan through the new module. `iZOzoneImager2.dll` beside them is
  iZotope's helper, not a plugin, and is correctly not a candidate.
- **G2 built:** `adx_plugin_host_x86` is its own small CMake project
  (`engine/plugin/host_x86/`) listing only the child's sources - the child never needed
  the engine, so nothing else has to compile for x86. `tools/build_host_x86.py` builds it
  with `vcvarsamd64_x86.bat`, reusing the 64-bit build's CLAP and VST3 SDK checkouts, and
  copies it beside every `adx_plugin_host.exe`. The host picks the child from the plugin
  file's PE machine field (`childFor`), at scan and at load, so the cache did not change;
  each bitness has its own shared child. `SharedAudio.h` now pins its layout with
  static_asserts that hold on both bitnesses.
- **G7 so far:** `test_vst2.cpp` - the fixture scans, `vst2_fixture_instrument` (A4 at
  440 Hz, identical at block 256 and 64), `vst2_state_roundtrip` (text round trip renders
  identically; a live instance's state into a fresh one gives the same values and the same
  bytes back), `vst2_automation_is_sample_accurate` (gain changes at samples 100 and 201
  land exactly there), `vst2_crash_is_isolated`, `vst2_fixture_x86` (the same synth in the
  32-bit child: within 1e-5 of the 64-bit one), the DLL filter and PE pick, and the folder
  list. The VST2 fixture first ignored deltaFrames and played every event at block start;
  the test caught it and the fixture now renders up to each event.
- **Swap: Punch BD and Drumatic 3 → Geonkick** (FL Kick, Drumaxx/Drumpad kicks). Punch
  BD is paid now; Drumatic 3 is no longer hosted anywhere official. Geonkick (GPL-3.0) is
  a free kick/percussion synth. Its Windows installer is a newer Inno Setup that
  innoextract 1.9 cannot read, so it is the one installer the owner runs by hand.
- **Swap: Fruity Granulizer → Argotlunar** (GPL-2.0, granular, VST2 x64 build from the
  studiorack mirror; the original site no longer serves Windows builds).
- **Dropped: the TX16Wx and Melda bundles.** TX16Wx downloads only through a JavaScript
  download manager, and the Melda bundle only through MPluginManager; neither can be
  pinned. Sitala (DirectWave/FPC drum pads) and Graillon (NewTone) cover their rows.
- **Ample Bass P Lite stays pending:** it needs a shop account (Best Service or Plugin
  Boutique), so it is on the owner's download list; its manifest entry is `pending`.
- **Real 32-bit checks:** juicysfplugin 3.0.0 x86 and Dragonfly Reverb win32 are the
  32-bit VST2 builds in the manifest. Both scan and play through `adx_plugin_host_x86`.
- **Manifest and fetch (G4):** 32 plugins in `tools/free_plugins_manifest.json`: 25 `url`
  (pinned SHA-256, unpacked from zip, MSI admin install, Inno via innoextract 1.9 or
  NSIS via 7-Zip; nothing runs an installer), 7 `manual` (the owner's account downloads;
  6 installed, Ample Bass P Lite pending). Two are rolling GitHub releases (Airwindows
  Consolidated, Shortcircuit XT nightly) whose file name changes: the script finds that
  day's asset by pattern and re-pins it, trusting TLS to GitHub for the new file.
  Airwindows' pinned 2026-11-28 file was gone by 2026-12-05, which is how this was found.
- **Pick bug found by the unit test:** a `*/thing.vst3` pattern also matched the binary
  inside the bundle (`Contents/x86_64-win/thing.vst3`), copying it over the bundle. Files
  inside an already-copied bundle are now skipped.
- **Browser (G4):** the Plugins panel has a search box and a "Stands in for" column, and
  lists "FL Studio stand-ins" first ("Sytrus → OctaSine"), then Instruments, then
  Effects. Search matches the name, the maker and every FL name the plugin stands in for.
- **New projects:** the first channel starts on Surge XT (3x Osc's stand-in, as FL's own
  new project opens on 3x Osc) when it is scanned, else on adX's built-in default, so
  tests and machines without it behave as before.
- **Default state = the plugin's init state.** The owner's rule is "the maker's factory
  preset closest to the FL default, chosen from its description". Every stand-in's init
  patch was the closest by description (`default_preset` in the manifest says which),
  so no preset files are shipped or loaded. Shortcircuit XT, Sitala and the vocoder have
  no sound until the user gives them a sample or a modulator (`sound_check: none`).
- **Missing-plugin dialog (A8's Windows half, built here):** on open, a plugin that is
  neither scanned nor at its saved path is listed (where it is used, the FL plugin it
  stands in for). Stand-ins get "Fetch it", which runs the fetch script for them and
  rescans. Non-modal, and the project is untouched: the reference and state blob stay.
- **VST3 host bug found by `stand_in_inventory`: TDR Nova crashed on its first block.**
  `HostProcessData::prepare(..., 0, ...)` leaves every bus's channel pointers null and
  adX set only bus 0; Nova reads its sidechain bus even while it is inactive. Extra input
  buses now get a zeroed buffer and extra outputs a sink. Nova's VST2 build ran fine,
  which is what pointed at the VST3 path. Phase 9's fixtures have one bus each, so they
  never saw it.
- **States that are not byte-stable by themselves:** Vital regenerates its "White Noise"
  wavetable samples at random on every load, and Kilohearts' state is a zip whose header
  holds the save time. adX passes both blobs through untouched; `stand_in_inventory`
  compares Vital's JSON without the `samples` fields and Kilohearts' zip by its members
  (`state_compare` in the manifest says why for each). Every other stand-in round-trips
  bit for bit.
- **G6:** the built-in packs moved under a collapsed "adX packs (frozen)" group at the end
  of the browser (Sounds and Presets inside it); the "Plugins arrive in Phase 9"
  placeholder went with them. `listening_pack.py`, `listen_gui.py` and
  `listening_session.py` moved to `tools/legacy/` (none had a CI job). The pack build
  scripts stay in `tools/packs/` for now: another session had uncommitted edits in six
  of them and in the pack tests, and moving them under it would have clobbered that
  work. `build/listening-all`'s junctions are deleted; their targets and the owner's
  `listening_notes.json` are kept. The withdrawn gates are closed in STATE.md, quoting §0.
- **CI:** the `freeplugins` tests skip themselves when the stand-ins are absent, so CI's
  `-m` expression did not need changing; `free_plugins_manifest_valid` and the browser,
  fetch and missing-plugin tests need no plugins and run in CI's normal pytest pass.


- 2026-12-05: Geonkick and Ample Bass P Lite installed by the owner; both now `installed` in the manifest. Geonkick passes the inventory. Ample Bass P Lite renders silence offline (peak 5e-9): it loads its .ascf library asynchronously after instantiation, so its sound check is off with that reason; state round-trip passes. TX16Wx and the Melda MFreeFXBundle still wait on the owner's download.

### B–F and A, 2026-12-06 (overnight run)

- **Dexed's state format (F1):** Dexed 1.1.0 keeps a voice as named parameters in its
  XML state. A 0.9-style `dexedState` carrying the cartridge as SysEx loads without an
  error and is ignored. `test_dx7_matches_dexed` writes the voice into Dexed's own default
  state instead, and fixes the two size fields in front of the XML (the VST3 wrapper's
  `AV3S` at offset 4 and JUCE's `VC2!` at offset 12).
- **The measured mode, and what still differs (F1):** dx7 gains a `measured` parameter
  carrying Dexed's corrections to msfa from a real DX7: envelope rates scaled to the
  sample rate, the hold on a segment whose level does not move (77-entry static table,
  checked against Dexed's binary), and the pitch-dependent detune curve. One feature at a
  time on INIT VOICE (two operators, a hold, a coarse ratio, detune, the pitch LFO) it
  matches Dexed within the plan's thresholds. The five full fixture voices still miss:
  Dexed's FM core sums detuned operators differently from msfa. That test is `xfail`
  against **P11.5-1, which stays open**.
- **Centroid measure:** Dexed's output carries a broadband floor near -40 dB that a
  magnitude-weighted spectral centroid reads as brightness. The comparison uses a
  power-weighted centroid.
- **No machine-readable firmware list (F2):** thefirmwarehub.com publishes no feed or
  index. The catalog is `tools/fm1_firmware_manifest.json`, pinned by hand, four link
  cards and no downloads; `tools/fetch_fm1_firmware_catalog.py` checks it and installs it
  into the firmware cache. An entry becomes installable only with a URL and its SHA-256.
- **fm1-emu not tried:** there is no pinned image to run, so the emulator check stays
  with the FM-1 hardware tests after this phase.
- **GPU perf tests with the monitors off:** when every physical monitor is off, Windows
  stops presenting even on the virtual display, and the frame drivers hung. They now fail
  fast with "display asleep". Rerun on the ASUS with the monitors on, or on the virtual
  monitor (`ADX_SCREEN=VDD`) while they are on.
- **Font lookup before the application exists:** Qt 6.11 aborts the process (0xC0000409)
  when `QFontDatabase.families()` runs before a `QGuiApplication`. A stylesheet test that
  ran first on a fresh xdist worker took the worker down. `pick_font` now skips the lookup
  without an application and does not cache that answer.
- **File-open on the Mac (A5):** Finder's `QFileOpenEvent` is handled in
  `AdxApplication.event`, not an app-wide event filter: a Python filter sees every event
  in the application and slowed the GUI tests badly.
- **Driver shutdown on POSIX:** `close()` checked the app with `kill(pid, 0)`, which a
  zombie passes, so each close on the Mac waited its full 30 s and the ten-launch
  `test_dock_layout_deterministic` ran past the watchdog. The driver now polls its own
  child, which also reaps it. Requests on a socket time out after 120 s.
- **MIDI device names (A8):** a route or binding whose `device=` matches no open input now
  listens to any input; the file keeps the name and the status bar says so on open. On a
  Mac, a channel on `system:gm.dls` warns that it plays GeneralUser GS.
- **Git Bash and native crashes:** a test process that crashes natively shows up in Git
  Bash as exit 127 with an empty log. PowerShell shows the real code.
