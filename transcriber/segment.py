"""Job 2 of the transcriber: turn a pitch curve into notes.

Works in cents (100 per semitone, cents / 100 = MIDI number), where pitch is
linear: every semitone is the same step wherever it sits. Pure numpy, no audio:
it only sees a tracking.PitchTrack, so any tracker can feed it. See
docs/transcriber-plan.md, "Segmentation design", for the reasoning per stage.
"""

import warnings

import numpy as np

CENTS_PER_SEMITONE = 100

# About one vibrato cycle (5-7 Hz): a median this long cancels the wobble and
# keeps the note's centre. Used to decide *which* note; never to place onsets.
VIBRATO_WINDOW_MS = 170.0


def frames(ms: float, dt: float) -> int:
    return max(1, round(ms / 1000 / dt))


def sliding_median(values: np.ndarray, width: int) -> np.ndarray:
    """Centred median over `width` frames, ignoring NaN; NaN stays NaN."""
    if width <= 1 or len(values) == 0:
        return values.copy()
    half = width // 2
    padded = np.pad(values, (half, width - 1 - half), constant_values=np.nan)
    windows = np.lib.stride_tricks.sliding_window_view(padded, width)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # all-NaN windows in silence
        result = np.nanmedian(windows, axis=1)
    result[np.isnan(values)] = np.nan
    return result


# ---------- tuning offset ----------

# Frames whose pitch moves faster than this are scoops, glides or vibrato flanks.
# They would drag the offset toward wherever the singer was sliding, so only
# steadier frames vote. 6 Hz vibrato of ±50 cents peaks near 1900 cents/s.
STABLE_SLOPE_CENTS_PER_S = 300.0
MIN_STABLE_FRAMES = 10  # fewer than this and the estimate is noise: report 0


def slope(cents: np.ndarray, dt: float) -> np.ndarray:
    """Cents per second, frame by frame; NaN next to unvoiced frames."""
    return np.gradient(cents) / dt if len(cents) > 1 else np.full(cents.shape, np.nan)


def tuning_offset(cents: np.ndarray, dt: float) -> float:
    """How far the take sits off the semitone grid, in cents (-50..50).

    A circular mean of cents mod 100, because -49 and +49 are 2 cents apart on
    the grid, not 98. A singer 30 cents flat throughout gives -30; correcting
    it keeps every note from sitting on the edge between two semitones.
    The curve is first median-smoothed over a vibrato cycle: raw vibrato peaks
    (±40 cents around -35) sit 80 cents apart on the 100-cent circle and their
    circular mean lands on the wrong side.
    """
    smooth = sliding_median(cents, frames(VIBRATO_WINDOW_MS, dt))
    rate = slope(smooth, dt)
    stable = np.isfinite(smooth) & np.isfinite(rate) & (np.abs(rate) < STABLE_SLOPE_CENTS_PER_S)
    if stable.sum() < MIN_STABLE_FRAMES:
        return 0.0
    angles = 2 * np.pi * (smooth[stable] % CENTS_PER_SEMITONE) / CENTS_PER_SEMITONE
    mean = np.angle(np.mean(np.exp(1j * angles)))
    return float(mean / (2 * np.pi) * CENTS_PER_SEMITONE)


# ---------- voicing mask ----------

# Hysteresis on pYIN's voicing probability, like a Schmitt trigger: switching on
# takes more evidence than staying on, so one doubtful frame mid-note doesn't
# cut it. pYIN's probability runs low on real voice (median 0.43 on voiced
# frames of a hummed take, 0.01 on unvoiced ones), hence thresholds well under
# the plan's first guess of 0.6 / 0.4.
VOICING_ON = 0.15
VOICING_OFF = 0.05
# Quieter than this under the take's loud level is breath or room noise, even if
# the tracker found a period in it. Voiced frames of a hummed take sat at most
# ~15 dB under its 95th-percentile loudness; noise sat ~40 dB under.
ENERGY_GATE_DB = 30.0
LOUD_PERCENTILE = 95
# A dropout this short with the same pitch on both sides is the tracker
# blinking, not the singer stopping.
GAP_FILL_MS = 40.0
GAP_FILL_MAX_CENTS = 50.0


def hysteresis(values: np.ndarray, on: float, off: float) -> np.ndarray:
    result = np.zeros(len(values), dtype=bool)
    state = False
    for i, v in enumerate(values):
        state = v >= on if not state else v > off
        result[i] = state
    return result


def runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """(first, last + 1) of each run of True."""
    padded = np.concatenate([[False], mask, [False]]).astype(int)
    edges = np.flatnonzero(np.diff(padded))
    return list(zip(edges[::2], edges[1::2]))


def voicing_mask(cents: np.ndarray, voiced_prob: np.ndarray, rms_db: np.ndarray, dt: float) -> np.ndarray:
    loud = np.percentile(rms_db, LOUD_PERCENTILE) if len(rms_db) else 0.0
    mask = hysteresis(voiced_prob, VOICING_ON, VOICING_OFF) & np.isfinite(cents) & (rms_db > loud - ENERGY_GATE_DB)
    return fill_gaps(mask, cents, dt)


def fill_gaps(mask: np.ndarray, cents: np.ndarray, dt: float) -> np.ndarray:
    mask = mask.copy()
    longest = frames(GAP_FILL_MS, dt)
    for start, end in runs(~mask):
        if start == 0 or end == len(mask) or end - start > longest:
            continue
        before, after = cents[start - 1], cents[end]
        if np.isfinite(before) and np.isfinite(after) and abs(after - before) <= GAP_FILL_MAX_CENTS:
            mask[start:end] = True
    return mask
