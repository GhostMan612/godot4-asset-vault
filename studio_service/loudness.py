# As Above, So Below. As Within, So Without.
# The Future Dictates the Past and the Past is Always Present.

"""Real BS.1770-4 loudness measurement and normalization (P38 / M35).

The old ``apply_k_weighted_lufs_norm`` was a single-pole 38 Hz
high-pass + RMS + a -0.691 offset — no K-weighting shelving, no
gating, no channel weights — so the "mastered to -16 LUFS" claim in
docs and manifests was false. This module implements the real thing
in pure NumPy (no scipy):

- K-weighting: the BS.1770-4 pre-filter (high shelf, f0 1681.97 Hz,
  +4 dB, Q 0.707175) followed by the RLB high-pass (f0 38.14 Hz,
  Q 0.500327), both as biquads derived from the spec's design
  constants by bilinear transform. At 48 kHz the coefficients
  reproduce the spec's Table 1 exactly (verified in
  tests/test_bs1770_loudness.py).
- Integrated loudness: 400 ms blocks, 75% overlap, absolute gate at
  -70 LUFS and relative gate 10 LU below the ungated measurement,
  -0.691 LUFS calibration offset. Mono (channel weight 1.0).

Cost: the biquads are a pure-Python sample loop (no scipy
``lfilter`` in the declared deps) — roughly 0.1–0.2 s per 10 s of
44.1 kHz audio. The forge's clips are short (SFX <= 10 s, BGM loops
<= ~60 s), so this is acceptable for an offline tool; do not use it
in a realtime path.
"""

from __future__ import annotations

import math

import numpy as np

# BS.1770-4 K-weighting design constants (spec section 1.2).
_SHELF_F0 = 1681.974450955533
_SHELF_G_DB = 3.999843853973347
_SHELF_Q = 0.7071752369554196
_SHELF_VB_EXP = 0.4996667741545416
_RLB_F0 = 38.13547087602444
_RLB_Q = 0.5003270373238773

# Integrated-loudness gating (BS.1770-4 section 3).
_BLOCK_S = 0.400
_BLOCK_OVERLAP = 0.75
_ABSOLUTE_GATE_LUFS = -70.0
_RELATIVE_GATE_LU = -10.0
# The K-weighting shelf passes a 1 kHz sine at +0.691 dB; the -0.691
# offset cancels it, so a -23 dBFS 1 kHz sine reads -23.0 LUFS (EBU
# alignment). A 0 dBFS RMS 1 kHz sine therefore reads 0.0 LUFS.
_CALIBRATION_OFFSET = -0.691

_PEAK_CEILING_DB = -1.0


def k_weighting_coeffs(sample_rate: int) -> tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]:
    """Return ((shelf_b), (shelf_a), (rlb_b), (rlb_a)) biquad coefficients.

    Each tuple is (b0, b1, b2) / (1.0, a1, a2). At 48 kHz these
    reproduce the BS.1770-4 Table 1 coefficients exactly.
    """
    fs = float(sample_rate)
    # Pre-filter: high shelf by bilinear transform of the spec design.
    k = math.tan(math.pi * _SHELF_F0 / fs)
    vh = 10.0 ** (_SHELF_G_DB / 20.0)
    vb = vh ** _SHELF_VB_EXP
    a0 = 1.0 + k / _SHELF_Q + k * k
    shelf_b = (
        (vh + vb * k / _SHELF_Q + k * k) / a0,
        2.0 * (k * k - vh) / a0,
        (vh - vb * k / _SHELF_Q + k * k) / a0,
    )
    shelf_a = (
        1.0,
        2.0 * (k * k - 1.0) / a0,
        (1.0 - k / _SHELF_Q + k * k) / a0,
    )
    # RLB: second-order high-pass. The spec's table gives b = (1, -2, 1)
    # unnormalized with a normalized by a0 — do not divide b by a0.
    k = math.tan(math.pi * _RLB_F0 / fs)
    a0 = 1.0 + k / _RLB_Q + k * k
    rlb_b = (1.0, -2.0, 1.0)
    rlb_a = (
        1.0,
        2.0 * (k * k - 1.0) / a0,
        (1.0 - k / _RLB_Q + k * k) / a0,
    )
    return shelf_b, shelf_a, rlb_b, rlb_a


def _biquad(x: np.ndarray, b: tuple[float, float, float], a: tuple[float, float, float]) -> np.ndarray:
    """Direct-form II transposed biquad (same structure as the old
    _biquad in audio_studio_tools, now shared)."""
    y = np.zeros_like(x)
    z1 = z2 = 0.0
    b0, b1, b2 = b
    _, a1, a2 = a
    for i in range(len(x)):
        xi = float(x[i])
        yi = b0 * xi + z1
        z1 = b1 * xi - a1 * yi + z2
        z2 = b2 * xi - a2 * yi
        y[i] = yi
    return y


def apply_k_weighting(samples: np.ndarray, sample_rate: int) -> np.ndarray:
    """Run mono samples through the K-weighting filters."""
    x = np.asarray(samples, dtype=np.float64)
    if x.ndim != 1:
        x = x.mean(axis=1)
    shelf_b, shelf_a, rlb_b, rlb_a = k_weighting_coeffs(sample_rate)
    return _biquad(_biquad(x, shelf_b, shelf_a), rlb_b, rlb_a)


def _block_powers(weighted: np.ndarray, sample_rate: int) -> np.ndarray:
    """Mean-square power of each 400 ms block (75% overlap).

    The last partial block is zero-padded to 400 ms, per the standard
    block definition: a short signal's energy is spread over the
    block, so a transient genuinely measures quieter than a sustained
    tone of the same peak.
    """
    block = int(round(_BLOCK_S * sample_rate))
    step = int(round(block * (1.0 - _BLOCK_OVERLAP)))
    if len(weighted) == 0:
        return np.empty(0)
    if len(weighted) < block:
        padded = np.zeros(block)
        padded[: len(weighted)] = weighted
        return np.array([float(np.mean(padded ** 2))])
    n_blocks = 1 + (len(weighted) - block) // step
    powers = np.empty(n_blocks)
    for i in range(n_blocks):
        seg = weighted[i * step : i * step + block]
        powers[i] = float(np.mean(seg ** 2))
    return powers


def integrated_loudness(samples: np.ndarray, sample_rate: int) -> float:
    """BS.1770-4 integrated loudness in LUFS for mono samples.

    Returns ``float("-inf")`` for silence or an empty signal (no
    block passes the absolute gate).
    """
    x = np.asarray(samples, dtype=np.float64)
    if x.size == 0:
        return float("-inf")
    if x.ndim != 1:
        x = x.mean(axis=1)
    weighted = apply_k_weighting(x, sample_rate)
    powers = _block_powers(weighted, sample_rate)
    if powers.size == 0:
        return float("-inf")
    abs_gate = 10.0 ** (_ABSOLUTE_GATE_LUFS / 10.0)
    gated = powers[powers > abs_gate]
    if gated.size == 0:
        return float("-inf")
    ungated = _CALIBRATION_OFFSET + 10.0 * math.log10(float(np.mean(gated)))
    rel_gate = 10.0 ** ((ungated + _RELATIVE_GATE_LU) / 10.0)
    gated = powers[powers > rel_gate]
    if gated.size == 0:
        return float("-inf")
    return _CALIBRATION_OFFSET + 10.0 * math.log10(float(np.mean(gated)))


def apply_k_weighted_lufs_norm(samples: np.ndarray, sample_rate: int, target_lufs: float = -16.0) -> np.ndarray:
    """Normalize mono samples to ``target_lufs`` integrated (BS.1770).

    Gain is set from the real gated integrated loudness, then the
    result is capped at a -1 dBFS peak ceiling (a short transient
    cannot reach -16 LUFS integrated without clipping, so the ceiling
    binds instead of distorting). Digital silence is returned
    unchanged — there is no gain that makes silence loud.
    """
    x = np.asarray(samples, dtype=np.float64)
    current = integrated_loudness(x, sample_rate)
    if current == float("-inf"):
        return np.clip(x, -1.0, 1.0)
    gain_db = float(target_lufs) - current
    scaled = x * (10.0 ** (gain_db / 20.0))
    peak = float(np.max(np.abs(scaled))) if scaled.size else 0.0
    ceiling = 10.0 ** (_PEAK_CEILING_DB / 20.0)
    if peak > ceiling:
        scaled = scaled * (ceiling / peak)
    return np.clip(scaled, -1.0, 1.0)
