"""Job 1 of the transcriber: per-frame pitch and how sure we are that a voice is on.

Every tracker returns a PitchTrack on the same 10 ms grid, so the segmenter
(job 2, segment.py) never knows which tracker made it and trackers can be swapped.
Loudness rides along on the same grid because the segmenter needs it to split
repeated notes, which the pitch curve alone cannot.
"""

from dataclasses import dataclass

import numpy as np

SAMPLE_RATE = 16000  # 8 kHz Nyquist covers whistling (up to ~4 kHz) with room to spare
HOP = 160  # 10 ms frames
FRAME = 1024  # 64 ms: two periods of the lowest voice we track (65 Hz is 15 ms)
PYIN_RESOLUTION = 0.2  # semitones per pitch bin; 0.1 is 4x slower (19 s vs 5 s on a 48 s take)
LOUDNESS_FLOOR_DB = -100.0  # digital silence, instead of -inf


@dataclass
class PitchTrack:
    times: np.ndarray  # seconds, frame centres
    f0_hz: np.ndarray  # NaN where unvoiced
    voiced_prob: np.ndarray  # 0..1
    rms_db: np.ndarray  # loudness, dB re full scale

    @property
    def dt(self) -> float:
        return HOP / SAMPLE_RATE

    def cents(self, reference_hz: float = 440.0 * 2 ** (-69 / 12)) -> np.ndarray:
        """Pitch in cents above MIDI 0, so cents / 100 is a MIDI number. NaN where unvoiced."""
        with np.errstate(invalid="ignore", divide="ignore"):
            return 1200 * np.log2(self.f0_hz / reference_hz)


def load(path: str) -> np.ndarray:
    import librosa

    audio, _ = librosa.load(path, sr=SAMPLE_RATE, mono=True)
    return audio


def loudness_db(audio: np.ndarray, frames: int) -> np.ndarray:
    import librosa

    rms = librosa.feature.rms(y=audio, frame_length=FRAME, hop_length=HOP, center=True)[0]
    db = 20 * np.log10(np.maximum(rms, 10 ** (LOUDNESS_FLOOR_DB / 20)))
    return _fit(db, frames, LOUDNESS_FLOOR_DB)


def track_pyin(audio: np.ndarray, fmin_hz: float, fmax_hz: float) -> PitchTrack:
    """librosa pYIN: classic DSP with its own HMM smoothing; handles any timbre."""
    import librosa

    if len(audio) < FRAME:
        audio = np.pad(audio, (0, FRAME - len(audio)))
    f0, _, voiced_prob = librosa.pyin(audio, fmin=fmin_hz, fmax=fmax_hz, sr=SAMPLE_RATE,
                                      frame_length=FRAME, hop_length=HOP, resolution=PYIN_RESOLUTION)
    times = librosa.times_like(f0, sr=SAMPLE_RATE, hop_length=HOP)
    return PitchTrack(times, f0.astype(float), np.nan_to_num(voiced_prob), loudness_db(audio, len(f0)))


def _fit(values: np.ndarray, frames: int, fill: float) -> np.ndarray:
    if len(values) >= frames:
        return values[:frames]
    return np.concatenate([values, np.full(frames - len(values), fill)])
