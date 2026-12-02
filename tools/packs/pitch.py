"""Pitch measurement the pack tests and tools share.

`harmonic_peak` finds the fundamental near an expected pitch as the frequency where the
Hann-windowed DTFT, summed over the first harmonics, peaks - on a fine grid within a
semitone either way. Summing harmonics keeps it on the note when the fundamental is weak
(a distorted kick at E1, a low piano string) and away from the slow drift an asymmetric
distortion or a decaying offset puts below it; searching near the note keeps it off the
octave and fifth errors autocorrelation makes.
"""

from __future__ import annotations

import numpy as np


def harmonic_peak(
    x: np.ndarray,
    rate: int,
    near: float,
    harmonics: int = 4,
    span_cents: float = 100.0,
    step_cents: float = 0.1,
) -> float:
    x = np.asarray(x, dtype=np.float64)
    if x.ndim > 1:
        x = x.mean(axis=1)
    n = len(x)
    if n < 64:
        return 0.0
    xs = (x - x.mean()) * np.hanning(n)
    steps = round(2 * span_cents / step_cents) + 1
    grid = near * 2 ** (np.linspace(-span_cents, span_cents, steps) / 1200)
    total = np.zeros(steps)
    if n > 6000:
        # Long input: one zero-padded FFT (bins of a few hundredths of a hertz at 48 kHz),
        # read between bins - the same peak, without an n x grid matrix per harmonic.
        size = 1 << int(np.ceil(np.log2(n * 16)))
        spec = np.abs(np.fft.rfft(xs, size))
        bin_hz = rate / size
        for h in range(1, harmonics + 1):
            f = grid * h
            ok = f < rate * 0.45
            if not ok.any():
                break
            total[ok] += np.interp(f[ok] / bin_hz, np.arange(len(spec)), spec)
        return float(grid[int(np.argmax(total))])
    t = np.arange(n) / rate
    for h in range(1, harmonics + 1):
        f = grid * h
        ok = f < rate * 0.45
        if not ok.any():
            break
        basis = np.exp(-2j * np.pi * np.outer(f[ok], t))
        total[ok] += np.abs(basis @ xs)
    return float(grid[int(np.argmax(total))])


def cents(a: float, b: float) -> float:
    return float(1200 * np.log2(a / b))
