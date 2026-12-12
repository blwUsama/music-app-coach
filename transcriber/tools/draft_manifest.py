"""Draft takes/manifest.json from unlabelled recordings, for a human to check.

  .venv/Scripts/python tools/draft_manifest.py takes/beat-it.ref takes/inbox/*.wav --pickup 0.5

Every entry it writes is marked provisional. What it guesses, and how:
- Passes: stretches of sound split by silences longer than PASS_GAP_S.
- Mode: whistle when the median pitch is above WHISTLE_MIN_HZ; otherwise hum or
  sing from how much energy sits above BRIGHT_HZ (a closed mouth cuts it).
- Bars: the first 8 bars or the whole reference, whichever the current
  pipeline matches with fewer errors. A pass that matches neither well is
  written with "skip": true so it doesn't pollute the scores.
Never overwrites a manifest: writes takes/manifest.draft.json if one exists.
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

SAMPLE_RATE = 16000
HOP = 160  # 10 ms, the same grid as the pitch tracker
FRAME = 1024

NOISE_PERCENTILE = 10  # the room's noise floor
LOUD_PERCENTILE = 95  # the take's loud level
ACTIVE_SHARE = 0.4  # sound above floor + this share of (loud - floor); adapts to noisy rooms
PASS_GAP_S = 1.2  # silences longer than this separate passes
MIN_PASS_S = 4.0  # shorter stretches are count-ins, coughs or noise
PASS_PAD_S = 0.3  # widen each window so the first and last notes aren't clipped

WHISTLE_MIN_HZ = 700.0  # whistling sits around 1-2 kHz; a voice's strongest harmonic rarely does
WHISTLE_MIN_PEAK_SHARE = 0.3  # a whistle is one sine: its strongest bin holds much of the energy
BRIGHT_HZ = 1500.0
HUM_MAX_BRIGHTNESS = 0.04  # share of energy above BRIGHT_HZ; humming sits far below singing
SKIP_ERROR_RATE = 0.9  # a pass with more errors than this per note is probably another tune
BAR_CHOICES = (8, None)  # first 8 bars, or the whole reference


def passes(audio: np.ndarray) -> list[tuple[float, float]]:
    import librosa

    rms = librosa.feature.rms(y=audio, frame_length=FRAME, hop_length=HOP)[0]
    db = 20 * np.log10(np.maximum(rms, 1e-9))
    floor, loud = np.percentile(db, NOISE_PERCENTILE), np.percentile(db, LOUD_PERCENTILE)
    active = db > floor + ACTIVE_SHARE * (loud - floor)
    dt = HOP / SAMPLE_RATE
    spans: list[list[float]] = []
    for i in np.flatnonzero(active):
        t = i * dt
        if spans and t - spans[-1][1] <= PASS_GAP_S:
            spans[-1][1] = t + dt
        else:
            spans.append([t, t + dt])
    end = len(audio) / SAMPLE_RATE
    return [(max(0.0, a - PASS_PAD_S), min(end, b + PASS_PAD_S)) for a, b in spans if b - a >= MIN_PASS_S]


def guess_mode(segment: np.ndarray) -> tuple[str, float, float]:
    """Mode from the loud frames' strongest spectral peak (median Hz) and brightness."""
    import librosa

    spectrum = np.abs(librosa.stft(segment, n_fft=FRAME, hop_length=HOP)) ** 2
    freqs = librosa.fft_frequencies(sr=SAMPLE_RATE, n_fft=FRAME)
    energy = spectrum.sum(axis=0)
    loud = energy > np.percentile(energy, 50)
    peaks = spectrum[:, loud]
    median_hz = float(np.median(freqs[peaks.argmax(axis=0)]))
    peak_share = float(np.median(peaks.max(axis=0) / np.maximum(peaks.sum(axis=0), 1e-12)))
    voiced = spectrum[:, loud]
    brightness = float(voiced[freqs >= BRIGHT_HZ].sum() / max(voiced.sum(), 1e-12))
    if median_hz >= WHISTLE_MIN_HZ and peak_share >= WHISTLE_MIN_PEAK_SHARE:
        return "whistle", median_hz, brightness
    return ("hum" if brightness < HUM_MAX_BRIGHTNESS else "sing"), median_hz, brightness


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("reference")
    parser.add_argument("takes", nargs="+")
    parser.add_argument("--pickup", type=float, default=0)
    parser.add_argument("--singer", default="usama")
    parser.add_argument("--out", default="takes/manifest.json")
    args = parser.parse_args()

    import librosa

    from compare import compare, error_rate, load_reference, summarize
    from tools.compare_take import Transcriber
    import pipeline

    out = Path(args.out)
    if out.exists():
        out = out.with_name(out.stem + ".draft.json")
    folder = out.parent.resolve()
    reference = load_reference(Path(args.reference).read_text(encoding="utf-8"))
    transcriber = Transcriber(pipeline.Settings())
    entries = []
    for take in args.takes:
        path = Path(take)
        audio, _ = librosa.load(str(path), sr=SAMPLE_RATE, mono=True)
        heard, _ = transcriber.heard(path)
        found = passes(audio)
        if not found:
            entries.append({"file": _rel(path, folder), "ref": _rel(Path(args.reference), folder), "skip": True,
                            "provisional": True, "notes": "no pass found: near-silent or too short"})
        for a, b in found:
            mode, median_hz, brightness = guess_mode(audio[int(a * SAMPLE_RATE):int(b * SAMPLE_RATE)])
            window = [h for h in heard if a <= h.time < b]
            best = None
            for bars in BAR_CHOICES:
                ref = [r for r in reference if bars is None or r.bar(4, args.pickup) <= bars]
                rate = error_rate(summarize(compare(ref, window))) if window else 1.0
                if best is None or rate < best[1]:
                    best = (bars, rate)
            entry = {"file": _rel(path, folder), "ref": _rel(Path(args.reference), folder), "mode": mode,
                     "bars": best[0], "pickup": args.pickup, "from_s": round(a, 1), "to_s": round(b, 1),
                     "singer": args.singer, "provisional": True,
                     "notes": f"guessed: median {median_hz:.0f} Hz, brightness {brightness:.3f}, "
                              f"v0 err {100 * best[1]:.0f}% on {best[0] or 'all'} bars"}
            if best[1] > SKIP_ERROR_RATE:
                entry["skip"] = True
                entry["notes"] += "; skipped: matches the reference poorly (another tune?)"
            entries.append(entry)
            print(f"{path.name} {a:5.1f}-{b:5.1f} s  {mode:7} {entry['notes']}")
    out.write_text("[\n" + ",\n".join("  " + json.dumps(e) for e in entries) + "\n]\n", encoding="utf-8")
    print(f"wrote {out} ({len(entries)} entries)")


def _rel(path: Path, folder: Path) -> str:
    try:
        return path.resolve().relative_to(folder).as_posix()
    except ValueError:
        return path.resolve().as_posix()


if __name__ == "__main__":
    main()
