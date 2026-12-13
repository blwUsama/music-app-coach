"""Turn notes annotated in Tony into a truth file for score_truth.py.

  .venv/Scripts/python tools/import_tony.py takes/truth/*.csv

Tony's note export is CSV, one note per row: onset (s), frequency (Hz) and
duration (s), sometimes with more columns. Pitches are put on the semitone grid
after the singer's own tuning offset, measured from the annotated notes
themselves: a hum 30 cents sharp throughout is all right notes, which is how the
transcriber reports it too. Each note also keeps its raw "midi" (fractional), so
intervals between notes can be scored without trusting any tuning offset. Writes
<name>.truth.json next to each CSV, holding the annotated stretch (from_s..to_s)
so scoring can ignore the rest of the take.
"""

import argparse
import csv
import io
import json
import math
import sys
from pathlib import Path

CENTS_PER_SEMITONE = 100.0
# A column is the frequency if its values look like a voice or a whistle, not
# like seconds: no note lasts this long, no hum sits this low.
MIN_PLAUSIBLE_HZ = 40.0


def _rows(text: str) -> list[list[float]]:
    rows = []
    for fields in csv.reader(io.StringIO(text)):
        try:
            rows.append([float(f) for f in fields[:3]])
        except ValueError:
            continue  # a header or a label
    return [r for r in rows if len(r) == 3]


def hz_to_midi(hz: float) -> float:
    return 69 + 12 * math.log2(hz / 440.0)


def tuning_offset(midis: list[float], weights: list[float]) -> float:
    """Circular mean of how far the notes sit off the grid, in cents (-50..50)."""
    angles = [2 * math.pi * ((m * CENTS_PER_SEMITONE) % CENTS_PER_SEMITONE) / CENTS_PER_SEMITONE for m in midis]
    x = sum(w * math.cos(a) for a, w in zip(angles, weights))
    y = sum(w * math.sin(a) for a, w in zip(angles, weights))
    return math.atan2(y, x) / (2 * math.pi) * CENTS_PER_SEMITONE if x or y else 0.0


def truth_from_csv(text: str) -> dict:
    rows = _rows(text)
    if not rows:
        raise ValueError("no note rows found (expected onset, frequency, duration)")
    second = [r[1] for r in rows]
    # Tony writes onset, frequency, duration; take onset, duration, frequency too.
    hz_col, dur_col = (1, 2) if min(second) >= MIN_PLAUSIBLE_HZ else (2, 1)
    notes = sorted((r[0], r[hz_col], r[dur_col]) for r in rows if r[hz_col] > 0 and r[dur_col] > 0)
    midis = [hz_to_midi(hz) for _, hz, _ in notes]
    offset = tuning_offset(midis, [d for _, _, d in notes])
    out = [{"pitch": round(m - offset / CENTS_PER_SEMITONE), "midi": round(m, 3), "start": round(t, 4), "end": round(t + d, 4),
            "cents_off": round(((m - offset / CENTS_PER_SEMITONE) - round(m - offset / CENTS_PER_SEMITONE)) * 100, 1)}
           for (t, _, d), m in zip(notes, midis)]
    return {"source": "tony", "tuning_offset_cents": round(offset, 1),
            "from_s": out[0]["start"], "to_s": max(n["end"] for n in out), "notes": out}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("csvs", nargs="+")
    args = parser.parse_args()
    for name in args.csvs:
        path = Path(name)
        try:
            truth = truth_from_csv(path.read_text(encoding="utf-8-sig"))
        except ValueError as error:
            print(f"{path.name}: {error}", file=sys.stderr)
            continue
        target = path.with_suffix(".truth.json")
        target.write_text(json.dumps(truth, indent=1), encoding="utf-8")
        print(f"{path.name}: {len(truth['notes'])} notes, {truth['from_s']:.1f}-{truth['to_s']:.1f} s, "
              f"tuning {truth['tuning_offset_cents']:+.0f} cents -> {target.name}")


if __name__ == "__main__":
    main()
