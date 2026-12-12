"""Input modes and the pitch range each one is tracked in.

A narrow range per mode is the cheapest octave-error defence there is: the
tracker cannot lock onto a pitch it isn't allowed to report. Humming and
singing share one voice range; whistling sits about two octaves higher.
"""

VOICE = "voice"
WHISTLE = "whistle"
AUTO = "auto"

RANGES_HZ = {
    VOICE: (65.0, 1050.0),  # C2 (low male hum) to C6 (high soprano)
    WHISTLE: (500.0, 4000.0),
}

# Names a request or manifest may use, and the range family each belongs to.
ALIASES = {"hum": VOICE, "sing": VOICE, "voice": VOICE, "whistle": WHISTLE, AUTO: AUTO}


def family(mode: str) -> str:
    try:
        return ALIASES[mode.lower()]
    except KeyError:
        raise ValueError(f"Unknown mode {mode!r}; use one of {sorted(ALIASES)}") from None


# ---------- auto-detection ----------
# A whistle is close to one sine between about 0.7 and 3 kHz: its strongest
# spectral bin is high and holds a large share of the frame's energy. A voice's
# strongest bin is a low harmonic or a vowel formant, with energy spread over
# many harmonics. Looking at the spectrum avoids running a pitch tracker twice.

WHISTLE_MIN_HZ = 700.0
WHISTLE_MIN_PEAK_SHARE = 0.3
DETECT_FRAME = 1024
DETECT_HOP = 160
LOUD_FRAME_PERCENTILE = 50  # judge only the louder half of frames: silence has no mode


def spectral_evidence(audio, sample_rate: int) -> tuple[float, float]:
    """(median strongest-bin Hz, median share of energy in that bin) over the loud frames."""
    import librosa
    import numpy as np

    spectrum = np.abs(librosa.stft(audio, n_fft=DETECT_FRAME, hop_length=DETECT_HOP)) ** 2
    freqs = librosa.fft_frequencies(sr=sample_rate, n_fft=DETECT_FRAME)
    energy = spectrum.sum(axis=0)
    loud = spectrum[:, energy > np.percentile(energy, LOUD_FRAME_PERCENTILE)]
    if loud.shape[1] == 0:
        return 0.0, 0.0
    peak_hz = float(np.median(freqs[loud.argmax(axis=0)]))
    peak_share = float(np.median(loud.max(axis=0) / np.maximum(loud.sum(axis=0), 1e-12)))
    return peak_hz, peak_share


def detect(audio, sample_rate: int) -> str:
    """VOICE or WHISTLE for a whole take."""
    peak_hz, peak_share = spectral_evidence(audio, sample_rate)
    return WHISTLE if peak_hz >= WHISTLE_MIN_HZ and peak_share >= WHISTLE_MIN_PEAK_SHARE else VOICE
