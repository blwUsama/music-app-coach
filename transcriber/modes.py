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


# ---------- per-stretch detection ----------
# One take may hum a verse and whistle the next, often without a pause between.
# Deciding once per take tracks the whistle in the voice range, where it comes out
# two octaves low. So auto mode labels every half second from the 2 s windows
# around it, smooths away flips too short to be a change of mode, and puts each
# border at the quietest moment nearby.

WINDOW_S = 2.0
STEP_S = 0.5
MIN_REGION_S = 2.0  # a stretch of one mode shorter than this is noise in the labels
SILENT_WINDOW_DB = 35.0  # a window whose loudest frame is this far under the take's loud level is silence
BORDER_SEARCH_S = 0.75  # move a border to the quietest frame within this distance


def regions(audio, sample_rate: int) -> list[tuple[float, float, str]]:
    """(start_s, end_s, VOICE or WHISTLE) covering the whole take, one entry per change of mode."""
    import librosa
    import numpy as np

    total = len(audio) / sample_rate
    rms = librosa.feature.rms(y=audio, frame_length=DETECT_FRAME, hop_length=DETECT_HOP)[0]
    db = 20 * np.log10(np.maximum(rms, 1e-10))
    hop_s = DETECT_HOP / sample_rate
    loud_level = np.percentile(db, 95)
    slots = max(1, int(np.ceil(total / STEP_S)))
    votes = [[] for _ in range(slots)]
    for k in range(slots):
        start = max(0.0, k * STEP_S + STEP_S / 2 - WINDOW_S / 2)
        end = min(total, start + WINDOW_S)
        frames_in = db[int(start / hop_s):int(end / hop_s) + 1]
        if not len(frames_in) or frames_in.max() < loud_level - SILENT_WINDOW_DB:
            continue
        label = detect(audio[int(start * sample_rate):int(end * sample_rate)], sample_rate)
        for j in range(int(start / STEP_S), min(slots, int(np.ceil(end / STEP_S)))):
            votes[j].append(label)
    labels = [max(set(v), key=v.count) if v else None for v in votes]
    known = [k for k, label in enumerate(labels) if label]
    if not known:
        return [(0.0, total, detect(audio, sample_rate))]
    labels = [label or labels[min(known, key=lambda j: abs(j - k))] for k, label in enumerate(labels)]
    # Runs of one label; a run too short to be a change of mode joins its longer neighbour.
    shortest = int(round(MIN_REGION_S / STEP_S))
    while True:
        runs = []
        for k, label in enumerate(labels):
            if runs and runs[-1][2] == label:
                runs[-1][1] = k + 1
            else:
                runs.append([k, k + 1, label])
        short = [r for r in runs if r[1] - r[0] < shortest]
        if len(runs) == 1 or not short:
            break
        a, b, _ = min(short, key=lambda r: r[1] - r[0])
        i = runs.index([a, b, labels[a]])
        neighbours = [runs[j] for j in (i - 1, i + 1) if 0 <= j < len(runs)]
        fill = max(neighbours, key=lambda r: r[1] - r[0])[2]
        labels[a:b] = [fill] * (b - a)
    result = []
    for k, (a, b, label) in enumerate(runs):
        start = 0.0 if k == 0 else result[-1][1]
        end = total if k == len(runs) - 1 else _quietest(db, b * STEP_S, hop_s)
        result.append((start, end, label))
    return result


def _quietest(db, around_s: float, hop_s: float) -> float:
    import numpy as np

    lo = max(0, int((around_s - BORDER_SEARCH_S) / hop_s))
    hi = min(len(db), int((around_s + BORDER_SEARCH_S) / hop_s) + 1)
    return (lo + int(np.argmin(db[lo:hi]))) * hop_s
