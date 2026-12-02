# Phase 20 — macOS on Apple Silicon · L

| | |
|---|---|
| **Status** | In progress (2026-12-01): first tranche written, Windows green; nothing compiled on a Mac yet |
| **Governs** | The `macos-arm64-*` presets and CI job; the POSIX/Darwin half of `engine/plugin/Bridge/Platform.cpp`; the Cocoa editor path in the sandbox child; real-time threads and denormals on arm64; the Mac paths, fonts and input conventions in `app/adx`; `adX.command`; the `.app`/`.dmg` build in `installer/` |
| **FINAL_PLAN refs** | §1 non-goals ("Not cross-platform on day one … macOS/Linux is later work, not a rewrite"), §8, §9, §7 Phase 9 |
| **Entry criteria** | [phase_19.md](phase_19.md) §8 complete. This phase doesn't depend on the final review, and the final review doesn't depend on it |
| **Next** | none planned |
| **Target** | Apple Silicon only (M1 and later), `arm64`. **Deployment target macOS 14.4.** No Intel, no universal binary |

---

## 1. Objective

adX on an Apple Silicon Mac should be the same program it is on Windows. That
means the same `.adx` files, the same packs, the same sandboxed plugins, and the
same agent-run test suite, all green on a Mac CI runner.

The Windows build stays the reference. Nothing in this phase changes the Windows
behaviour or the Windows golden hashes.

Why the target is narrow:

- **arm64 only.** Every Mac sold since 2023 is Apple Silicon. Dropping x86_64
  halves the CI matrix and removes the SSE branch from every Mac question.
- **macOS 14.4.** Every M1 can run it. It is the first release with
  `os_sync_wait_on_address` and its shared-memory flag, the futex the sandbox
  needs (§4.3). GitHub's `macos-14` and `macos-15` runners are M1 machines on 14.x
  or later.

---

## 2. What already ports and what doesn't

The engine kept FINAL_PLAN's promise: there is no Win32 outside a few
files. Audited 2026-11-27:

| Area | State on a Mac |
|---|---|
| Dependencies (RtAudio, RtMidi, miniaudio, FLAC/Ogg/Vorbis, RubberBand, WORLD, shine, tinysoundfont, msfa, CLAP, VST3 SDK, pybind11, Catch2) | All cross-platform. RtAudio has CoreAudio and RtMidi has CoreMIDI |
| `AdxWarnings.cmake` | Already has a clang branch, with `-ffp-contract=off` |
| `LibraryPaths`, `AudioFileLoader`, `FileIo.h`, `Sf2Parser` | Each has an `#else` branch that has never been compiled |
| `FileWatcher` | Polling fallback exists; FSEvents is an improvement, not a blocker |
| `WasapiExclusiveBackend` | Body guarded by `_WIN32`; must not be offered on a Mac |
| `rt/Denormal.h`, `graph/Crew.cpp` | **Silent no-op on arm64.** Denormals aren't flushed, and Crew doesn't copy the FP control word to workers (§4.5) |
| `RenderWorkers.cpp`, `Bridge/ChildMain.cpp` | MMCSS / `SetThreadPriority` only (§4.4) |
| `engine/plugin/CMakeLists.txt` | Links `ole32 user32` unconditionally: the first hard break |
| `Bridge/Platform.cpp` (555 lines), `Bridge/EditorWindow.cpp` | Pure Win32, no fallback (§4.3, §4.6) |
| `clap/ClapModule.cpp`, `vst3/Vst3Module.cpp` | Ask only for `CLAP_WINDOW_API_WIN32` / HWND; load as DLLs, not bundles |
| ONNX (`ADX_ENABLE_ONNX`, off by default) | URL pinned to `onnxruntime-win-x64` |
| `tools/fetch_qt.py` | Reads only `windows_x86/desktop` |
| `tools/test_plugins.toml` | Windows zips only |
| `app/adx` | Already guards `screens.py` and `fm1/recovery.py`; `LOCALAPPDATA` in `panels/browser/model.py` and `hardware/fm1/firmware.py`; fonts Segoe UI / Bahnschrift / Consolas / Cascadia; `panels/plugins/window.py` embeds by `QWindow.fromWinId` |
| Qt Quick | No custom shaders, so the Metal RHI needs nothing |
| Launcher, installer | `adX.cmd`; WiX `.msi` |

---

## 3. Order of work

Each step leaves the tree green on both platforms.

1. **Build** (§4.1). Presets, CMake guards, `fetch_qt.py`, ONNX URL. The engine,
   bindings and C++ tests build on the Mac runner with the sandbox stubbed out.
2. **Numerics** (§4.5). FPCR flush-to-zero, Crew's control-word copy, `yield`.
   Then golden comparison (§4.7). Get these right before anything audible, so the
   later steps are measured against correct numbers.
3. **Audio and MIDI** (§4.2, §4.4). CoreAudio through RtAudio, workgroups, CoreMIDI.
4. **Sandbox** (§4.3). `Platform.cpp`'s Darwin half, bundle loading, the scanner's
   Mac paths. Effects and instruments run with the generic editor.
5. **Editor windows** (§4.6). The Cocoa run loop in the child, floating editors.
6. **App** (§4.8). Paths, fonts, input, menus, `adX.command`.
7. **Packaging** (§4.9). `.app`, `.dmg`, ad-hoc signing, entitlements.
8. **CI** (§4.10) grows with each step. The full check comes last.

---

## 4. Design

### 4.1 Build

- **Presets.** `macos-arm64-base` (Ninja, AppleClang, `CMAKE_OSX_ARCHITECTURES=arm64`,
  `CMAKE_OSX_DEPLOYMENT_TARGET=14.4`), then `-debug`, `-relwithdebinfo`, `-release`,
  conditioned on `hostSystemName == Darwin`. These mirror the Windows set.
- **CMake guards.** `ole32 user32` and `avrt` go inside `if(WIN32)`. On `APPLE`, link
  `-framework CoreAudio -framework AudioToolbox -framework CoreMIDI
  -framework CoreFoundation -framework Cocoa` where each is used. `Cocoa` goes only
  into `adx_plugin_host` and is never in `adx_engine`, which stays free of Objective-C.
  `WasapiExclusiveBackend.cpp` and the ASIO files are left out of the source list
  instead of compiling to empty files.
- **Objective-C++.** Two new files only: `Bridge/EditorWindowMac.mm` and
  `Bridge/ChildRunLoopMac.mm`. `enable_language(OBJCXX)` only on `APPLE`.
- **Python extension.** scikit-build produces `adx_engine.cpython-312-darwin.so`.
  The host-binary lookup in `engine_bridge.py` stops assuming `.exe`, and so does
  `PluginHost`'s.
- **Qt SDK.** `fetch_qt.py` gets a `--platform` (default: the host). On a Mac it
  reads `mac_x64/desktop` and the `clang_64` archives. Despite the name, those are
  universal and contain arm64. `adx_quick` links the SDK's frameworks with an rpath
  pointing to `PySide6/Qt/lib`. dyld matches install names, so the plugin binds to
  the frameworks PySide6 already loaded, not a second copy. `test_bridge_contract`
  proves this on the Mac.
- **ONNX.** Pick `onnxruntime-osx-arm64-<ver>.tgz` on `APPLE`.
- **Warnings.** Expect `-Wconversion`/`-Wshadow` findings in code only MSVC has
  seen. Fix them; don't suppress them per platform. clang-tidy runs on the Mac
  database too. Its `NDEBUG`-only findings showed up once already (Phase 2), so it
  runs in Release as well.

### 4.2 Audio and MIDI

- **CoreAudio through RtAudio.** It's already a backend; on a Mac it's the only
  one. The device list, buffer size and sample-rate change paths are exercised
  against BlackHole on CI (§4.10). Aggregate devices show up as ordinary devices.
- **No exclusive mode.** WASAPI exclusive and ASIO don't exist here. Their
  preference rows are hidden, not greyed out. A project saved on Windows with
  `backend = wasapi-exclusive` opens on a Mac with one diagnostic and falls back to
  CoreAudio, like an unavailable device today.
- **Microphone permission.** macOS records silence, with no error, until the user
  grants access. adX checks `AVCaptureDevice authorizationStatus` (through a tiny
  helper in the bindings) before arming input. A denied or undetermined status
  becomes a visible message, never a silent take. When launched from
  `adX.command`, the request is attributed to Terminal. That's expected, and
  `docs/macos.md` says so.
- **MIDI.** RtMidi over CoreMIDI. Hot-plug comes from CoreMIDI's notifications and
  reaches the existing device-change path. Virtual ports work on a Mac
  (`openVirtualPort`), so the emulated keyboard of Phases 9 and 10.5 needs no
  loopMIDI here.
- **FM-1.** It's class-compliant USB MIDI and audio, so it works as an ordinary
  device. Firmware recovery stays Windows-only (it's guarded already). The OTA
  updater keeps writing only to the emulator, as on Windows.

### 4.3 The sandbox on Darwin

`Platform.h`'s interface doesn't change. Phase 9's protocol and watchdog are
untouched; only `Platform.cpp` gains a `__APPLE__` half.

| Piece | Windows | Darwin |
|---|---|---|
| `uniqueName` | `prefix-pid-counter` | The same, but **≤ 30 characters**. macOS caps `shm_open` names at 31 bytes (`PSHMNAMLEN`), leading `/` included. Names that are too long fail with `ENAMETOOLONG`, so a test covers the worst case |
| `SharedRegion` | `CreateFileMapping` / `MapViewOfFile` | `shm_open` + `ftruncate` + `mmap(MAP_SHARED)`. The creator `shm_unlink`s on close; the child maps by name, then the host unlinks once the child has opened |
| `Event` | Named auto-reset event + high-resolution waitable timer | A 32-bit word in its own small shared region. `set` = release-increment + `os_sync_wake_by_address_any(…, OS_SYNC_WAKE_BY_ADDRESS_SHARED)`. `wait` = `os_sync_wait_on_address_with_timeout(…, OS_SYNC_WAIT_ON_ADDRESS_SHARED, OS_CLOCK_MACH_ABSOLUTE_TIME, ns)`. Auto-reset is the waiter consuming the increment. It never allocates or locks, so the Phase 9 §4.3 audio-thread rules hold. Timeouts are µs-accurate both ways, which is better than Windows' `open()` side |
| `ChildProcess::spawn` | `CreateProcess`, `CREATE_NO_WINDOW` | `posix_spawn` with `posix_spawn_file_actions_adddup2` for stdin/stdout. `POSIX_SPAWN_CLOEXEC_DEFAULT` so no other host fd leaks into a plugin |
| `running` / `exitCode` / `waitExit` | Process handle | `waitpid(WNOHANG)`. `waitExit` uses a `kqueue` with `EVFILT_PROC NOTE_EXIT` for a bounded wait, with no sleep loop |
| `kill` | `TerminateProcess` | `SIGKILL`, then reap |
| `read` with timeout | Peek + poll | `poll()` on the pipe; EOF means the child exited |
| `claimStdio` | Takes the CRT handles | `dup` fds 0/1 for the protocol, then `dup2(2, 1)`, so a plugin that `printf`s writes to stderr. `SIGPIPE` ignored in both processes |
| Orphaned child | Job object | No `PR_SET_PDEATHSIG` on a Mac. The child already exits on stdin EOF. It also adds a `kqueue` `EVFILT_PROC` watch on its parent pid, for a host that dies without closing the pipe |
| `Library` | `LoadLibraryW` | `.clap` and `.vst3` are **bundle directories**. Resolve `Contents/MacOS/<exe>` via `CFBundle`, `dlopen(RTLD_NOW \| RTLD_LOCAL)`, `dlsym`. VST3 on a Mac calls **`bundleEntry(CFBundleRef)` / `bundleExit()`**, not `InitDll`/`ExitDll`. CLAP's `clap_entry->init` gets the bundle path |
| `fileStamp` | Already recurses into a `.vst3` directory | The same, and now `.clap` too, since it's also a bundle here |
| `thisModuleDirectory` | `GetModuleFileName` | `dladdr` on a local symbol |
| `nowMicros` | QPC | `clock_gettime_nsec_np(CLOCK_UPTIME_RAW) / 1000` |

**Scanner paths** (`Scanner.cpp`): `/Library/Audio/Plug-Ins/VST3`,
`~/Library/Audio/Plug-Ins/VST3`, `/Library/Audio/Plug-Ins/CLAP`,
`~/Library/Audio/Plug-Ins/CLAP`, plus the user's extra folders. The scan stays out
of process (Phase 9 §4.2). Audio Units aren't scanned (§7).

**Quarantine and signatures.** A plugin downloaded through a browser carries
`com.apple.quarantine`, and Gatekeeper may refuse to `dlopen` it. The scanner
reports that as its own diagnostic ("blocked by macOS: open it once in Finder or
clear quarantine"), not as a generic load failure. It never strips the attribute
by itself.

### 4.4 Real-time threads

- **Audio callback.** CoreAudio's IOProc thread is already real-time and already
  in the device's workgroup. When adX renders inside the callback, there's nothing
  to do.
- **Parallel render workers** (`RenderWorkers.cpp`, the Phase 10 parallel
  scheduler). On Windows these join MMCSS "Pro Audio". On a Mac each one
  1. sets a **time-constraint policy** (`thread_policy_set`,
     `THREAD_TIME_CONSTRAINT_POLICY`, period = block duration, computation ≈ ½ of
     it, constraint = the period, preemptible), and
  2. **joins the device's audio workgroup** (`kAudioDevicePropertyIOThreadOSWorkgroup`,
     then `os_workgroup_join`). It leaves and rejoins when the device changes.

  This is the step that matters on Apple Silicon. A real-time thread outside the
  workgroup can be put on an efficiency core, and the symptom is the "random
  stutter under load" that Phase 10's CPU numbers would never show on Windows.
- **Sandbox child's audio thread** (`ChildMain.cpp`, `SetThreadPriority` today):
  time-constraint policy first. Joining the host's workgroup across processes
  (`os_workgroup_copy_port` → Mach port → `os_workgroup_create_with_port`) needs a
  Mach port sent to the child. Build it only if `sandbox_late_blocks_mac` (§5)
  shows late blocks that the policy alone doesn't fix. §9 tracks it.
- **Offline render** threads keep default QoS (`QOS_CLASS_USER_INITIATED`). They
  have no deadline.

### 4.5 Numerics on arm64

- **Flush denormals.** `rt::ScopedFlushDenormals` gets an `__aarch64__` branch that
  reads FPCR (`__builtin_aarch64_get_fpcr64` / `mrs`), sets **FZ (bit 24)** and
  restores the old value on exit. AArch64 FZ flushes inputs and outputs, which is
  the same effect as FTZ+DAZ together. Today the arm64 build silently
  skips this. A reverb tail decaying into denormals then costs 10–100× CPU, and the
  hashes depend on whether a denormal survived.
- **Crew.** `Crew.cpp` copies MXCSR to its workers. It gets the FPCR equivalent, and
  `_mm_pause` becomes `__builtin_arm_yield()`. A test asserts a worker sees the same
  FPCR as the thread that started it.
- **FMA.** `-ffp-contract=off` is already in the clang branch. A test compiles one
  `a*b+c` translation unit and checks the object for `fmadd`. This is the clang
  counterpart of Phase 0's `/fp:precise` check, so a toolchain file can't
  quietly turn contraction back on.
- **NEON.** None in this phase. Every SIMD path stays scalar or autovectorised on
  arm64. Optimising for NEON is separate work, done only if §5's CPU budget fails.

### 4.6 Plugin editor windows

On Windows the child creates the editor and adX reparents it by HWND (Phase 9
§4.6). **macOS has no cross-process reparenting.** An `NSView` can't be put
into another process's window through any public API. So:

- The child becomes a faceless Cocoa app: `NSApplication` with
  `NSApplicationActivationPolicyAccessory`, so it gets no Dock icon and no menu bar.
  Its **main thread runs the Cocoa run loop**, as plugin GUIs require. The protocol
  reader moves to a background thread and posts GUI work to the main queue. That's
  also where CLAP's `request_callback` / `on_main_thread` lands. The audio thread
  is unchanged.
- **Editors are floating windows owned by the child.** It's an `NSPanel` holding the
  plugin's view, from `CLAP_WINDOW_API_COCOA` or VST3 `kPlatformTypeNSView`, sized
  from the plugin's request and resizable when the plugin allows it.
- **Staying with adX.** adX sends `hostActivated(bool)` over the protocol when its
  app activates or deactivates. While adX is active, the panel sits at floating
  level; otherwise at normal level. That way an editor never floats over another
  app. Closing the panel tells the host, and the Python side updates the same
  "editor open" state the embedded window drives on Windows.
- **Python side.** `panels/plugins/window.py` takes a `native_editor_mode` from the
  bridge, `embedded` (Windows) or `floating` (Mac). In floating mode, "Open editor"
  sends the request and shows no host window. The generic editor is still always
  available (Phase 6 §4.4).
- The interface stays the same, so a future AU path or a Windows floating mode
  could reuse it.

### 4.7 Golden hashes across platforms

The golden corpus hashes raw float bytes. **Mac renders won't match the
Windows hashes**, even with contraction off. Apple's libm and the MS UCRT return
different last bits for `sin`, `exp`, `pow` and `tanh`, and any difference propagates
through feedback paths. These are two different, correct answers, not a bug.

- `tests/golden/hashes.txt` stays the **Windows** set, unchanged.
- A new `tests/golden/hashes-macos-arm64.txt` is blessed once on the Mac runner,
  from the same commit, under the same `ADX_UPDATE_GOLDEN=1` rule. The golden
  loader picks the file for the platform. Every within-platform invariant holds
  bit-exactly on a Mac: Debug = RelWithDebInfo = Release, offline = realtime, block
  sizes 64/256/1024 identical, freeze identical.
- **Cross-platform check** (`golden_cross_platform`). For every golden entry,
  Windows CI writes 31 third-octave band levels and the peak/RMS to an artifact
  `golden_bands.txt` (committed, next to the hashes). The Mac job renders and
  asserts each band is within **0.05 dB** and the true-peak within 0.1 dB. A real
  porting bug (a wrong branch, a missing denormal flush, an uninitialised
  read) moves bands by whole dBs. Libm noise doesn't.
- A `.adx` saved on one platform reopens byte-identical on the other
  (`adx_roundtrip_cross_platform`). Line endings stay LF. Paths are **not**
  portable today; §4.11 fixes that.

### 4.8 The app

- **Paths.** `LOCALAPPDATA` lookups go through one helper in `app/adx/paths.py`, built on
  `QStandardPaths`. Data goes to `~/Library/Application Support/adX`, caches to
  `~/Library/Caches/adX`, the default project folder to `~/Music/adX`. Windows
  paths don't change. A lint rule bans new `LOCALAPPDATA`/`APPDATA` reads outside
  the helper.
- **Fonts.** Theme font stacks gain the Mac names, appended so Windows picks first
  as before: `"SF Pro Text"` / `".AppleSystemUIFont"` for UI, `"SF Mono"` / `"Menlo"`
  for mono. Bahnschrift has no Mac equivalent, so the heading stack falls back to
  `"SF Pro Display"`. `test_theme_fonts_resolve` asserts every stack resolves to an
  installed family on each platform.
- **Shortcuts.** Qt already maps `Ctrl+` to ⌘ and `Meta+` to the Control key. The
  action registry keeps one spelling. The Shortcuts page (Phase 11.6) shows
  ⌘⌥⇧⌃ glyphs on a Mac.
  - `Del` actions also accept Backspace, because the Mac "delete" key is Backspace.
  - The F5–F9 panel keys stay. `docs/macos.md` says that laptop keyboards need fn,
    or "Use F1, F2 as standard function keys".
  - Ctrl+click must reach every context menu. Qt delivers it as a right-click;
    `test_ctrl_click_context_menus` drives each one.
- **Trackpad.**
  - Two-finger scroll arrives as `pixelDelta` and pinch as `QNativeGestureEvent`.
    The piano roll, playlist and waveform views take both. Zoom-to-cursor already
    exists, so pinch is one more source.
  - The three `MiddleButton` drags (pan) also respond to Space+drag or ⌥+drag,
    because a trackpad has no middle button.
- **Menus.** Preferences, About and Quit get `QAction.MenuRole`s, so they show up
  under the adX application menu. Open Recent and the Window menu work as on
  Windows.
- **File association and drop.** Opening a `.adx` from Finder arrives as
  `QFileOpenEvent`. `application.py` handles it the same way as a command-line path.
- **`screens.py`.** `ADX_SCREEN`/`ADX_BEHIND` are test-only window placement. On a
  Mac they position by `QScreen` geometry and don't use the foreground-window
  trick. The Mac runner has one screen, so this only has to not fail.
- **Control channel screenshots** (`control/server.py`) use `QWidget.grab()` on a Mac
  instead of `QScreen.grabWindow`. That avoids the Screen Recording permission
  prompt, which a headless runner can't answer.
- **Launcher.** `adX.command` in the repo root, the double-clickable Finder
  counterpart of `adX.cmd`. It runs `python3.12 -m adx gui "$@"`, with the same "not
  built yet" message and the same build command. `tools/check_launcher.py` learns
  to check it on a Mac. Every phase-end launcher check stays on both.

### 4.9 Packaging

- `installer/build_app.sh` stages `adX.app`:
  - `Contents/MacOS/adX`, a small launcher.
  - `Contents/Resources/python`, a `python-build-standalone` 3.12 `aarch64-apple-darwin`
    build, the Mac counterpart of embeddable Python.
  - `site-packages` with `adx`, `adx_engine*.so`, `adx_quick`, PySide6.
  - `adx_plugin_host`, the packs, examples and licences.
- **Info.plist**:
  - `LSMinimumSystemVersion 14.4`
  - `NSMicrophoneUsageDescription`
  - `CFBundleDocumentTypes` + an exported UTI for `.adx` (and `.adxpreset`,
    `.adxrack`)
  - `NSHighResolutionCapable`
- **Signing.**
  - The build always signs **ad-hoc**, from the inside out. That's enough to
    run locally, since arm64 requires every binary to carry a signature.
  - The hardened runtime is on.
  - `adx_plugin_host` gets `com.apple.security.cs.disable-library-validation`.
    Without it, the host can't load third-party plugins signed by other teams.
  - The app gets `com.apple.security.device.audio-input`.
  - `adx_plugin_host` alone gets `com.apple.security.cs.allow-unsigned-executable-memory`,
    because some plugins JIT.
  - Each entitlement and the reason for it is listed in `installer/entitlements/README.md`.
- `installer/build_dmg.sh`: `hdiutil create` with an Applications symlink.
- **Developer ID + notarisation**: `notarize.sh` is written and dry-run checked
  (`notarytool --help`, arguments assembled). Running it for real needs an Apple
  Developer account, so it's out of scope (§7).
- `test_installer_macos` checks the bundle:
  - it launches from a copy outside the repo;
  - `codesign --verify --deep --strict` passes;
  - the entitlements are what the README lists;
  - nothing in the bundle links to a path outside it (`otool -L` on every Mach-O).

### 4.10 CI

- **`ci.yml`**: a `macos` job on `macos-14` (M1) that runs configure, build, ctest
  and pytest for Debug and Release. RelWithDebInfo joins in the full check. Plus
  `tools/lint.py`, and clang-tidy on Release. It caches `.deps` and `.qt/dl` like
  the Windows job.
- **BlackHole 2ch** (`brew install blackhole-2ch`) gives the runner a CoreAudio
  device, the counterpart of Windows CI's virtual cable. The realtime tests, the
  capture and glitch detector, and the latency loopback run against it.
- **`full-check.yml`**:
  - `macos-three-builds`
  - `macos-scenarios`: the Phase 10.5 scenarios, the GUI launched through
    `adX.command` on the runner's logged-in session, with plugins from
    `test_plugins.toml`'s Mac entries
  - `macos-installer`
  - `golden-cross-platform`, which needs the Windows job's `golden_bands.txt`
- **Test plugins.** `test_plugins.toml` gains a `[mac]` URL per plugin: Dexed,
  Airwindows Consolidated and Surge XT all publish macOS builds. `.dmg`s are
  mounted with `hdiutil attach -nobrowse`, and the bundles are copied to a temp
  plugin folder. Nothing goes into `~/Library` on the runner.
- Every test that is Windows-only by nature (WASAPI exclusive, ASIO, MMCSS,
  FM-1 recovery, the WiX installer) gets marked `windows_only` / `[windows]`, and a
  lint asserts it **skips with a reason** rather than vanishing. Mac-only tests are
  marked `macos_only`.

### 4.11 Moving a project between machines

Goal: a project made on the PC opens on the Mac and sounds the same, as long as
the samples, voicebank and plugins it uses are on the Mac too. A Windows-made
project hits these problems today (audited 2026-11-27):

- **Absolute Windows paths.** A dropped sample is stored as the path it was
  dropped from (`add_audio_item`, `add_zone`, `add_sampler_channel`), for example
  `D:\Samples\kick.wav`. Plugin slots store `path="D:\\…\\x.clap"`
  (`wanna_cry_human.adx` has four). `VOICEBANK` and `FROZEN` are the same. On
  POSIX `\` isn't a separator, so `resolveSamplePath` treats the whole string as
  one filename, and even the `samples/<filename>` fallback misses.
- **What already works.** Collect-and-save (`render/Bundle.cpp`) writes
  `samples/<name>`, which is portable.

Changes:

1. **Foreign path parsing** (`format/audio/PortablePath`). Every path read from a
   project, rack or preset goes through one function:
   - `\` becomes `/`;
   - `X:/…` and `//server/…` count as *foreign-absolute* on POSIX;
   - `/…` counts as foreign-absolute on Windows.

   A foreign-absolute path is never opened as written. It goes straight to the
   filename fallbacks: `samples/`, `SAMPLE_PATHS`, the library folders, then the
   project folder itself. `resolveSamplePath`, `Voicebank` and `FROZEN` all use it.
2. **Write portable paths.** When a sample is added from inside the project's
   folder, it's stored relative with `/`. From outside, it's stored absolute, as
   today, but always with `/` on both platforms. Existing files are rewritten
   only when they're next saved, never on open.
3. **Plugins.** The id is the identity (already true). A foreign `PLUGIN_PATH`
   isn't rescanned, because it can't exist here. A plugin that isn't found by id
   gives its own diagnostic, "not installed on this Mac", listed in the
   missing-items dialog, and the slot passes audio through and keeps its state.
   The next save writes this machine's path only if the plugin was found here.
   Otherwise the old path stays, so returning to the PC keeps working.
4. **`system:gm.dls`** on a Mac falls back to GeneralUser GS, as the format says,
   and shows a warning that the channel will sound different from the PC.
5. **Missing-items report.** On open, one dialog lists every unresolved sample,
   voicebank, plugin and `lib://` library, each with "locate…" (which also fixes
   other missing files in the same folder) and "search folder…".
6. **MIDI.** `device=` names that don't match fall back to "any input" with a
   diagnostic. The route is kept as written.
7. `docs/macos.md` explains moving a project: use collect-and-save, install the
   same plugins in VST3 or CLAP, copy the voicebank and sound library.

---

## 5. Tests

Everything existing runs on the Mac job except the `windows_only` set. New:

| Test | Asserts |
|---|---|
| `shm_name_length` | the longest `uniqueName` the sandbox can produce is ≤ 30 bytes, and `SharedRegion::create` succeeds with it |
| `event_cross_process` | host `set` → child `wait` and back, 100k round trips; zero lost wakes; a timed wait with nothing set returns false within timeout + 200 µs |
| `event_wait_no_alloc` | `Event::set`/`wait` under the allocator hook: zero allocations, zero locks |
| `child_dies_with_host` | SIGKILL the host stand-in; the child exits within 1 s (stdin EOF **and** the parent-pid kqueue, each tested alone) |
| `child_fd_hygiene` | the child has only fds 0, 1, 2 and the protocol's own open |
| `bundle_load_clap_vst3` | the test plugin built as `.clap` and `.vst3` bundles loads, `bundleEntry`/`bundleExit` are called exactly once each |
| `scanner_quarantined_plugin` | a bundle with `com.apple.quarantine` set either loads or gives the specific diagnostic, never the generic one, and the attribute is left untouched |
| `sandbox_crash_hang_late_mac` | Phase 9's crash, hang, late and NaN containment cases on Darwin |
| `sandbox_late_blocks_mac` | 8 plugin instances for 10 minutes, with the machine loaded by a parallel offline render: late blocks ≤ the Windows figure from Phase 9 |
| `editor_floating_lifecycle` | open, resize, close and reopen an editor; it follows `hostActivated`; closing it updates the panel state; a crash while it's open closes it cleanly |
| `denormal_flush_arm64` | inside `ScopedFlushDenormals`, `1e-39f * 0.5f == 0`; outside, FPCR is restored |
| `crew_fpcr_propagates` | every Crew worker reads the starter's FPCR |
| `no_fma_contraction` | the probe object contains no `fmadd`/`fmsub` |
| `workgroup_join` | render workers report membership in the device workgroup; after a device switch, the new one's |
| `rt_policy_set` | workers and the child's audio thread run with the time-constraint policy |
| `golden_macos` | the `hashes-macos-arm64.txt` set, identical in all three Mac configurations |
| `golden_cross_platform` | every golden entry's bands within 0.05 dB and true-peak within 0.1 dB of Windows |
| `adx_roundtrip_cross_platform` | a project written on each platform reopens byte-identical on the other |
| `portable_path_parse` | `D:\a\b.wav`, `D:/a/b.wav`, `\\srv\s\b.wav`, `/Users/x/b.wav`, `samples/b.wav` and `lib://core/b.wav` each classify correctly on both platforms |
| `windows_project_on_mac` | a fixture made on Windows (absolute `D:\…` samples copied into `samples/`, a Windows `PLUGIN_PATH`, a `VOICEBANK`) opens on the Mac with zero missing samples, the plugin found by id, and its render within `golden_cross_platform`'s tolerance of the Windows render |
| `missing_plugin_keeps_state` | a plugin missing on this machine passes audio, keeps `STATE`, and saving writes the slot back byte-identical |
| `foreign_plugin_path_not_rescanned` | a foreign `PLUGIN_PATH` causes no scan attempt |
| `gm_dls_fallback_warning` | `system:gm.dls` on a Mac uses GeneralUser GS with one warning |
| `new_paths_portable` | samples added from inside the project folder are written relative with `/`; from outside, absolute with `/` |
| `mic_permission_denied` | with access denied (mocked), arming input shows the message and records nothing |
| `wasapi_project_on_mac` | a project naming `wasapi-exclusive` opens with one diagnostic on CoreAudio |
| `theme_fonts_resolve` | every font stack resolves to an installed family |
| `ctrl_click_context_menus` | every context menu opens on Ctrl+click |
| `trackpad_pan_zoom` | `pixelDelta` scroll and pinch gestures pan and zoom the piano roll, playlist and waveform; ⌥+drag pans |
| `file_open_event` | a `QFileOpenEvent` for a `.adx` opens it as the command line would |
| `paths_helper_only` | the lint: no `LOCALAPPDATA`/`APPDATA` outside `app/adx/paths.py` |
| `windows_only_skips` | the lint: every `windows_only` test skips on a Mac with a reason |
| `test_installer_macos` | §4.9 |
| `mac_cpu_budget` | the Phase 10 benchmark project on the M1 runner: audio-thread CPU and worst block within the Windows targets |

---

## 6. Definition of done

- [ ] `macos-arm64-{debug,relwithdebinfo,release}` build with `-Werror`; clang-tidy clean on Release.
- [ ] Every existing C++ and Python test passes on the Mac job, except the `windows_only` set, which skips with reasons.
- [ ] Every §5 test passes on the Mac job; the Windows job is unchanged and green.
- [ ] `hashes-macos-arm64.txt` blessed and identical in all three Mac configurations; `golden_cross_platform` green.
- [ ] The Phase 10.5 scenarios, the real-plugin ones included, green on `macos-scenarios`.
- [ ] `adX.app` and `adX.dmg` build, ad-hoc signed; `test_installer_macos` green.
- [ ] `adX.command` opens the app on the Mac runner; `tools/check_launcher.py` green on both platforms.
- [ ] `docs/macos.md`: building, permissions, plugin folders, quarantine, floating editors, function keys, what isn't supported.
- [ ] Per-push CI and the full check green on both platforms; the runs recorded in STATE.md.
- [ ] On a real Apple Silicon Mac, adX plays, records from the built-in microphone after granting access, and hosts Surge XT with its editor floating, 30 minutes with zero xruns. (hardware half)
- [ ] The app feels native enough on a trackpad and Mac keyboard: shortcuts, pinch, scroll, Ctrl+click. (judgement)

The emulated half of the hardware box is BlackHole plus the scenario job. If it
passes, the box becomes `[~]`, the phase can be marked Done (hardware deferred),
and the hardware half joins the STATE.md final-review list (FINAL_PLAN §9).

---

## 7. Out of scope (and who owns it)

- **Intel Macs and universal binaries.** Decided 2026-11-27: Apple Silicon only.
- **macOS before 14.4.** The `Event` design depends on `os_sync`. §9 has the
  fallback, if that's ever wanted.
- **Developer ID signing and notarisation.** These need a paid Apple Developer
  account. `notarize.sh` is ready. Until it runs, a downloaded `.dmg` needs
  right-click → Open the first time. `docs/macos.md` explains this.
- **Audio Unit hosting.** Most plugins also ship VST3 or CLAP. AU would be a
  third format host behind the same sandbox, and gets its own plan if wanted.
- **NEON optimisation.** Only if `mac_cpu_budget` fails.
- **Linux.** This phase makes it cheaper (the POSIX half of `Platform.cpp`
  is most of it; `os_sync` becomes `futex`), but it isn't built here.
- **Mac App Store.** The sandbox entitlement forbids loading arbitrary plugins.

---

## 8. Handoff

STATE.md gets:

- the Mac CI run ids;
- the BlackHole emulated-half evidence;
- the real-Mac hardware half, added to the final-review list;
- whether the cross-process workgroup join (§4.4) was needed.

---

## 9. Risks

| Risk | Mitigation |
|---|---|
| Plugin threads in the child land on efficiency cores and arrive late | time-constraint policy now; cross-process workgroup join (§4.4) if `sandbox_late_blocks_mac` shows it is needed |
| Some plugins misbehave as floating windows (focus, keyboard input going to adX) | the child panel becomes key window on click and forwards nothing to adX; the generic editor is always there |
| `os_sync` is too new for some users | if 14.4 is ever too high: Mach semaphores, created by the host and handed to the child with `task_set_special_port`/bootstrap. That's more code, but it works back to macOS 11. Behind the same `Event` interface |
| The libm difference is bigger than 0.05 dB on some feedback-heavy patch | look at that entry before loosening anything. A real difference that large usually means a port bug. If it's genuinely libm, the tolerance becomes per entry, with a reason recorded next to it |
| Qt's frameworks loaded twice (SDK and PySide6) | the rpath and install-name rule in §4.1; `test_bridge_contract` fails loudly if two `QtCore` images are mapped |
| GitHub's Mac runners are slower and cost more minutes | Debug + Release per push, all three configurations only in the full check |
| BlackHole on a runner needs a `coreaudiod` restart | the install step restarts it and waits for the device to show up before tests start |
| Gatekeeper quarantines the dev build copied to another Mac | ad-hoc signed bundles still need right-click → Open once; documented |

---

## 10. Evidence and progress

**Tranche 1 (2026-12-01, local, uncommitted).** Written; verified on Windows only. No Mac
compiler has seen any of it: the `macos-arm64` CI job is the first one that will.

| Step | Done in this tranche | Left |
|---|---|---|
| 1 Build | `macos-arm64-*` presets; Win32 libs behind `if(WIN32)`; OBJCXX on APPLE; VST3 `module_mac.mm` on APPLE; ONNX osx-arm64 archive; `fetch_qt.py --platform` (Mac URL and archive names checked against download.qt.io); `adx_quick` rpath; `.dylib`/no-`.exe` lookups; `core::fromChars` for libc++ | `-Werror` findings only clang-on-Mac shows; the WASAPI file still compiles (to nothing) on a Mac |
| 2 Numerics | FPCR.FZ in `ScopedFlushDenormals`; Crew copies FPCR; `yield` | `no_fma_contraction`; per-platform goldens |
| 3 Audio/MIDI | time-constraint policy for render helpers (`rt/RealtimeThread`) | workgroup join; mic permission; hide WASAPI/ASIO rows |
| 4 Sandbox | `PlatformDarwin.cpp`: shm regions, `os_sync` events, posix_spawn, kqueue exit and parent-death, CFBundle+dlopen; child ported; Mac scanner folders, `.clap` bundles; per-user data in `format::appDataDirectory()` | quarantine diagnostic; every §5 sandbox test |
| 5 Editors | modules ask for Cocoa/NSView; `EditorWindowNone.cpp` (generic editor) | `EditorWindowMac.mm`, child run loop, `hostActivated` |
| 6 App | `app/adx/paths.py` + `paths_helper_only` lint; Mac font equivalents; `adX.command`; driver and `check_launcher.py` launch it | shortcuts, trackpad, menu roles, `QFileOpenEvent`, grab() screenshots |
| 7 Packaging | - | all |
| 8 CI | `macos-arm64` job (Debug, Release; continue-on-error during bring-up) | full-check jobs, BlackHole |
| 4.11 | `PortablePath` (foreign-absolute paths go to the filename fallbacks); voicebank paths; dropped files stored through `storedPath`, UTF-8 safe | plugin-path rescan rule, missing-items dialog, GM fallback warning, MIDI device fallback |

Tests added, green on Windows: `denormal_flush_arm64`, `crew_fpcr_propagates`,
`rt_policy_set`, `charconv_floating_parse`, `portable_path_parse`,
`foreign_sample_path_found_by_name`, `new_paths_portable`, `test_paths_helper_only`,
`test_theme_fonts_resolve` (skips on Windows offscreen; runs on a Mac). Windows Release
`adx_tests`: 672 cases, 667 passed, 5 skipped.

## 11. Corrections made while executing this plan

1. **CI runs on `macos-15`, not `macos-14`.** Xcode 15's libc++ has `std::jthread` only
   behind `-fexperimental-library`, and the Voice render cache uses it. Same M1 hardware.
2. **libc++ has no floating `std::from_chars` before LLVM 20.** Every engine parse goes
   through `core::fromChars` (`engine/core/Charconv.h`): `std::from_chars` where it
   exists, otherwise a C-locale `strtod_l` held to `from_chars`' rules
   (`charconv_floating_parse`).
3. **Goldens may not need a Mac file.** §4.7 assumed libm's last bits would differ, but
   `lint.py dsp-math` already bans library transcendentals in DSP code (everything calls
   `engine/dsp/Math.h`). The first Mac run decides; `hashes-macos-arm64.txt` is made only
   if Windows' own hashes don't hold.
4. **`waitAny` polls on a Mac.** `os_sync` waits on one address, so the child's audio loop,
   with more than one plugin, checks each word, spins 20 µs, then polls every 100 µs.
   One handle is a true `os_sync` wait. `sandbox_late_blocks_mac` will show whether the
   polling costs late blocks; if it does, a per-child doorbell word replaces it.
5. **`Platform.cpp` is now two files**, `PlatformWin32.cpp` and `PlatformDarwin.cpp`, picked
   by CMake, instead of one with an `__APPLE__` half.
