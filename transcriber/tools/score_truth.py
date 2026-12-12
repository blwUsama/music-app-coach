"""Score synthetic takes against their exact truth (written by make_take.py).

  .venv/Scripts/python tools/score_truth.py takes/synthetic/*.wav --engine pyin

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
    _, _, f_offset, _ = mir_eval.transcription.precision_recall_f1_overlap(
        ref_intervals, ref_grid, est_intervals, est_pitches, **kw)
    errors = []
    for n in truth:
        candidates = [h for h in heard if h.pitch == n["pitch"] and abs(h.start - n["start"]) <= MATCH_WINDOW_S]
        if candidates:
            errors.append(1000 * (min(candidates, key=lambda h: abs(h.start - n["start"])).start - n["start"]))
    return {
        "truth": len(truth), "heard": len(heard),
        "f_onset": round(f_onset, 3), "f_onset_offset": round(f_offset, 3),
        "onset_bias_ms": round(statistics.median(errors), 1) if errors else None,
        "onset_mean_ms": round(statistics.fmean(errors), 1) if errors else None,
        "onset_spread_ms": round(statistics.pstdev(errors), 1) if len(errors) > 1 else None,
        "matched_for_onsets": len(errors),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("takes", nargs="+", help="audio rendered by make_take.py, next to its .truth.json")
    parser.add_argument("--engine", default="basic-pitch")
    parser.add_argument("--segmenter", default="v1")
    parser.add_argument("--mode", default="auto")
    parser.add_argument("--min-note-ms", type=float, default=120)
    args = parser.parse_args()

    import pipeline
    import soundfile

    settings = pipeline.Settings(engine=args.engine, segmenter=args.segmenter, mode=args.mode,
                                 min_note_ms=args.min_note_ms)
    model = None
    if args.engine == pipeline.BASIC_PITCH:
        from basic_pitch import ICASSP_2022_MODEL_PATH
        from basic_pitch.inference import Model

        model = Model(ICASSP_2022_MODEL_PATH)
    print(f"{'take':28} {'truth':>5} {'heard':>5} {'F(on)':>6} {'F(on+off)':>9} {'bias':>6} {'mean':>6} {'spread':>6}")
    rows = []
    for take in args.takes:
        path = Path(take)
        truth = json.loads(path.with_suffix(".truth.json").read_text(encoding="utf-8"))
        result = pipeline.transcribe(str(path), model, soundfile.info(str(path)).duration, settings)
        row = score(truth["notes"], result.notes)
        rows.append(row)
        fmt = lambda v: "-" if v is None else v
        print(f"{path.stem[:28]:28} {row['truth']:5d} {row['heard']:5d} {row['f_onset']:6.2f} {row['f_onset_offset']:9.2f} "
              f"{fmt(row['onset_bias_ms']):>6} {fmt(row['onset_mean_ms']):>6} {fmt(row['onset_spread_ms']):>6}")
    if len(rows) > 1:
        print(f"{'median':28} {'':5} {'':5} {statistics.median(r['f_onset'] for r in rows):6.2f} "
              f"{statistics.median(r['f_onset_offset'] for r in rows):9.2f} "
              f"{statistics.median(r['onset_bias_ms'] for r in rows if r['onset_bias_ms'] is not None):>6}")


if __name__ == "__main__":
    main()
