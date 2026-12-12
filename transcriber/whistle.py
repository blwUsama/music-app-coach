"""Whistle transcription with pYIN.

Basic Pitch misses most of a whistled melody (a near-pure, high tone): in our
Beat It takes it found 11 of 42 notes. librosa's pYIN tracks it well. It is
only run on stretches where Basic Pitch heard high notes, with a narrow pitch
range, which keeps it fast (about 0.5 s per 15 s of whistling).

The note-making functions are pure (numpy arrays in, Notes out) so they can be
tested without audio.
"""

import numpy as np

from cleanup import Note

# Basic Pitch notes at or above this (E5, 659 Hz) mark a stretch as whistled.
# Humming sits around E3; even sopranos rarely hold notes this high.
HIGH_PITCH = 76
REGION_PAD_S = 1.0  # Basic Pitch misses whistled notes, so look around the ones it found
REGION_JOIN_S = 3.0  # and bridge the gaps between them

PYIN_FMIN_HZ = 400.0
PYIN_FMAX_HZ = 2500.0
HOP = 512  # 23 ms at 22 050 Hz
FRAME = 2048
RESOLUTION = 0.2  # semitones per pitch bin; 0.1 is 4x slower for no gain here

HOLD_S = 0.12  # a new pitch must last this long to start a new note (ignores wobble)
MIN_NOTE_S = 0.06
SMOOTH_FRAMES = 5


def high_regions(notes: list[Note], duration_s: float) -> list[tuple[float, float]]:
    """Time ranges (seconds) to re-transcribe as whistling."""
    spans = sorted((max(0.0, n.start - REGION_PAD_S), min(duration_s, n.end + REGION_PAD_S))
                   for n in notes if n.pitch >= HIGH_PITCH)
    regions: list[list[float]] = []
    for start, end in spans:
        if regions and start - regions[-1][1] <= REGION_JOIN_S:
            regions[-1][1] = max(regions[-1][1], end)
        else:
            regions.append([start, end])
    return [(a, b) for a, b in regions]


def replace_regions(notes: list[Note], regions: list[tuple[float, float]], replacements: list[Note]) -> list[Note]:
    """Drops the notes that start inside a region and adds the replacements, in time order."""
    kept = [n for n in notes if not any(a <= n.start < b for a, b in regions)]
    return sorted(kept + replacements, key=lambda n: (n.start, n.pitch))


def tuning_offset(midi: np.ndarray) -> float:
    """How far the take sits off the semitone grid, -0.5..0.5 (circular mean of the fractions)."""
    if midi.size == 0:
        return 0.0
    angles = 2 * np.pi * (midi - np.round(midi))
    return float(np.angle(np.mean(np.exp(1j * angles))) / (2 * np.pi))


def track_to_notes(f0: np.ndarray, voiced_prob: np.ndarray, onset_frames: set[int], dt: float,
                   start_s: float = 0.0) -> list[Note]:
    """Turns a pitch track (Hz per frame, NaN = unvoiced) into notes.

    - Corrects the take's overall tuning, then median-smooths the pitch.
    - A note changes pitch only when the new pitch lasts HOLD_S (wobble is ignored).
    - An onset (a new attack) starts a new note even on the same pitch, so
      repeated notes stay separate. A short unvoiced gap ends a note.
    """
    from scipy.signal import medfilt

    voiced = ~np.isnan(f0)
    midi = np.full(f0.shape, np.nan)
    midi[voiced] = 69 + 12 * np.log2(f0[voiced] / 440)
    midi = midi - tuning_offset(midi[voiced])
    if SMOOTH_FRAMES > 1 and voiced.any():
        smoothed = medfilt(np.where(voiced, midi, 0.0), SMOOTH_FRAMES)
        midi = np.where(voiced, smoothed, np.nan)
    rounded = np.where(voiced, np.round(midi), np.nan)
    hold = max(2, round(HOLD_S / dt))

    notes: list[Note] = []
    current: list | None = None  # [pitch, first frame, last frame]
    pending: list | None = None  # [pitch, first frame, frames seen]

    def close(last: int) -> None:
        nonlocal current
        if current is not None:
            first = current[1]
            if (last + 1 - first) * dt >= MIN_NOTE_S:
                pitch = int(np.round(np.nanmedian(midi[first:last + 1])))
                amplitude = float(np.nanmean(voiced_prob[first:last + 1]))
                notes.append(Note(pitch, start_s + first * dt, start_s + (last + 1) * dt, round(amplitude, 3)))
        current = None

    for i in range(len(rounded)):
        if np.isnan(rounded[i]):
            if current is not None and i - current[2] > 2:
                close(current[2])
            pending = None
            continue
        pitch = int(rounded[i])
        if current is None:
            current = [pitch, i, i]
        elif i in onset_frames and i - current[1] > 4:
            close(i - 1)
            current, pending = [pitch, i, i], None
        elif pitch == current[0]:
            current[2], pending = i, None
        else:
            pending = [pitch, i, 1] if pending is None or pending[0] != pitch else [pitch, pending[1], pending[2] + 1]
            if pending[2] >= hold:
                close(pending[1] - 1)
                current, pending = [pitch, pending[1], i], None
    if current is not None:
        close(current[2])
    return notes


def transcribe_region(audio: np.ndarray, sr: int, start_s: float, end_s: float) -> list[Note]:
    """pYIN on one stretch of audio (mono float samples)."""
    import librosa

    segment = audio[int(start_s * sr):int(end_s * sr)]
    if len(segment) < FRAME:
        return []
    f0, _, voiced_prob = librosa.pyin(segment, fmin=PYIN_FMIN_HZ, fmax=PYIN_FMAX_HZ, sr=sr,
                                      frame_length=FRAME, hop_length=HOP, resolution=RESOLUTION)
    onsets = librosa.onset.onset_detect(y=segment, sr=sr, hop_length=HOP, units="frames")
    return track_to_notes(f0, voiced_prob, set(onsets.tolist()), HOP / sr, start_s)
