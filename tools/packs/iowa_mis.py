"""Iowa MIS as a library: zips off the University of Iowa's site, unpacked to WAV and SFZ.

The other libraries are git repositories; this one is a set of zip files, one per
instrument and articulation (2012-2014 recordings, ff, stereo AIFF). fetch_libraries.py
calls `install` to download each zip (kept under `.archives/`, so a mismatch is repaired
from it without the network), convert every AIFF to a 16- or 24-bit WAV with the
anechoic room's silence trimmed off both ends, and write one SFZ per articulation
mapping each note to its keys. Every step is deterministic, so the manifest's hashes
mean the same on every machine.

The site: "Since 1997, these recordings have been freely available on this website and
may be downloaded and used for any projects, without restrictions."
"""

from __future__ import annotations

import io
import re
import struct
import urllib.request
import zipfile
from pathlib import Path

import numpy as np

BASE = "https://theremin.music.uiowa.edu/sound%20files/MIS%20Pitches%20-%202014/"

#: (folder in the library, zip under BASE, its SHA-256)
ARCHIVES: list[tuple[str, str, str]] = [
    (
        "Alto Flute/Vibrato",
        "Woodwinds/Alto%20Flute/AltoFlute.vib.ff.stereo.zip",
        "12703f6f8900bd11cc99c37b76a6df8feb813b11333cccb1d1ecabcd017b2ed2",
    ),
    (
        "Eb Clarinet/Sustain",
        "Woodwinds/Eb%20Clarinet/EbClarinet.ff.stereo.zip",
        "e721327f040cfabb6ad01c12c8878a666a6a589a75c5e980a4b1a6aab2c9844b",
    ),
    (
        "Bass Clarinet/Sustain",
        "Woodwinds/Bass%20Clarinet/BassClarinet.ff.stereo.zip",
        "57393a66fdd85771f0c677d9970c790fda41171eb3997b56e9eb2e7c865d10bf",
    ),
    (
        "Soprano Sax/Vibrato",
        "Woodwinds/Bb%20Soprano%20Saxophone/SopSax.vib.ff.stereo.zip",
        "ce4b6c71438c03f1997098a6ffcbdb5983c563f0a1c5c0feae59b91e6816e0f7",
    ),
    (
        "Soprano Sax/Non-Vibrato",
        "Woodwinds/Bb%20Soprano%20Saxophone/SopSax.nonvib.ff.stereo.zip",
        "bde77b4d143e88edafd115300526bebe9164c8f45b3d32335b732a24c52df76d",
    ),
    (
        "Alto Sax/Vibrato",
        "Woodwinds/Eb%20Alto%20Saxophone/AltoSax.vib.ff.stereo.zip",
        "8bf095b70d9f117166d26326693a209443953f2ab09c569ade424a5f2b58714a",
    ),
    (
        "Alto Sax/Non-Vibrato",
        "Woodwinds/Eb%20Alto%20Saxophone/AltoSax.NoVib.ff.stereo.zip",
        "e7833eba21fef0652e99ad2eceb7e1f25a9011e2805e525bc88d75d683214bc9",
    ),
    (
        "Bass Trombone/Sustain",
        "Brass/Bass%20Trombone/BassTrombone.ff.stereo.zip",
        "0c4dec77938cb84e52a07b11da245a8714f4f7ac4592bb843acd194370f86305",
    ),
    (
        "Crotales/Hit",
        "Percussion/Crotales/Crotale.ff.stereo.zip",
        "196d83e730939b29cd3e7c2d8e4aab116d71310b981cf046874664da5f01fa2e",
    ),
]

NOTE = re.compile(r"\.([A-G]b?)(-?\d)\.stereo\.aif$", re.I)
PITCH = {"C": 0, "Db": 1, "D": 2, "Eb": 3, "E": 4, "F": 5, "Gb": 6, "G": 7, "Ab": 8}
PITCH |= {"A": 9, "Bb": 10, "B": 11}


def midi_of(name: str) -> int | None:
    m = NOTE.search(name)
    if m is None:
        return None
    letter = m.group(1)[0].upper() + m.group(1)[1:].lower()
    return 12 * (int(m.group(2)) + 1) + PITCH[letter]


def _extended(raw: bytes) -> float:
    """An AIFF sample rate: an 80-bit IEEE extended float."""
    exponent, mantissa = struct.unpack(">HQ", raw)
    sign = -1.0 if exponent & 0x8000 else 1.0
    exponent &= 0x7FFF
    return sign * mantissa * 2.0 ** (exponent - 16383 - 63)


def read_aiff(data: bytes) -> tuple[np.ndarray, int, int]:
    """(int32 frames x channels, sample rate, bits) from an AIFF's COMM and SSND."""
    if data[:4] != b"FORM" or data[8:12] not in (b"AIFF", b"AIFC"):
        raise ValueError("not an AIFF")
    pos, channels, bits, rate, sound = 12, 0, 0, 0, b""
    while pos + 8 <= len(data):
        kind, size = data[pos : pos + 4], struct.unpack(">I", data[pos + 4 : pos + 8])[0]
        body = data[pos + 8 : pos + 8 + size]
        if kind == b"COMM":
            channels, _frames, bits = struct.unpack(">hIh", body[:8])
            rate = round(_extended(body[8:18]))
        elif kind == b"SSND":
            offset = struct.unpack(">I", body[:4])[0]
            sound = body[8 + offset :]
        pos += 8 + size + (size & 1)
    width = (bits + 7) // 8
    if not channels or width not in (2, 3):
        raise ValueError(f"unsupported AIFF: {channels} ch, {bits} bit")
    count = len(sound) // (width * channels)
    raw = np.frombuffer(sound[: count * width * channels], dtype=np.uint8).reshape(-1, width)
    if width == 2:
        values = raw[:, 0].astype(np.int32) << 24 | raw[:, 1].astype(np.int32) << 16
    else:
        values = (
            raw[:, 0].astype(np.int32) << 24
            | raw[:, 1].astype(np.int32) << 16
            | raw[:, 2].astype(np.int32) << 8
        )
    return values.reshape(-1, channels), rate, bits


def trimmed(frames: np.ndarray, rate: int) -> np.ndarray:
    """The note without the room's silence: from 5 ms before the first sample above
    -50 dBFS to 50 ms after the last."""
    level = np.abs(frames.astype(np.int64)).max(axis=1)
    loud = np.nonzero(level > int(2**31 * 10 ** (-50 / 20)))[0]
    if len(loud) == 0:
        return frames
    start = max(0, int(loud[0]) - rate * 5 // 1000)
    end = min(len(frames), int(loud[-1]) + rate * 50 // 1000)
    return frames[start:end]


def wav_bytes(frames: np.ndarray, rate: int, bits: int) -> bytes:
    width = 2 if bits <= 16 else 3
    channels = frames.shape[1]
    shifted = (frames >> (32 - 8 * width)).astype("<i4")
    body = shifted.view(np.uint8).reshape(-1, 4)[:, :width].tobytes()
    block = channels * width
    header = b"RIFF" + struct.pack("<I", 36 + len(body)) + b"WAVE"
    header += b"fmt " + struct.pack(
        "<IHHIIHH", 16, 1, channels, rate, rate * block, block, width * 8
    )
    return header + b"data" + struct.pack("<I", len(body)) + body


def sfz_text(folder: str, notes: list[tuple[int, str]], pitched: bool = True) -> str:
    """One region per note; each covers the keys up to halfway to its neighbours."""
    lines = [f"// Iowa MIS: {folder} (generated by tools/packs/iowa_mis.py)", "<group>"]
    notes = sorted(notes)
    for i, (key, wav) in enumerate(notes):
        lo = 0 if i == 0 else (notes[i - 1][0] + key) // 2 + 1
        hi = 127 if i == len(notes) - 1 else (key + notes[i + 1][0]) // 2
        if not pitched:
            lo = hi = key
        lines.append(f"<region> sample={wav} lokey={lo} hikey={hi} pitch_keycenter={key}")
    return "\n".join(lines) + "\n"


def download(url: str, to: Path, sha256: str) -> bytes:
    import hashlib

    if to.is_file():
        data = to.read_bytes()
        if not sha256 or hashlib.sha256(data).hexdigest() == sha256:
            return data
    request = urllib.request.Request(url, headers={"User-Agent": "adx-fetch-libraries"})
    with urllib.request.urlopen(request, timeout=300) as response:
        data = response.read()
    digest = hashlib.sha256(data).hexdigest()
    if sha256 and digest != sha256:
        raise RuntimeError(f"{url}: sha256 {digest}, pinned {sha256}")
    to.parent.mkdir(parents=True, exist_ok=True)
    to.write_bytes(data)
    return data


def unpack(folder: Path, name: str, data: bytes) -> int:
    """Every note of one zip as WAV under `name`, and `name`.sfz beside them."""
    out = folder / name
    out.mkdir(parents=True, exist_ok=True)
    notes: list[tuple[int, str]] = []
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for member in sorted(archive.namelist()):
            base = member.rsplit("/", 1)[-1]
            if member.startswith("__MACOSX") or base.startswith("._"):
                continue
            key = midi_of(base)
            if key is None:
                continue
            frames, rate, bits = read_aiff(archive.read(member))
            wav = base[: -len(".aif")] + ".wav"
            (out / wav).write_bytes(wav_bytes(trimmed(frames, rate), rate, bits))
            notes.append((key, f"{name.rsplit('/', 1)[-1]}/{wav}"))
    sfz = folder / f"{name}.sfz"
    sfz.write_text(sfz_text(name, notes), encoding="utf-8", newline="\n")
    return len(notes)


def install(folder: Path, only_missing: bool = False) -> int:
    """Downloads (or reuses) every zip and writes the library; how many notes."""
    count = 0
    for name, path, sha256 in ARCHIVES:
        if only_missing and (folder / f"{name}.sfz").is_file():
            continue
        archive = folder / ".archives" / path.rsplit("/", 1)[-1]
        count += unpack(folder, name, download(BASE + path, archive, sha256))
    return count
