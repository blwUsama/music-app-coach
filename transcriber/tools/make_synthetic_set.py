"""Render the standard synthetic test set into takes/synthetic/ (git-ignored).

  .venv/Scripts/python tools/make_synthetic_set.py

Each seed song in one variant per difficulty the plan names (vibrato, scoops,
detuning, legato repeats, a low voice, humming), so a failure points at its cause.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SONGS = ["ode-to-joy", "twinkle-twinkle", "c-major-scale"]
VARIANTS = {
    "plain": [],  # the original plucked tone, as v0 was tuned on
    "voice": ["--voice"],
    "vibrato": ["--voice", "--vibrato", "60"],
    "scoop": ["--voice", "--scoop", "150"],
    "flat": ["--voice", "--detune", "-35"],
    "legato": ["--voice", "--legato"],
    "low": ["--voice", "--transpose", "-17"],
    "hum": ["--voice", "--hum", "--transpose", "-12", "--vibrato", "30"],
    "hard": ["--voice", "--legato", "--vibrato", "50", "--scoop", "120", "--detune", "25", "--transpose", "-12"],
    # Repeats on one pitch, the way people hum and sing them for the coach.
    "hm-repeats": ["--voice", "--hum", "--legato", "--transpose", "-12", "--vibrato", "20",
                   "--repeat-dip-db", "4", "--repeat-dip-ms", "60", "--repeat-dip-cents", "30"],
    "da-da": ["--voice", "--legato", "--syllable", "da", "--transpose", "-12", "--vibrato", "20"],
    # Held notes whose loudness pulses with a wide vibrato: must not be split.
    "vibrato-tremolo": ["--voice", "--vibrato", "60", "--tremolo", "8", "--transpose", "-12"],
    # A slow slide (4 semitones, 300 ms) into each phrase, as hums often start.
    "slide-in": ["--voice", "--hum", "--transpose", "-12", "--vibrato", "20", "--scoop", "400", "--scoop-ms", "300",
                 "--scoop-after-rests"],
    # A high voice (C5-C6), sung and hummed: must stay in the voice range, not be taken for whistling.
    "high": ["--voice", "--transpose", "12", "--vibrato", "40"],
    "high-hum": ["--voice", "--hum", "--transpose", "12", "--vibrato", "30"],
    # Going flat by 120 cents over the take, from 30 cents sharp: one offset for the
    # whole take puts the start or the end on the wrong side of a semitone.
    "drift": ["--voice", "--hum", "--transpose", "-12", "--vibrato", "20", "--detune", "30", "--drift", "-120"],
}


def main() -> None:
    out = ROOT / "takes" / "synthetic"
    out.mkdir(parents=True, exist_ok=True)
    for song in SONGS:
        for name, flags in VARIANTS.items():
            target = out / f"{song}-{name}.wav"
            subprocess.run([sys.executable, str(ROOT / "tools" / "make_take.py"),
                            str(ROOT.parent / "songs" / f"{song}.mid"), str(target), *flags], check=True)


if __name__ == "__main__":
    main()
