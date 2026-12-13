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
# A second, sharper loudness curve, only for finding the dip between two notes on
# one pitch: the 64 ms window shrinks a 10 dB, 50 ms "hm-hm" dip to 2.6 dB, under
# any safe threshold. 32 ms shows it at 5 dB and still spans two periods of the
# lowest voice (65 Hz); 25 ms shows more but splits an 8 dB vibrato tremolo too.
DIP_FRAME = 512


@dataclass
class PitchTrack:
    times: np.ndarray  # seconds, frame centres
    f0_hz: np.ndarray  # NaN where unvoiced
    voiced_prob: np.ndarray  # 0..1
    rms_db: np.ndarray  # loudness, dB re full scale
    dip_db: np.ndarray | None = None  # sharper loudness (DIP_FRAME), for splitting repeats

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


def loudness_db(audio: np.ndarray, frames: int, frame_length: int = FRAME) -> np.ndarray:
    import librosa

    rms = librosa.feature.rms(y=audio, frame_length=frame_length, hop_length=HOP, center=True)[0]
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
    return PitchTrack(times, f0.astype(float), np.nan_to_num(voiced_prob), loudness_db(audio, len(f0)),
                      loudness_db(audio, len(f0), DIP_FRAME))


def _fit(values: np.ndarray, frames: int, fill: float) -> np.ndarray:
    if len(values) >= frames:
        return values[:frames]
    return np.concatenate([values, np.full(frames - len(values), fill)])


# ---------- CREPE (pretrained neural net, torchcrepe) ----------

# CREPE always reports a pitch; its periodicity (0..1) says how sure it is that
# something periodic is there. Below this (after a short median), the frame is
# called unvoiced, mirroring what pYIN decides on its own.
CREPE_VOICED_PERIODICITY = 0.5
CREPE_PERIODICITY_SMOOTH_FRAMES = 3
CREPE_BATCH = 2048
# On this laptop's CPU, 15 s of audio: tiny 1.7 s with weighted argmax, 7.3 s with
# Viterbi; full 54 s either way. Only tiny + argmax fits a live request; the
# segmenter does the smoothing Viterbi would.
CREPE_MODEL = "tiny"
CREPE_DECODER = "weighted_argmax"


def track_crepe(audio: np.ndarray, fmin_hz: float, fmax_hz: float, model: str = CREPE_MODEL,
                decoder: str = CREPE_DECODER) -> PitchTrack:
    """torchcrepe: a pretrained network, trained on singing and instruments."""
    import torch
    import torchcrepe

    if len(audio) < FRAME:
        audio = np.pad(audio, (0, FRAME - len(audio)))
    with torch.no_grad():
        f0, periodicity = torchcrepe.predict(
            torch.tensor(audio, dtype=torch.float32)[None], SAMPLE_RATE, HOP, fmin_hz, fmax_hz, model,
            decoder=getattr(torchcrepe.decode, decoder), return_periodicity=True, batch_size=CREPE_BATCH, device="cpu")
        periodicity = torchcrepe.filter.median(periodicity, CREPE_PERIODICITY_SMOOTH_FRAMES)
    f0 = f0[0].numpy().astype(float)
    periodicity = periodicity[0].numpy().astype(float)
    f0[periodicity < CREPE_VOICED_PERIODICITY] = np.nan
    times = np.arange(len(f0)) * HOP / SAMPLE_RATE
    return PitchTrack(times, f0, periodicity, loudness_db(audio, len(f0)), loudness_db(audio, len(f0), DIP_FRAME))
