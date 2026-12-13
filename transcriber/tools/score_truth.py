"""Score takes against their exact truth: synthetic (make_take.py) or annotated (Tony).

  .venv/Scripts/python tools/score_truth.py takes/synthetic/*.wav --engines basic-pitch,pyin
  .venv/Scripts/python tools/score_truth.py takes/truth/*.truth.json --engines basic-pitch,pyin

A .wav is scored against the .truth.json next to it; a .truth.json (from
import_tony.py) against the recording of the same name in --audio-dir. When the
truth covers only part of a take (from_s..to_s), only notes heard in that stretch
count.

Unlike compare_take.py, nothing is fitted: no key shift, no tempo fit. So it
measures what recorded takes can't, above all the absolute onset bias (a
tempo fit soaks it up). Per take: note F-measure from mir_eval (onset within
50 ms, pitch within 50 cents; with and without offsets), then the onset error
of every truth note matched to a heard note of the same pitch.
"""

import argparse
import json
import os
import statistics
import sys
from pathlib import Path

import numpy as np

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ONSET_TOLERANCE_S = 0.05  # mir_eval's standard
PITCH_TOLERANCE_CENTS = 50.0
MATCH_WINDOW_S = 0.15  # for onset bias: pair a truth note with a heard note this close
# F(key): the best F over whole-take shifts. A singer who drifts more than a semitone
# is ambiguous (60 sung 90 cents flat sounds like 59 sung 10 sharp), and a coach for
# humming cares about the melody, not the key it lands in.
KEY_SHIFTS = range(-2, 3)
# Heard notes this far outside the annotated stretch are ignored; inside the margin
# they count, so a note the annotator started a little late isn't lost.
STRETCH_MARGIN_S = 0.3
AUDIO_SUFFIXES = (".wav", ".flac", ".ogg", ".mp3")


def resolve(take: str, audio_dir: Path) -> tuple[Path, Path]:
    """(audio, truth) for a take given as audio or as a truth file."""
    path = Path(take)
    if path.name.endswith(".truth.json"):
        stem = path.name[: -len(".truth.json")]
        for suffix in AUDIO_SUFFIXES:
            if (audio_dir / f"{stem}{suffix}").exists():
                return audio_dir / f"{stem}{suffix}", path
        raise FileNotFoundError(f"no recording named {stem} in {audio_dir}")
    return path, path.with_suffix(".truth.json")


def in_stretch(heard: list, truth: dict) -> list:
    start = truth.get("from_s", float("-inf")) - STRETCH_MARGIN_S
    end = truth.get("to_s", float("inf")) + STRETCH_MARGIN_S
    return [h for h in heard if start <= h.start < end]


def midi_to_hz(midi) -> np.ndarray:
    return 440.0 * 2 ** ((np.asarray(midi, dtype=float) - 69) / 12)


def score(truth: list[dict], heard: list) -> dict:
    import mir_eval

    ref_intervals = np.array([[n["start"], n["end"]] for n in truth])
    # Heard notes are on the semitone grid after tuning correction, so the truth is
    # compared on the grid too: a detuned take sung correctly is all right notes.
    ref_grid = midi_to_hz([n["pitch"] for n in truth])
    if heard:
        est_intervals = np.array([[h.start, h.end] for h in heard])
        est_pitches = midi_to_hz([h.pitch for h in heard])
    else:
        est_intervals, est_pitches = np.zeros((0, 2)), np.zeros(0)
    kw = dict(onset_tolerance=ONSET_TOLERANCE_S, pitch_tolerance=PITCH_TOLERANCE_CENTS)
    _, _, f_onset, _ = mir_eval.transcription.precision_recall_f1_overlap(
        ref_intervals, ref_grid, est_intervals, est_pitches, offset_ratio=None, **kw)
    f_key, key_shift = f_onset, 0
    if heard:
        for shift in KEY_SHIFTS:
            _, _, f, _ = mir_eval.transcription.precision_recall_f1_overlap(
                ref_intervals, ref_grid, est_intervals, est_pitches * 2 ** (shift / 12), offset_ratio=None, **kw)
            if f > f_key + 1e-9:
                f_key, key_shift = f, shift
    _, _, f_offset, _ = mir_eval.transcription.precision_recall_f1_overlap(
        ref_intervals, ref_grid, est_intervals, est_pitches, **kw)
    # Pitch-free: are the notes there, at the right time? Then intervals: for
    # consecutive truth notes both found, is the step between them right? Neither
    # depends on the take's tuning or drift, so they judge every tuning mode fairly.
    f_notes, interval_acc, intervals = 0.0, None, 0
    if heard:
        _, _, f_notes = mir_eval.transcription.onset_precision_recall_f1(
            ref_intervals, est_intervals, onset_tolerance=ONSET_TOLERANCE_S)
        pairs = dict(mir_eval.transcription.match_note_onsets(ref_intervals, est_intervals,
                                                               onset_tolerance=ONSET_TOLERANCE_S))
        right = 0
        for i in range(len(truth) - 1):
            if i in pairs and i + 1 in pairs:
                sung = round(truth[i + 1].get("midi", truth[i + 1]["pitch"]) - truth[i].get("midi", truth[i]["pitch"]))
                heard_step = heard[pairs[i + 1]].pitch - heard[pairs[i]].pitch
                intervals += 1
                right += heard_step == sung
        interval_acc = right / intervals if intervals else None
    errors = []
    for n in truth:
        candidates = [h for h in heard if h.pitch == n["pitch"] and abs(h.start - n["start"]) <= MATCH_WINDOW_S]
        if candidates:
            errors.append(1000 * (min(candidates, key=lambda h: abs(h.start - n["start"])).start - n["start"]))
    return {
        "truth": len(truth), "heard": len(heard),
        "f_onset": round(f_onset, 3), "f_onset_offset": round(f_offset, 3),
        "f_key": round(f_key, 3), "key_shift": key_shift,
        "f_notes": round(f_notes, 3), "interval_acc": None if interval_acc is None else round(interval_acc, 3),
        "intervals": intervals,
        "onset_bias_ms": round(statistics.median(errors), 1) if errors else None,
        "onset_mean_ms": round(statistics.fmean(errors), 1) if errors else None,
        "onset_spread_ms": round(statistics.pstdev(errors), 1) if len(errors) > 1 else None,
        "matched_for_onsets": len(errors),
    }


def _fmt(v) -> str:
    return "-" if v is None else str(v)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("takes", nargs="+", help="audio next to its .truth.json, or .truth.json files")
    parser.add_argument("--engines", default="basic-pitch,pyin", help="comma-separated, scored side by side")
    parser.add_argument("--engine", help="one engine (same as --engines with one name)")
    parser.add_argument("--segmenter", default="v1")
    parser.add_argument("--tuning", default="global", help="global or follow (the singer's drift)")
    parser.add_argument("--mode", default="auto")
    parser.add_argument("--min-note-ms", type=float, default=120)
    parser.add_argument("--audio-dir", default=str(Path(__file__).resolve().parent.parent / "takes" / "inbox"),
                        help="where recordings named after .truth.json files are")
    parser.add_argument("--save", help="write every row as JSON here")
    args = parser.parse_args()

    import pipeline
    import soundfile

    engines = [args.engine] if args.engine else args.engines.split(",")
    model = None
    if pipeline.BASIC_PITCH in engines:
        from basic_pitch import ICASSP_2022_MODEL_PATH
        from basic_pitch.inference import Model

        model = Model(ICASSP_2022_MODEL_PATH)
    takes = [resolve(t, Path(args.audio_dir)) for t in args.takes]
    saved = {}
    for engine in engines:
        settings = pipeline.Settings(engine=engine, segmenter=args.segmenter, mode=args.mode, tuning=args.tuning,
                                     min_note_ms=args.min_note_ms)
        print(f"\n{engine}")
        print(f"{'take':28} {'truth':>5} {'heard':>5} {'F(on)':>6} {'F(key)':>6} {'F(note)':>7} {'steps':>6} {'F(on+off)':>9} {'bias':>6} {'mean':>6} {'spread':>6}")
        rows = []
        for audio, truth_path in takes:
            truth = json.loads(truth_path.read_text(encoding="utf-8"))
            result = pipeline.transcribe(str(audio), model, soundfile.info(str(audio)).duration, settings)
            row = score(truth["notes"], in_stretch(result.notes, truth))
            rows.append(row)
            saved[f"{engine}|{audio.stem}"] = row
            print(f"{audio.stem[:28]:28} {row['truth']:5d} {row['heard']:5d} {row['f_onset']:6.2f} "
                  f"{row['f_key']:6.2f} {row['f_notes']:7.2f} {_fmt(row['interval_acc']):>6} {row['f_onset_offset']:9.2f} {_fmt(row['onset_bias_ms']):>6} {_fmt(row['onset_mean_ms']):>6} "
                  f"{_fmt(row['onset_spread_ms']):>6}")
        if len(rows) > 1:
            biases = [r["onset_bias_ms"] for r in rows if r["onset_bias_ms"] is not None]
            print(f"{'median':28} {'':5} {'':5} {statistics.median(r['f_onset'] for r in rows):6.2f} "
                  f"{statistics.median(r['f_key'] for r in rows):6.2f} "
                  f"{statistics.median(r['f_notes'] for r in rows):7.2f} "
                  f"{_fmt(statistics.median(r['interval_acc'] for r in rows if r['interval_acc'] is not None) if any(r['interval_acc'] is not None for r in rows) else None):>6} "
                  f"{statistics.median(r['f_onset_offset'] for r in rows):9.2f} "
                  f"{_fmt(round(statistics.median(biases), 1) if biases else None):>6}")
    if args.save:
        Path(args.save).parent.mkdir(parents=True, exist_ok=True)
        Path(args.save).write_text(json.dumps(saved, indent=1), encoding="utf-8")
        print(f"saved {args.save}")


if __name__ == "__main__":
    main()
