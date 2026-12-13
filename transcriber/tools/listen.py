"""Hear a transcription: your recording in the left ear, the notes as tones in the right.

  .venv/Scripts/python tools/listen.py takes/inbox/20261213-055232-528.wav --engines basic-pitch,pyin

Writes takes/listen/<name>-<engine>.wav per engine. The ear catches what no score
does yet (is that the song?), so an A/B between engines is a 30-second check.
Low hums are played an octave up, where a plain tone is easier to follow.
"""

import argparse
import os
import sys
from pathlib import Path

import numpy as np

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

SAMPLE_RATE = 22050
TONE_GAIN = 0.3
SECOND_HARMONIC = 0.3  # a little brightness so the pitch is easy to place
ATTACK_S = 0.01
RELEASE_S = 0.03
LOW_VOICE_MIDI = 55  # takes centred below this (G3) are played an octave up
OUT_DIR = Path(__file__).resolve().parent.parent / "takes" / "listen"


def render(notes, seconds: float, shift: int) -> np.ndarray:
    """notes: objects with pitch, start, duration (seconds)."""
    y = np.zeros(int((seconds + 1) * SAMPLE_RATE))
    for n in notes:
        hz = 440 * 2 ** ((n.pitch + shift - 69) / 12)
        t = np.arange(int(n.duration * SAMPLE_RATE)) / SAMPLE_RATE
        if not len(t):
            continue
        envelope = np.minimum(1, np.minimum(t / ATTACK_S, (t[-1] - t) / RELEASE_S))
        k = int(n.start * SAMPLE_RATE)
        part = TONE_GAIN * envelope * (np.sin(2 * np.pi * hz * t) + SECOND_HARMONIC * np.sin(4 * np.pi * hz * t))
        y[k:k + len(part)] += part[: max(0, len(y) - k)]
    return y


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("takes", nargs="+")
    parser.add_argument("--engines", default="basic-pitch,pyin")
    parser.add_argument("--mode", default="auto")
    parser.add_argument("--tuning", default="global", help="global or follow (the singer's drift)")
    parser.add_argument("--out", default=str(OUT_DIR))
    args = parser.parse_args()

    import librosa
    import soundfile

    import pipeline

    engines = args.engines.split(",")
    model = None
    if pipeline.BASIC_PITCH in engines:
        from basic_pitch import ICASSP_2022_MODEL_PATH
        from basic_pitch.inference import Model

        model = Model(ICASSP_2022_MODEL_PATH)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for take in args.takes:
        path = Path(take)
        seconds = soundfile.info(str(path)).duration
        voice, _ = librosa.load(str(path), sr=SAMPLE_RATE, mono=True)
        voice = 0.8 * voice / max(1e-9, float(np.abs(voice).max()))
        for engine in engines:
            result = pipeline.transcribe(str(path), model, seconds, pipeline.Settings(engine=engine, mode=args.mode, tuning=args.tuning))
            notes = [type("N", (), {"pitch": n.pitch, "start": n.start, "duration": n.duration}) for n in result.notes]
            centre = float(np.median([n.pitch for n in notes])) if notes else 60
            tones = render(notes, seconds, 12 if centre < LOW_VOICE_MIDI else 0)
            stereo = np.zeros((len(tones), 2))
            stereo[: len(voice), 0] = voice[: len(tones)]
            stereo[:, 1] = tones
            target = out / f"{path.stem}-{engine}{'-follow' if args.tuning == 'follow' else ''}.wav"
            soundfile.write(str(target), stereo, SAMPLE_RATE)
            print(f"{target}  ({len(notes)} notes)")


if __name__ == "__main__":
    main()
