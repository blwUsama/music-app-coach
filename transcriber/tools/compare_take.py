"""Transcribe takes of a known melody and report what the transcriber got wrong.

  .venv/Scripts/python tools/compare_take.py takes/beat-it.ref takes/*.wav --pickup 0.5

A take can be audio (runs Basic Pitch + clean-up here, exactly as app.py does,
with the settings below) or a .json saved by the transcriber (its "played" notes).
Takes recorded through the app are kept in takes/inbox/ when the transcriber runs
with TRANSCRIBER_KEEP_DIR set (scripts/dev.ps1 does this).
"""

import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pipeline  # noqa: E402
from compare import Heard, compare, format_report, load_reference, note_name  # noqa: E402

AUDIO = {".wav", ".mp3", ".ogg", ".flac"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("reference", help="reference melody: Python-style list of (note, length) tuples")
    parser.add_argument("takes", nargs="+", help="audio files or transcriber .json files")
    parser.add_argument("--pickup", type=float, default=0, help="beats of silence before the first bar's first note (for bar numbers)")
    parser.add_argument("--beats-per-bar", type=float, default=4)
    parser.add_argument("--transpose", type=int, help="force the key shift instead of finding the best one")
    parser.add_argument("--raw", action="store_true", help="also list every heard note")
    parser.add_argument("--bars", type=int, help="compare with only the first N bars of the reference")
    parser.add_argument("--from-s", type=float, default=0, help="only use notes heard from this time (seconds)")
    parser.add_argument("--to-s", type=float, default=float("inf"), help="only use notes heard before this time")
    live = pipeline.Settings()
    group = parser.add_argument_group("transcription settings (audio takes only; defaults = the live service)")
    group.add_argument("--min-note-ms", type=float, default=live.min_note_ms)
    group.add_argument("--onset", type=float, default=live.onset_threshold, help="Basic Pitch onset threshold")
    group.add_argument("--frame", type=float, default=live.frame_threshold, help="Basic Pitch frame threshold")
    group.add_argument("--fmin", type=float, default=live.min_frequency_hz, help="ignore pitches below this many Hz")
    group.add_argument("--fmax", type=float, default=live.max_frequency_hz, help="ignore pitches above this many Hz")
    group.add_argument("--no-whistle", action="store_true", help="don't re-do whistled stretches with pYIN")
    args = parser.parse_args()

    reference = load_reference(Path(args.reference).read_text(encoding="utf-8"))
    if args.bars:
        reference = [r for r in reference if r.bar(args.beats_per_bar, args.pickup) <= args.bars]
    model = None

    for take in args.takes:
        path = Path(take)
        if path.suffix.lower() == ".json":
            played = json.loads(path.read_text(encoding="utf-8"))["played"]
            heard = [Heard(p["pitch"], p["time"], p["duration"]) for p in played]
            source = "notes saved by the transcriber"
        elif path.suffix.lower() in AUDIO:
            if model is None:
                from basic_pitch import ICASSP_2022_MODEL_PATH
                from basic_pitch.inference import Model

                model = Model(ICASSP_2022_MODEL_PATH)
            import soundfile

            settings = pipeline.Settings(
                min_note_ms=args.min_note_ms, onset_threshold=args.onset, frame_threshold=args.frame,
                min_frequency_hz=args.fmin or None, max_frequency_hz=args.fmax or None, whistle_pyin=not args.no_whistle)
            result = pipeline.transcribe(str(path), model, soundfile.info(str(path)).duration, settings)
            heard = [Heard(n.pitch, n.start, n.duration) for n in result.notes]
            source = (f"onset {args.onset}, frame {args.frame}, min note {args.min_note_ms:.0f} ms, "
                      f"from {args.fmin or 0:.0f} Hz; {result.method}")
        else:
            print(f"skipping {take}: not audio or .json")
            continue

        heard = [h for h in heard if args.from_s <= h.time < args.to_s]
        window = f", {args.from_s:g}-{args.to_s:g} s" if args.from_s or args.to_s != float("inf") else ""
        print("=" * 100)
        print(f"{path.name}{window}  ({len(heard)} notes heard; {source})")
        print("=" * 100)
        report = compare(reference, heard, transpose=args.transpose)
        print(format_report(report, args.beats_per_bar, args.pickup))
        if args.raw:
            print("\nEvery heard note (as recorded, before the key shift):")
            print("  " + " ".join(f"{note_name(h.pitch)}@{h.time:.2f}+{h.duration * 1000:.0f}ms" for h in heard))
        print()


if __name__ == "__main__":
    main()
