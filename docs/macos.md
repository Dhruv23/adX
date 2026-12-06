# adX on macOS

adX runs on Apple Silicon Macs with macOS 14.4 or later. Intel Macs, universal binaries
and older systems aren't supported (the plugin sandbox's events are built on `os_sync`,
which arrived in 14.4).

## Building

You need Xcode's command line tools, CMake, Ninja and Python 3.12.

```sh
brew install cmake ninja python@3.12
python3.12 tools/fetch_qt.py                 # the Qt SDK for adX's Quick plugin
cmake --preset macos-arm64-release
cmake --build --preset macos-arm64-release
python3.12 -m pip install -e '.[dev]'
```

Then double-click `adX.command` in the repo root, or run `python3.12 -m adx gui`. If the
engine isn't built yet, the launcher says so and prints the build command.

Debug and RelWithDebInfo presets exist too (`macos-arm64-debug`,
`macos-arm64-relwithdebinfo`). Tests run the same way as on Windows: `ctest --preset
macos-arm64-release` and `python3.12 -m pytest`.

## Where things live

| What | Folder |
|---|---|
| Settings, plugin cache, packs | `~/Library/Application Support/adX` |
| Caches (waveforms, firmware catalog) | `~/Library/Caches/adX` |
| New projects | `~/Music/adX` |

## Permissions

- **Microphone.** The first time adX opens an input (recording, the vocal tools) macOS
  asks for microphone access. If you said no, adX shows the input as denied rather than
  recording silence. Turn it back on in System Settings → Privacy & Security →
  Microphone.
- **Screen recording isn't needed.** The agent control channel's screenshots use Qt's
  own `grab()`, so no Screen Recording prompt appears.

## Audio and MIDI

CoreAudio devices, aggregate devices included, appear in Preferences → Audio like any
other device. The WASAPI "Low latency" row and ASIO are Windows-only and are hidden on a
Mac. CoreMIDI inputs appear in Preferences → MIDI. If a project's MIDI device isn't
connected, adX falls back to the first available input and says so in the status bar.

## Plugins

adX scans the standard folders:

- `/Library/Audio/Plug-Ins/VST3` and `~/Library/Audio/Plug-Ins/VST3`
- `/Library/Audio/Plug-Ins/CLAP` and `~/Library/Audio/Plug-Ins/CLAP`

Audio Units aren't hosted. Almost every AU plugin also ships VST3 or CLAP; use that.

**Quarantine.** A plugin downloaded with a browser carries the `com.apple.quarantine`
attribute, and Gatekeeper may refuse to load it. adX tells you that's the reason (instead
of a generic load failure) and never removes the attribute itself. If you trust the
plugin, clear it:

```sh
xattr -dr com.apple.quarantine ~/Library/Audio/Plug-Ins/VST3/Some.vst3
```

then rescan from the plugin browser.

**Editors float.** macOS can't put one process's view inside another's window, and
plugins run in adX's sandbox process. So a plugin's own editor opens as a floating
panel that stays above adX while adX is in front and drops back when you switch apps.
Closing the panel is the same as closing the editor. The generic editor (adX's own
sliders) is always available too.

**Moving projects from Windows.** A project saved on Windows keeps its plugin
references and state. On open, adX looks each plugin up by its ID in the Mac scan, not
by the Windows path. Anything it can't find is listed in the missing-items dialog with
where it's used; the reference and its saved state stay in the project untouched, so
saving on the Mac doesn't lose it. Free stand-ins get a "Fetch it" button. If a General
MIDI channel falls back to the built-in sounds, adX warns once per project.

## Keyboard and trackpad

- `Ctrl` shortcuts are `⌘` on a Mac; the Shortcuts page shows the Mac glyphs. Delete
  actions also take the Mac delete key (Backspace).
- The panel keys F5–F9 need `fn` on a laptop keyboard, or turn on System Settings →
  Keyboard → "Use F1, F2, etc. keys as standard function keys".
- Control-click opens every context menu, the same as a right-click.
- Two-finger scroll moves the piano roll, playlist and waveform views; pinch zooms around
  the cursor. A trackpad has no middle button, so pan with Space+drag or ⌥+drag.
- About, Preferences (`⌘,`) and Quit (`⌘Q`) are in the adX application menu.
- Double-clicking a `.adx` file in Finder opens it in adX.

## Installing a build

`installer/build_app.sh` makes `adX.app` and `adX.dmg`, signed ad hoc. There's no Apple
Developer ID signature or notarisation, so the first time you open a downloaded copy
Gatekeeper blocks it: right-click (or Control-click) `adX.app` → Open → Open. After that
it opens normally.

## Not supported

- Intel Macs and macOS before 14.4.
- Audio Unit plugins.
- The Mac App Store (its sandbox forbids loading arbitrary plugins).
- Developer ID signing and notarisation, until there's a paid Apple Developer account.
