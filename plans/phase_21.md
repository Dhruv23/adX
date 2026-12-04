# Phase 21 — Close the code debt · XL

| | |
|---|---|
| **Status** | Planned 2026-12-03 |
| **Governs** | Every open issue in STATE.md that a change to code, tests, assets or CI can close. Touches the engine (render, scheduler, recorder, `dx7` capture path), the app (session grid, browser, docks, shortcuts, theming), the sound library (Iowa MIS rows, Raw Kick, two kit chains), the test harness and CI |
| **FINAL_PLAN refs** | §7 Final review (this phase runs just before it), §9 (hardware halves stay deferred; agent-run checks) |
| **Entry criteria** | Phases 0–13, 11.5, 11.6 and 20.5 Done or built; Phases 14–19 committed (ebc139f). Phase 20 does not have to be Done: workstream A finishes it |
| **Hardware** | None. Every box here is agent-run. Anything that needs a device or the owner's ears is listed in §2 and stays out |

---

## 1. Objective

After this phase the only open items in STATE.md are:

1. **Hardware halves** in the Final review list (P8-1, P9-1, P9-4, P11, P11.5,
   P20.5-2, and Phase 20's real-Mac box), plus the FM-1 device facts only a device can
   give (P11.5-3, P11.5-5, P11.5-6's FX naming).
2. **The owner's listening gates** for Phases 14–19, and the picks that ride on them
   (P13-1, P12-2, P15-1, P16-2).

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
| P14-1 … P19-2, P12-2, P15-1, P16-2 | listening gates and picks | the owner |
| P13-1 | the owner picks between two chains **this phase builds** (§3 E2) | the owner's Phase 13 re-listen |

## 3. Deliverables, by workstream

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

## 7. Order of work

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

_To be filled in by the agent that runs this phase._
