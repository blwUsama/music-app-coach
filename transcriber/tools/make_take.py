"""Render a MIDI song to a WAV "take", optionally with deliberate mistakes.

Gives the transcriber and the coach repeatable input without a microphone.

  .venv/Scripts/python tools/make_take.py ../songs/ode-to-joy.mid take.wav \
      --start 1.0 --wrong 5 --skip 9 --late 12:0.25 --rate 1.0
"""

import argparse

import numpy as np
import pretty_midi
import soundfile

SAMPLE_RATE = 22050


def tone(frequency: float, seconds: float, velocity: float) -> np.ndarray:
    """A plucked, piano-like tone: a few harmonics with exponential decay."""
    t = np.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE
    wave = sum(np.sin(2 * np.pi * frequency * k * t) / k ** 1.5 for k in range(1, 6))
    envelope = np.exp(-3.0 * t) * np.minimum(1, t / 0.005)          # fast attack, decay
    release = np.minimum(1, (seconds - t) / 0.03).clip(0, 1)          # click-free end
    return 0.25 * velocity * wave * envelope * release


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("midi")
    parser.add_argument("out")
    parser.add_argument("--start", type=float, default=1.0, help="silence before beat 0, seconds")
    parser.add_argument("--rate", type=float, default=1.0, help="playback speed, 0.8 = 80 %%")
    parser.add_argument("--wrong", type=int, action="append", default=[], help="note index to play a semitone high")
    parser.add_argument("--skip", type=int, action="append", default=[], help="note index to leave out")
    parser.add_argument("--late", action="append", default=[], help="INDEX:SECONDS to delay one note and everything after it")
    args = parser.parse_args()

    notes = sorted(pretty_midi.PrettyMIDI(args.midi).instruments[0].notes, key=lambda n: n.start)
    delays = {int(i): float(s) for i, s in (item.split(":") for item in args.late)}

    total = args.start + notes[-1].end / args.rate + 1.0 + sum(delays.values())
    audio = np.zeros(int(total * SAMPLE_RATE))
    shift = 0.0
    for index, note in enumerate(notes):
        shift += delays.get(index, 0.0)
        if index in args.skip:
            continue
        pitch = note.pitch + (1 if index in args.wrong else 0)
        start = args.start + note.start / args.rate + shift
        length = (note.end - note.start) / args.rate
        samples = tone(pretty_midi.note_number_to_hz(pitch), length * 0.95, note.velocity / 127)
        begin = int(start * SAMPLE_RATE)
        audio[begin:begin + len(samples)] += samples

    soundfile.write(args.out, audio / max(1e-9, np.abs(audio).max()) * 0.8, SAMPLE_RATE, subtype="PCM_16")
    print(f"wrote {args.out}: {len(notes)} notes, {total:.1f} s")


if __name__ == "__main__":
    main()
