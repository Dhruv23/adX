"""Gathers a pack's audition renders into a folder for the human gate, one subfolder per
category, ready for tools/packs/listen_gui.py.

    python tools/packs/listening_pack.py core [--out build/phase13-listening]

Each sound is auditioned afresh (its category's phrase, tools/packs/audition.py), so the
folder holds what the current files sound like. LISTEN.md lists each with its loudness.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packs"))
sys.path.insert(0, str(REPO / "app"))

import audition  # noqa: E402

REFERENCES = REPO / "build" / "references"


def one_hit(sound: Path) -> Path | None:
    """A single note at the sound's root, rendered like a reference hit."""
    from adx import engine_bridge
    from adx.engine_bridge import Project

    text = sound.read_text(encoding="utf-8")
    root = next(
        (ln.split("=", 1)[1] for ln in text.splitlines() if ln.startswith("ROOT_HINT=")), "C2"
    )
    base = '[PROJECT]\nADX_VERSION=2\n\n[MIXER]\nINSERT 1 name="Master"\n'
    project, _ = Project.loads(base)
    if sound.suffix == ".adxrack":
        project.insert_rack(str(sound), [str(REPO / "engine/preset/packs")])
        names = project.channels()
    else:
        project, _ = Project.loads(
            base.replace("[MIXER]", "[CHANNEL D]\nINSTRUMENT=sampler\nOUTPUT=insert.1\n\n[MIXER]")
        )
        project.apply_preset(int(project.channels_info()[0]["id"]), str(sound))
        names = project.channels()
    project.apply(engine_bridge.commands.build("AddPatternNew", "Hit", 3840 * 4, ""))
    import numpy as np

    note = np.zeros(1, dtype=engine_bridge.empty_notes().dtype)
    note[0]["length"] = 3840
    note[0]["pitch"] = audition.midi_of(root)
    note[0]["velocity"] = 110
    note[0]["release"] = 64
    for channel in names:
        project.apply(
            engine_bridge.commands.edit_notes(
                "Hit",
                channel,
                np.zeros(0, dtype=np.uint32),
                engine_bridge.empty_notes(),
                note,
                "Hit",
            )
        )
    project.apply(engine_bridge.commands.build("AddPlaylistTrackNew", "Hit"))
    track = int(project.playlist_info()["tracks"][0]["id"])
    pid = next(int(p["id"]) for p in project.patterns_info() if p["name"] == "Hit")
    project.apply(engine_bridge.commands.build("AddPatternItem", track, pid, 0, 0))
    out = REPO / "build" / "listening-hit" / f"{sound.stem}.wav"
    out.parent.mkdir(parents=True, exist_ok=True)
    engine_bridge.render_to_file(project, str(out), tail_seconds=2.0)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pack")
    parser.add_argument("--out", type=Path)
    parser.add_argument(
        "--voicebank",
        default=os.environ.get("ADX_TETO_DIR", ""),
        help="UTAU bank for Voice sounds (default: ADX_TETO_DIR); silent without one",
    )
    args = parser.parse_args(argv)
    pack = REPO / "engine" / "preset" / "packs" / args.pack
    out: Path = (args.out or REPO / "build" / f"{args.pack}-listening").resolve()
    if out.exists():
        shutil.rmtree(out)
    rows: list[tuple[str, str, float, int]] = []
    sounds = sorted([*pack.rglob("*.adxpreset"), *pack.rglob("*.adxrack")])
    for sound in sounds:
        if sound.parent.name == "chains":
            continue
        result = audition.audition(
            sound, out=REPO / "build" / f"{args.pack}-audition", voicebank=args.voicebank or None
        )
        category = str(result["category"]).replace("/", " - ")
        name = str(result["name"])
        refs = sorted((REFERENCES / name).glob("*.wav")) if REFERENCES.is_dir() else []
        folder = out / category / name if refs else out / category
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy2(
            result["wav"], folder / f"{name} - adX phrase.wav" if refs else folder / f"{name}.wav"
        )
        if refs:
            hit = one_hit(sound)
            if hit is not None:
                shutil.copy2(hit, folder / f"{name} - adX one hit.wav")
            for ref in refs:
                shutil.copy2(ref, folder / f"{name} - reference {ref.stem}.wav")
        rows.append((category, name, float(result["lufs"]), len(refs)))
    lines = [
        f"# {args.pack}: listening pass",
        "",
        "One folder per category. Open them with `python tools/packs/listen_gui.py "
        f"{out.relative_to(REPO).as_posix()}`;",
        "notes save to listening_notes.json as you type. The gate wants a verdict per",
        "category, in your words, and the 808/909 kits A/B'd against references you choose.",
        "",
        "A sound with references has its own folder: its audition phrase, one hit played",
        "the way the references are, and the references (Dirt-Samples, local only).",
        "",
        "| Category | Sound | LUFS | References |",
        "|---|---|---|---|",
    ]
    lines += [f"| {c} | {n} | {lufs:.1f} | {k} |" for c, n, lufs, k in sorted(rows)]
    (out / "LISTEN.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(rows)} sounds in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
