"""Waveforms as DX7 operator recipes (phase_20.5.md 4.3).

Every DX7 operator is a sine. A builder oscillator with another wave becomes a few
sine operators side by side (its partials, by their Fourier series) or one operator
with self-feedback, which bends a sine towards a saw. As a carrier, side-by-side
operators sum into the wave; as a modulator, they modulate the same target together,
which is the same sum. Each recipe lists its partials strongest first, so trimming to
fit six operators drops the weakest.

These are the series' own amplitudes, not values fitted against a render (the plan
asked for fitted ones; see phase_20.5.md section 9).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from adx.fmbuild.graph import Osc


@dataclass(frozen=True)
class Partial:
    #: Frequency as a multiple of the oscillator's.
    mult: float
    #: Amplitude relative to the first partial.
    gain: float
    #: DX7 feedback 0-7 on this operator (only one operator in a voice can have it).
    feedback: int = 0


@dataclass(frozen=True)
class Recipe:
    partials: tuple[Partial, ...]
    #: Exact (a sine), or how it is approximated, for the report.
    note: str = ""

    @property
    def needs_feedback(self) -> bool:
        return any(p.feedback for p in self.partials)


def _series(gains: list[tuple[int, float]]) -> tuple[Partial, ...]:
    top = max(abs(g) for _h, g in gains)
    out = [Partial(float(h), abs(g) / top) for h, g in gains if abs(g) / top > 0.04]
    return tuple(sorted(out, key=lambda p: -p.gain))


def recipe(osc: Osc, feedback_free: bool = True) -> Recipe:
    """The recipe for ``osc``. ``feedback_free`` says whether this oscillator may take
    the voice's one feedback loop; a saw without it is built from partials instead."""
    wave = osc.wave
    if wave == "sine":
        return Recipe((Partial(1.0, 1.0),))
    if wave == "saw":
        if feedback_free:
            return Recipe((Partial(1.0, 1.0, feedback=6),), "saw from one operator's feedback (6)")
        return Recipe(_series([(h, 1.0 / h) for h in range(1, 5)]), "saw from partials 1-4")
    if wave == "square":
        return Recipe(
            _series([(h, 1.0 / h) for h in (1, 3, 5)]), "square from odd partials 1, 3, 5"
        )
    if wave == "triangle":
        return Recipe(
            _series([(h, 1.0 / h**2) for h in (1, 3, 5)]), "triangle from odd partials 1, 3, 5"
        )
    if wave == "pulse":
        width = max(0.05, min(0.95, osc.width))
        gains = [(h, 2.0 / (h * math.pi) * math.sin(math.pi * h * width)) for h in range(1, 7)]
        return Recipe(_series(gains)[:3], f"pulse {width:.2f} from its three strongest partials")
    if wave == "noise":
        if feedback_free:
            return Recipe(
                (Partial(1.0, 1.0, feedback=7),), "noise from full feedback (7): a buzzy hiss"
            )
        return Recipe((Partial(1.0, 1.0),), "noise needs the feedback loop, which is taken: a sine")
    if wave == "drawn":
        return Recipe(drawn_partials(osc.table), "drawn wave from its three strongest partials")
    raise ValueError(wave)


def drawn_partials(table: list[float], keep: int = 3) -> tuple[Partial, ...]:
    """The strongest ``keep`` harmonics of a drawn single cycle."""
    if not table:
        return (Partial(1.0, 1.0),)
    spectrum = np.abs(np.fft.rfft(np.asarray(table, dtype=np.float64)))[1:]
    if not spectrum.any():
        return (Partial(1.0, 1.0),)
    order = np.argsort(-spectrum)[:keep]
    top = float(spectrum[order[0]])
    return tuple(
        Partial(float(i + 1), float(spectrum[i]) / top) for i in order if spectrum[i] / top > 0.04
    )


def trimmed(rec: Recipe, keep: int) -> Recipe:
    if keep >= len(rec.partials):
        return rec
    return Recipe(
        rec.partials[:keep], f"{rec.note}; only {keep} of {len(rec.partials)} partials fit"
    )
