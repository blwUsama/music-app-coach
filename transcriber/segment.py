"""Job 2 of the transcriber: turn a pitch curve into notes.

Works in cents (100 per semitone, cents / 100 = MIDI number), where pitch is
linear: every semitone is the same step wherever it sits. Pure numpy, no audio:
it only sees a tracking.PitchTrack, so any tracker can feed it. See
docs/transcriber-plan.md, "Segmentation design", for the reasoning per stage.
"""

import warnings
from dataclasses import dataclass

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


# Untrained singers drift: a 44 s hum measured +46, +38, +23, +7, +37 cents off the
# grid in successive 5 s stretches. One offset for the whole take then puts some
# stretches near the edge between semitones, and their notes flip. Following the
# drift, the offset is measured over a window long enough to hold several notes
# (the melody's own steps are whole semitones, invisible to a measure mod 100).
TUNING_GLOBAL = "global"
TUNING_FOLLOW = "follow"
TUNINGS = (TUNING_GLOBAL, TUNING_FOLLOW)
DRIFT_WINDOW_S = 4.0


def tuning_track(cents: np.ndarray, dt: float) -> np.ndarray:
    """The offset off the grid at every frame, in cents, following slow drift.

    Unwrapped over time, so a singer who goes a whole semitone flat is followed
    past -50 instead of jumping to +50. Shifted by whole semitones to sit nearest
    the single offset (tuning_offset), so a take that doesn't drift keeps exactly
    its notes; without that anchor a take near +-50 can land a semitone away.
    """
    smooth = sliding_median(cents, frames(VIBRATO_WINDOW_MS, dt))
    rate = slope(smooth, dt)
    stable = np.isfinite(smooth) & np.isfinite(rate) & (np.abs(rate) < STABLE_SLOPE_CENTS_PER_S)
    if stable.sum() < MIN_STABLE_FRAMES:
        return np.zeros(len(cents))
    angle = 2 * np.pi * (np.where(stable, smooth, 0.0) % CENTS_PER_SEMITONE) / CENTS_PER_SEMITONE
    votes = np.where(stable, np.exp(1j * angle), 0)
    window = np.ones(frames(DRIFT_WINDOW_S * 1000, dt))
    summed = np.convolve(votes, window, mode="same")
    counts = np.convolve(stable.astype(float), window, mode="same")
    known = counts >= MIN_STABLE_FRAMES
    phase = np.unwrap(np.angle(summed[known]))
    offset = np.interp(np.arange(len(cents)), np.flatnonzero(known), phase / (2 * np.pi) * CENTS_PER_SEMITONE)
    anchor = tuning_offset(cents, dt)
    return offset - CENTS_PER_SEMITONE * np.round((np.median(offset) - anchor) / CENTS_PER_SEMITONE)


# ---------- voicing mask ----------

# Hysteresis on pYIN's voicing probability, like a Schmitt trigger: switching on
# takes more evidence than staying on, so one doubtful frame mid-note doesn't
# cut it. pYIN's probability runs low on real voice (median 0.43 on voiced
# frames of a hummed take, 0.01 on unvoiced ones), hence thresholds well under
# the plan's first guess of 0.6 / 0.4.
VOICING_ON = 0.15
VOICING_OFF = 0.05
# Quieter than this under the take's loud level is near-silence, even if the
# tracker found a period in it. Only a floor: takes get 20-35 dB quieter as a
# whistler runs out of breath, and a 30 dB gate cut those notes while pYIN's own
# voicing was right (on the scored takes: 30 / 45 / 60 dB gave err% median
# 76 / 75 / 71). pYIN's voicing does the real work.
ENERGY_GATE_DB = 60.0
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
    return fill_gaps(mask, cents, dt, rms_db)


# A gap whose loudness drops this far under the quieter side is a consonant or
# a breath between two sung notes ("da, da"), not the tracker blinking: it stays
# a boundary even when short and on the same pitch. Same depth as a split dip.
GAP_DIP_DB = 4.0


def fill_gaps(mask: np.ndarray, cents: np.ndarray, dt: float, rms_db: np.ndarray | None = None) -> np.ndarray:
    mask = mask.copy()
    longest = frames(GAP_FILL_MS, dt)
    for start, end in runs(~mask):
        if start == 0 or end == len(mask) or end - start > longest:
            continue
        before, after = cents[start - 1], cents[end]
        if not (np.isfinite(before) and np.isfinite(after) and abs(after - before) <= GAP_FILL_MAX_CENTS):
            continue
        if rms_db is not None and min(rms_db[start - 1], rms_db[end]) - rms_db[start:end].min() >= GAP_DIP_DB:
            continue
        mask[start:end] = True
    return mask


# ---------- octave errors ----------

# A tracker that locks onto the 2nd harmonic (or a subharmonic) for a moment
# reports a jump of almost exactly one octave that returns to the same note.
# Real singers don't do that; a real octave leap holds. Excursions this short,
# this close to ±1200 cents from the surrounding curve, are folded back.
OCTAVE_CENTS = 1200.0
OCTAVE_MAX_MS = 100.0
OCTAVE_TOL_CENTS = 80.0  # harmonics sit exactly an octave up; allow tracker jitter and pitch movement
OCTAVE_CONTEXT_MS = 400.0  # long enough that a 100 ms excursion can't move the context's median


def fold_octave_blips(cents: np.ndarray, dt: float) -> np.ndarray:
    context = sliding_median(cents, frames(OCTAVE_CONTEXT_MS, dt))
    jump = cents - context
    result = cents.copy()
    longest = frames(OCTAVE_MAX_MS, dt)
    for sign in (1, -1):
        off_by_octave = np.abs(jump - sign * OCTAVE_CENTS) <= OCTAVE_TOL_CENTS
        for a, b in runs(off_by_octave):
            if b - a <= longest:
                result[a:b] -= sign * OCTAVE_CENTS
    return result


# A voice spans about two octaves. Frames more than an octave from the take's
# centre (median of voiced frames) are far likelier to be a harmonic or
# subharmonic lock than the singer leaving their range, so they're folded toward it.
RANGE_PRIOR_CENTS = 1200.0


def fold_into_range(cents: np.ndarray) -> np.ndarray:
    voiced = cents[np.isfinite(cents)]
    if voiced.size == 0:
        return cents
    centre = float(np.median(voiced))
    result = cents.copy()
    with np.errstate(invalid="ignore"):
        while True:
            high = result - centre > RANGE_PRIOR_CENTS
            low = centre - result > RANGE_PRIOR_CENTS
            if not (high.any() or low.any()):
                return result
            result[high] -= OCTAVE_CENTS
            result[low] += OCTAVE_CENTS


# ---------- hysteresis quantizer ----------

# Stay on the current note while the smoothed pitch is within this band of its
# centre. Wider than ±50 so vibrato and tracker jitter near the edge between two
# semitones don't flip the note (a Schmitt trigger, not a rounding).
BAND_CENTS = 70.0
# Outside the band must last this long before the note changes: a vibrato peak
# or a scoop overshoot is over by then, a real note change is not.
MIN_SWITCH_MS = 60.0
# Ignore the start of a note when picking its pitch: singers often scoop into a
# note, and the scoop must not decide which note it was.
SCOOP_SKIP_SHARE = 0.3
SCOOP_SKIP_MIN_FRAMES = 10  # notes shorter than this are too short to skip anything



@dataclass
class Segment:
    first: int  # frame index
    end: int  # one past the last frame
    pitch: int  # MIDI
    cents_off: float  # median distance from `pitch`, after the take's tuning offset


def quantize(cents: np.ndarray, mask: np.ndarray, dt: float) -> list[Segment]:
    """Notes from a tuning-corrected cents curve, one voiced run at a time."""
    segments: list[Segment] = []
    for start, end in runs(mask):
        raw = cents[start:end]
        decision = sliding_median(raw, frames(VIBRATO_WINDOW_MS, dt))
        cuts = _switch_points(raw, decision, dt)
        bounds = [0] + cuts + [end - start]
        for a, b in zip(bounds[:-1], bounds[1:]):
            piece = _segment(raw, a, b, start, dt) if b > a else None
            if piece is not None:
                segments.append(piece)
    return _merge_same_pitch(segments)


def _switch_points(raw: np.ndarray, decision: np.ndarray, dt: float) -> list[int]:
    finite = np.flatnonzero(np.isfinite(decision))
    if finite.size == 0:
        return []
    # The first note comes from a full vibrato cycle of the raw curve: at the run's
    # edge the decision median sees only half a window and leans toward one peak.
    opening = raw[finite[0]:finite[0] + frames(VIBRATO_WINDOW_MS, dt)]
    current = round(float(np.nanmedian(opening)) / CENTS_PER_SEMITONE)
    hold = frames(MIN_SWITCH_MS, dt)
    cuts: list[int] = []
    pending: tuple[int, int] | None = None  # (candidate note, first frame outside the band)
    for i in finite:
        deviation = decision[i] - current * CENTS_PER_SEMITONE
        if abs(deviation) <= BAND_CENTS:
            pending = None
            continue
        candidate = round(decision[i] / CENTS_PER_SEMITONE)
        if pending is None or pending[0] != candidate:
            pending = (candidate, i)
        if i - pending[1] + 1 >= hold:
            cut = _place_cut(raw, pending[1], current, candidate, last_cut=cuts[-1] if cuts else 0)
            cuts.append(cut)
            current, pending = candidate, None
    return cuts


def _place_cut(raw: np.ndarray, detected: int, old: int, new: int, last_cut: int) -> int:
    """Moves a switch back to where the raw curve crossed toward the new note.

    The smoothed curve lags the voice by up to half its window, so the switch it
    detects is late; the raw curve shows where the change really started.
    """
    midpoint = (old + new) / 2 * CENTS_PER_SEMITONE
    toward_new = (lambda c: c > midpoint) if new > old else (lambda c: c < midpoint)
    cut = detected
    while cut - 1 > last_cut and (np.isnan(raw[cut - 1]) or toward_new(raw[cut - 1])):
        cut -= 1
    while cut < detected and np.isnan(raw[cut]):
        cut += 1
    return cut


def _segment(raw: np.ndarray, a: int, b: int, offset: int, dt: float) -> Segment | None:
    """None when the piece holds no pitch at all (only gap-filled frames)."""
    if not np.isfinite(raw[a:b]).any():
        return None
    values = raw[a:b]
    if b - a >= SCOOP_SKIP_MIN_FRAMES:
        values = values[int(SCOOP_SKIP_SHARE * (b - a)):]
    # Judge steadiness and centre on the vibrato-cycle median: on the raw curve only
    # vibrato peaks look steady, and the median of two peaks can land on either.
    centred = sliding_median(values, frames(VIBRATO_WINDOW_MS, dt))
    rate = slope(centred, dt)
    # np.gradient reads only the neighbours, so a NaN frame can get a finite slope.
    stable = centred[np.isfinite(centred) & np.isfinite(rate) & (np.abs(rate) < STABLE_SLOPE_CENTS_PER_S)]
    if stable.size < 3:
        stable = values[np.isfinite(values)]
    centre = float(np.median(stable)) if stable.size else float(np.nanmedian(raw[a:b]))
    pitch = round(centre / CENTS_PER_SEMITONE)
    return Segment(offset + a, offset + b, pitch, centre - pitch * CENTS_PER_SEMITONE)


def _merge_same_pitch(segments: list[Segment]) -> list[Segment]:
    """Touching segments that landed on the same note after all are one note."""
    merged: list[Segment] = []
    for seg in segments:
        if merged and merged[-1].end == seg.first and merged[-1].pitch == seg.pitch:
            last = merged[-1]
            total = (last.end - last.first) + (seg.end - seg.first)
            cents = (last.cents_off * (last.end - last.first) + seg.cents_off * (seg.end - seg.first)) / total
            merged[-1] = Segment(last.first, seg.end, last.pitch, cents)
        else:
            merged.append(seg)
    return merged


# ---------- segmenter v2: optimal piecewise-constant fit ----------

# Instead of walking the curve greedily, choose the boundaries that minimise the
# squared deviation of every frame from its note's mean, plus BETA per note
# (dynamic programming, exact). Vibrato is then just variance inside a note.
# BETA in cents^2 x frames, set between the two gains a cut can buy: cutting
# ±50-cent vibrato into half-cycles saves ~8 000 per cut (~21 000 at ±80); a
# real semitone step between two 250 ms notes saves ~125 000.
BETA = 30000.0
V2_MIN_NOTE_MS = 60.0  # no note shorter than this (the v1 switch time)


def quantize_v2(cents: np.ndarray, mask: np.ndarray, dt: float) -> list[Segment]:
    segments: list[Segment] = []
    shortest = frames(V2_MIN_NOTE_MS, dt)
    for start, end in runs(mask):
        raw = cents[start:end]
        if not np.isfinite(raw).any():
            continue
        filled = _interpolate_nan(raw)
        bounds = _optimal_bounds(filled, shortest)
        for a, b in zip(bounds[:-1], bounds[1:]):
            piece = _segment(raw, a, b, start, dt)
            if piece is not None:
                segments.append(piece)
    return _merge_same_pitch(segments)


def _interpolate_nan(values: np.ndarray) -> np.ndarray:
    known = np.flatnonzero(np.isfinite(values))
    return np.interp(np.arange(len(values)), known, values[known])


def _optimal_bounds(values: np.ndarray, shortest: int) -> list[int]:
    n = len(values)
    if n < 2 * shortest:
        return [0, n]
    s1 = np.concatenate([[0.0], np.cumsum(values)])
    s2 = np.concatenate([[0.0], np.cumsum(values ** 2)])
    best = np.full(n + 1, np.inf)
    best[0] = 0.0
    previous = np.zeros(n + 1, dtype=int)
    for t in range(shortest, n + 1):
        starts = np.arange(0, t - shortest + 1)
        length = t - starts
        cost = (s2[t] - s2[starts]) - (s1[t] - s1[starts]) ** 2 / length
        total = best[starts] + cost + BETA
        k = int(np.argmin(total))
        best[t], previous[t] = total[k], starts[k]
    bounds = [n]
    while bounds[-1] > 0:
        bounds.append(previous[bounds[-1]])
    return bounds[::-1]


# ---------- clean-up ----------


def absorb_short(segments: list[Segment], min_frames: int) -> list[Segment]:
    """A piece shorter than a real note joins the touching neighbour closest in pitch.

    Scoops, glides and the tail of a vibrato swing leave such pieces. Dropping
    them would leave a hole in the note; joining them keeps the note's full
    length, which the coach's timing feedback needs. A short piece with no
    touching neighbour stays and is judged by the caller's minimum length.
    """
    result = list(segments)
    while True:
        short = [i for i, s in enumerate(result) if s.end - s.first < min_frames and _touching(result, i)]
        if not short:
            return result
        i = min(short, key=lambda k: result[k].end - result[k].first)
        piece = result.pop(i)
        candidates = [j for j in (i - 1, i) if 0 <= j < len(result)
                      and (result[j].end == piece.first or result[j].first == piece.end)]
        j = min(candidates, key=lambda k: (abs(result[k].pitch - piece.pitch), -(result[k].end - result[k].first)))
        neighbour = result[j]
        result[j] = Segment(min(neighbour.first, piece.first), max(neighbour.end, piece.end),
                            neighbour.pitch, neighbour.cents_off)


# People slide into a phrase: a hum often rises several semitones over a few hundred
# ms before it settles. The quantizer cuts the slide into short pieces on the way.
# After silence, a run of pieces that glide (few steady frames) monotonically into
# a held note becomes part of that note, which then starts where the slide began.
# A pickup note is held, so it is steady and stays a note.
SLIDE_MAX_MS = 400.0
SLIDE_STEADY_MAX = 0.5  # a gliding piece has under this share of steady frames


def fold_slide_ins(segments: list[Segment], cents: np.ndarray, dt: float) -> list[Segment]:
    smooth = sliding_median(cents, frames(VIBRATO_WINDOW_MS, dt))
    rate = slope(smooth, dt)
    longest = frames(SLIDE_MAX_MS, dt)

    def steady(seg: Segment) -> float:
        r = rate[seg.first:seg.end]
        r = r[np.isfinite(r)]
        return float(np.mean(np.abs(r) < STABLE_SLOPE_CENTS_PER_S)) if len(r) else 0.0

    result: list[Segment] = []
    i = 0
    while i < len(segments):
        if i == 0 or segments[i - 1].end < segments[i].first:  # starts out of silence
            k = i
            while (k + 1 < len(segments) and segments[k].end == segments[k + 1].first
                   and steady(segments[k]) < SLIDE_STEADY_MAX and segments[k + 1].first - segments[i].first <= longest):
                k += 1
            steps = np.diff([seg.pitch for seg in segments[i:k + 1]])
            if k > i and steady(segments[k]) >= SLIDE_STEADY_MAX and (np.all(steps > 0) or np.all(steps < 0)):
                target = segments[k]
                result.append(Segment(segments[i].first, target.end, target.pitch, target.cents_off))
                i = k + 1
                continue
        result.append(segments[i])
        i += 1
    return result


# A short note an octave off both neighbours is the same harmonic lock, caught
# after segmentation (when it lasted too long for the curve-level fold).
OCTAVE_NOTE_MAX_MS = 200.0
OCTAVE_NOTE_SLACK = 2  # semitones: the melody may move a little around the octave error


def fold_octave_notes(segments: list[Segment], dt: float) -> list[Segment]:
    result = list(segments)
    longest = frames(OCTAVE_NOTE_MAX_MS, dt)
    for i in range(1, len(result) - 1):
        note, before, after = result[i], result[i - 1], result[i + 1]
        if note.end - note.first > longest:
            continue
        for sign in (1, -1):
            if all(abs(note.pitch - n.pitch - sign * 12) <= OCTAVE_NOTE_SLACK for n in (before, after)):
                result[i] = Segment(note.first, note.end, note.pitch - sign * 12, note.cents_off)
    return result


def _touching(segments: list[Segment], i: int) -> bool:
    return (i > 0 and segments[i - 1].end == segments[i].first) or \
        (i + 1 < len(segments) and segments[i + 1].first == segments[i].end)


# ---------- repeated notes ----------

# The pitch curve can't tell "da, da" on one pitch from one long "daa"; the
# loudness can. A dip this deep (prominence, in dB, against the louder side's
# neighbourhood) followed by a fresh attack starts a new note. Shallower wobble
# is vibrato's amplitude side or breath.
DIP_DB = 4.0
DIP_SMOOTH_MS = 20.0  # removes frame-to-frame RMS ripple without blurring a consonant


def split_at_dips(segments: list[Segment], cents: np.ndarray, rms_db: np.ndarray, dt: float,
                  min_frames: int) -> list[Segment]:
    """Splits each note at loudness dips; every piece must still be a real note long."""
    from scipy.signal import find_peaks

    window = frames(DIP_SMOOTH_MS, dt)
    envelope = np.convolve(rms_db, np.ones(window) / window, mode="same") if window > 1 else rms_db
    result: list[Segment] = []
    for seg in segments:
        local = envelope[seg.first:seg.end]
        dips, _ = find_peaks(-local, prominence=DIP_DB, distance=min_frames)
        cuts = [seg.first + d for d in dips]
        bounds = [seg.first] + cuts + [seg.end]
        if any(b - a < min_frames for a, b in zip(bounds[:-1], bounds[1:])):
            bounds = _keep_long_pieces(bounds, min_frames)
        if len(bounds) == 2:
            result.append(seg)
            continue
        pieces = [_segment(cents, a, b, 0, dt) for a, b in zip(bounds[:-1], bounds[1:])]
        result += [piece for piece in pieces if piece is not None]
    return result


def _keep_long_pieces(bounds: list[int], min_frames: int) -> list[int]:
    """Drops cuts that would leave a piece shorter than a note, nearest the edges first."""
    kept = [bounds[0]]
    for cut in bounds[1:-1]:
        if cut - kept[-1] >= min_frames and bounds[-1] - cut >= min_frames:
            kept.append(cut)
    return kept + [bounds[-1]]


# ---------- onsets ----------

# pYIN calls a note voiced only once its window holds a few clear periods, so on
# low notes voicing starts late (synthetic takes with exact onsets: +0 ms at E4,
# +18 ms an octave lower, +28 ms at C3). The loudness rises on time whatever the
# register. A note that starts out of silence begins where its loudness came
# within ATTACK_BELOW_DB of the note's own level, at most ATTACK_LOOKBACK_MS back.
ATTACK_BELOW_DB = 12.0
ATTACK_LOOKBACK_MS = 60.0


def onsets_from_loudness(segments: list[Segment], rms_db: np.ndarray, dt: float) -> list[Segment]:
    lookback = frames(ATTACK_LOOKBACK_MS, dt)
    result: list[Segment] = []
    for seg in segments:
        previous_end = result[-1].end if result else 0
        if seg.first == previous_end and result:
            result.append(seg)  # starts where another note ends: a pitch change, already placed
            continue
        level = float(np.median(rms_db[seg.first:seg.end]))
        first = seg.first
        earliest = max(previous_end, seg.first - lookback)
        while first - 1 >= earliest and rms_db[first - 1] >= level - ATTACK_BELOW_DB:
            first -= 1
        result.append(Segment(first, seg.end, seg.pitch, seg.cents_off))
    return result


# ---------- confidence ----------

# pYIN's voicing probability on clearly sung frames sits around 0.4-0.6, so
# a mean of this much counts as fully voiced.
FULL_VOICING_PROB = 0.5
# Pitch spread (median absolute deviation) at which a note counts as unsteady.
# ±50-cent vibrato has a MAD near 35 cents and should still be fairly confident.
UNSTEADY_MAD_CENTS = 100.0


def confidence(cents: np.ndarray, voiced_prob: np.ndarray) -> float:
    """Lets the coach say "couldn't hear that clearly" instead of "wrong"."""
    values = cents[np.isfinite(cents)]
    if values.size == 0:
        return 0.0
    voicing = min(1.0, float(np.mean(voiced_prob)) / FULL_VOICING_PROB)
    spread = float(np.median(np.abs(values - np.median(values))))
    steadiness = max(0.0, 1.0 - spread / UNSTEADY_MAD_CENTS)
    return voicing * steadiness


# ---------- whole take ----------


@dataclass
class TakeNotes:
    segments: list[Segment]
    tuning_offset_cents: float
    confidences: list[float]


def transcribe(track, min_note_ms: float, version: str = "v1", tuning: str = TUNING_GLOBAL) -> TakeNotes:
    """A tracking.PitchTrack in, notes on the semitone grid out (frame indexes).
    version picks the quantizer: v1 hysteresis, v2 optimal fit; the rest is shared.
    tuning: one offset for the take (global) or one that follows the singer's drift."""
    cents = fold_into_range(fold_octave_blips(track.cents(), track.dt))
    if tuning == TUNING_FOLLOW:
        drift = tuning_track(cents, track.dt)
        offset = float(np.median(drift))
        corrected = cents - drift
    else:
        offset = tuning_offset(cents, track.dt)
        corrected = cents - offset
    mask = voicing_mask(corrected, track.voiced_prob, track.rms_db, track.dt)
    segments = (quantize_v2 if version == "v2" else quantize)(corrected, mask, track.dt)
    segments = fold_octave_notes(segments, track.dt)
    segments = fold_slide_ins(segments, corrected, track.dt)
    min_frames = frames(min_note_ms, track.dt)
    segments = _merge_same_pitch(absorb_short(segments, min_frames))
    dip_db = track.dip_db if getattr(track, "dip_db", None) is not None else track.rms_db
    segments = split_at_dips(segments, corrected, dip_db, track.dt, min_frames)
    segments = onsets_from_loudness(segments, track.rms_db, track.dt)
    sure = [confidence(corrected[s.first:s.end], track.voiced_prob[s.first:s.end]) for s in segments]
    return TakeNotes(segments, offset, sure)
