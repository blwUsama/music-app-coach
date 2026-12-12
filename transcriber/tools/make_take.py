"""Render a MIDI song to a WAV "take", optionally with deliberate mistakes.

Gives the transcriber and the coach repeatable input without a microphone.

  .venv/Scripts/python tools/make_take.py ../songs/ode-to-joy.mid take.wav \
      --start 1.0 --wrong 5 --skip 9 --late 12:0.25 --rate 1.0

--voice renders a sung-like tone from a continuous pitch curve instead of a
plucked one, with the things that make voice hard to transcribe:

  .venv/Scripts/python tools/make_take.py ../songs/ode-to-joy.mid take.wav --voice \
      --vibrato 50 --scoop 150 --detune -30 --legato --transpose -12

Every take also gets <out>.truth.json: each note's exact pitch, start and end
as rendered (after mistakes), for tools/score_truth.py.
"""

import argparse
import json
from pathlib import Path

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


# ---------- voice-like rendering ----------

VOICE_HARMONICS = 12
HUM_HARMONICS = 4  # a closed mouth passes little above the first few harmonics
VOICE_ATTACK_S = 0.04
VOICE_RELEASE_S = 0.04
VIBRATO_HZ = 5.5
VIBRATO_ONSET_S = 0.2  # singers start vibrato a moment into a held note
SCOOP_S = 0.08
GLIDE_S = 0.04  # legato: pitch slides this long into the next note
REPEAT_DIP_DB = 10.0  # legato repeated notes: loudness dip, no silence (a soft "d")
REPEAT_DIP_S = 0.05
DETACHED_SHARE = 0.9  # detached notes sound for this share of their length


def render_voice(events: list[tuple[int, float, float, float]], total_s: float, vibrato_cents: float,
                 scoop_cents: float, detune_cents: float, legato: bool, hum: bool) -> np.ndarray:
    """events: (midi, start_s, end_s, velocity). Pitch and loudness are drawn as
    curves first and turned into sound once, so glides and vibrato are smooth."""
    n = int(total_s * SAMPLE_RATE)
    t = np.arange(n) / SAMPLE_RATE
    cents = np.full(n, np.nan)
    gain = np.zeros(n)
    for i, (midi, start, end, velocity) in enumerate(events):
        sounding_end = end if legato else start + (end - start) * DETACHED_SHARE
        a, b = int(start * SAMPLE_RATE), min(n, int(sounding_end * SAMPLE_RATE))
        local = t[a:b] - start
        target = midi * 100.0 + detune_cents
        curve = np.full(b - a, target)
        if scoop_cents:
            ramp = local < SCOOP_S
            curve[ramp] -= scoop_cents * (1 - local[ramp] / SCOOP_S)
        if vibrato_cents:
            depth = np.clip((local - VIBRATO_ONSET_S) / VIBRATO_ONSET_S, 0, 1) * vibrato_cents
            curve += depth * np.sin(2 * np.pi * VIBRATO_HZ * local)
        if legato and i > 0 and not scoop_cents:
            previous = cents[a - 1] if a > 0 and np.isfinite(cents[a - 1]) else target
            glide = local < GLIDE_S
            curve[glide] = previous + (target - previous) * local[glide] / GLIDE_S
        cents[a:b] = curve
        envelope = np.minimum(1, local / VOICE_ATTACK_S) * np.clip((sounding_end - start - local) / VOICE_RELEASE_S, 0, 1)
        if legato:
            envelope = np.maximum(envelope, 10 ** (-REPEAT_DIP_DB / 20))
            if i > 0 and events[i - 1][0] == midi and events[i - 1][2] >= start - 1e-6:
                dip = local < REPEAT_DIP_S
                envelope[dip] = np.minimum(envelope[dip], 10 ** (-REPEAT_DIP_DB / 20) + local[dip] / REPEAT_DIP_S)
            else:
                envelope = np.minimum(1, np.maximum(envelope, local / VOICE_ATTACK_S))
        gain[a:b] = np.maximum(gain[a:b], velocity * np.clip(envelope, 0, 1))
    hz = 440 * 2 ** ((np.nan_to_num(cents, nan=6900.0) / 100 - 69) / 12)
    phase = 2 * np.pi * np.cumsum(hz) / SAMPLE_RATE
    harmonics = HUM_HARMONICS if hum else VOICE_HARMONICS
    wave = sum(np.sin(k * phase) / k * (k * hz < SAMPLE_RATE / 2) for k in range(1, harmonics + 1))
    return 0.25 * gain * wave


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("midi")
    parser.add_argument("out")
    parser.add_argument("--start", type=float, default=1.0, help="silence before beat 0, seconds")
    parser.add_argument("--rate", type=float, default=1.0, help="playback speed, 0.8 = 80 %%")
    parser.add_argument("--wrong", type=int, action="append", default=[], help="note index to play a semitone high")
    parser.add_argument("--skip", type=int, action="append", default=[], help="note index to leave out")
    parser.add_argument("--late", action="append", default=[], help="INDEX:SECONDS to delay one note and everything after it")
    voice = parser.add_argument_group("voice-like rendering")
    voice.add_argument("--voice", action="store_true", help="sung-like tone from a continuous pitch curve")
    voice.add_argument("--hum", action="store_true", help="with --voice: few harmonics, like humming")
    voice.add_argument("--vibrato", type=float, default=0, help="vibrato depth, ± cents")
    voice.add_argument("--scoop", type=float, default=0, help="start each note this many cents low and slide up")
    voice.add_argument("--detune", type=float, default=0, help="whole take this many cents sharp (negative = flat)")
    voice.add_argument("--legato", action="store_true", help="no gaps: glides between notes, dips on repeats")
    voice.add_argument("--transpose", type=int, default=0, help="semitones, e.g. -12 for a low voice")
    args = parser.parse_args()

    notes = sorted(pretty_midi.PrettyMIDI(args.midi).instruments[0].notes, key=lambda n: n.start)
    delays = {int(i): float(s) for i, s in (item.split(":") for item in args.late)}

    total = args.start + notes[-1].end / args.rate + 1.0 + sum(delays.values())
    audio = np.zeros(int(total * SAMPLE_RATE))
    shift = 0.0
    events = []
    for index, note in enumerate(notes):
        shift += delays.get(index, 0.0)
        if index in args.skip:
            continue
        pitch = note.pitch + args.transpose + (1 if index in args.wrong else 0)
        start = args.start + note.start / args.rate + shift
        length = (note.end - note.start) / args.rate
        events.append((pitch, start, start + length, note.velocity / 127))
        if args.voice:
            continue
        samples = tone(pretty_midi.note_number_to_hz(pitch), length * 0.95, note.velocity / 127)
        begin = int(start * SAMPLE_RATE)
        audio[begin:begin + len(samples)] += samples
    if args.voice:
        audio = render_voice(events, total, args.vibrato, args.scoop, args.detune, args.legato, args.hum)

    truth = Path(args.out).with_suffix(".truth.json")
    truth.write_text(json.dumps({"detune_cents": args.detune if args.voice else 0, "notes": [
        {"pitch": p, "start": round(a, 4), "end": round(b, 4)} for p, a, b, _ in events]}, indent=1), encoding="utf-8")

    soundfile.write(args.out, audio / max(1e-9, np.abs(audio).max()) * 0.8, SAMPLE_RATE, subtype="PCM_16")
    print(f"wrote {args.out}: {len(notes)} notes, {total:.1f} s")


if __name__ == "__main__":
    main()
