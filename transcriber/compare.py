"""Compares a transcribed take with a known reference melody.

Built for tuning transcription: it forgives what the *singer* gets wrong
(key, octave, tempo) and reports what the *transcriber* gets wrong, sorted
into kinds of error. Pure functions, no audio or model code.

Reference files are Python-style lists of (note, length) tuples, as in
    [("Si4", "eight note"), ("rest", "quarter note"), ("Fa#4", "quarter note dot")]
Note names may be solfège (Do Re Mi Fa Sol La Si) or letters (C D E F G A B),
with # or b, and an octave number (Do4 = C4 = MIDI 60).
"""

import ast
import re
import statistics
from dataclasses import dataclass, field

SOLFEGE = {"do": 0, "re": 2, "mi": 4, "fa": 5, "sol": 7, "so": 7, "la": 9, "si": 11, "ti": 11}
LETTERS = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}
NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

BASE_LENGTHS = {"whole": 4.0, "half": 2.0, "quarter": 1.0, "eighth": 0.5, "eight": 0.5, "sixteenth": 0.25}


def note_name(pitch: int) -> str:
    return f"{NAMES[pitch % 12]}{pitch // 12 - 1}"


def parse_pitch(name: str) -> int:
    match = re.fullmatch(r"([A-Za-z]+?)([#b]?)(-?\d)", name.strip())
    if not match:
        raise ValueError(f"Can't read note name {name!r}")
    letters, accidental, octave = match.groups()
    key = letters.lower()
    if key in SOLFEGE:
        pitch_class = SOLFEGE[key]
    elif key in LETTERS:
        pitch_class = LETTERS[key]
    else:
        raise ValueError(f"Unknown note {letters!r} in {name!r}")
    pitch_class += {"#": 1, "b": -1, "": 0}[accidental]
    return 12 * (int(octave) + 1) + pitch_class


def parse_length(text: str) -> float:
    """'quarter note dot' -> 1.5 beats (quarter notes)."""
    words = text.lower().replace("-", " ").split()
    base = next((BASE_LENGTHS[w.rstrip("s")] for w in words if w.rstrip("s") in BASE_LENGTHS), None)
    if base is None:
        raise ValueError(f"Can't read note length {text!r}")
    dots = sum(w in ("dot", "dotted") for w in words)
    return base * (2 - 0.5**dots)


@dataclass(frozen=True)
class RefNote:
    index: int
    pitch: int
    beat: float
    length: float  # beats

    def bar(self, beats_per_bar: float, pickup: float) -> int:
        return int((self.beat + pickup) // beats_per_bar) + 1


@dataclass(frozen=True)
class Heard:
    pitch: int
    time: float
    duration: float


def load_reference(text: str) -> list[RefNote]:
    """Parses the Python-list format. Rests advance time but aren't notes."""
    items = ast.literal_eval(text.strip())
    notes: list[RefNote] = []
    beat = 0.0
    for name, length in items:
        beats = parse_length(length)
        if name.strip().lower() != "rest":
            notes.append(RefNote(len(notes), parse_pitch(name), beat, beats))
        beat += beats
    return notes


# ---------- alignment ----------

MATCH = 3.0
NEAR = -1.0  # a semitone or two off
OCTAVE = -0.5  # right note, wrong octave
WRONG = -3.0
GAP = -1.0


def _sub_score(ref: int, heard: int) -> float:
    diff = abs(ref - heard)
    if diff == 0:
        return MATCH
    if diff % 12 == 0:
        return OCTAVE
    if diff <= 2:
        return NEAR
    return WRONG


def align(ref: list[int], heard: list[int]) -> tuple[float, list[tuple[int | None, int | None]]]:
    """Needleman–Wunsch on pitch sequences. Returns (score, pairs of indexes)."""
    n, m = len(ref), len(heard)
    score = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        score[i][0] = i * GAP
    for j in range(1, m + 1):
        score[0][j] = j * GAP
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            score[i][j] = max(
                score[i - 1][j - 1] + _sub_score(ref[i - 1], heard[j - 1]),
                score[i - 1][j] + GAP,
                score[i][j - 1] + GAP,
            )
    pairs: list[tuple[int | None, int | None]] = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and score[i][j] == score[i - 1][j - 1] + _sub_score(ref[i - 1], heard[j - 1]):
            pairs.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif i > 0 and score[i][j] == score[i - 1][j] + GAP:
            pairs.append((i - 1, None))
            i -= 1
        else:
            pairs.append((None, j - 1))
            j -= 1
    return score[n][m], pairs[::-1]


def best_transposition(ref: list[RefNote], heard: list[Heard]) -> int:
    """Semitones to add to the heard notes so they best match the reference."""
    if not heard:
        return 0
    ref_pitches = [r.pitch for r in ref]
    ref_classes = [p % 12 for p in ref_pitches]
    # Shortlist the 4 key shifts (mod 12) whose pitch classes overlap most, each in the
    # octave that centres the take on the reference, ±1 octave. Then align each fully.
    def overlap(shift: int) -> int:
        return sum(ref_classes.count((h.pitch + shift) % 12) for h in heard)

    centre = statistics.median(ref_pitches) - statistics.median(h.pitch for h in heard)
    candidates: set[int] = set()
    for shift in sorted(range(12), key=overlap, reverse=True)[:4]:
        base = shift + 12 * round((centre - shift) / 12)
        candidates.update({base - 12, base, base + 12})
    return max(candidates, key=lambda t: (align(ref_pitches, [h.pitch + t for h in heard])[0], -abs(t)))


# ---------- report ----------


@dataclass
class Report:
    transpose: int
    bpm: float | None
    offset_s: float | None
    matched: int = 0
    near_miss: int = 0  # wrong by 1–2 semitones
    octave: int = 0
    wrong: int = 0
    missed: int = 0
    chopped: int = 0  # extra fragments of the right note
    wobble: int = 0  # extra notes 1–2 semitones from the note being sung
    junk_low: int = 0  # extra notes an octave or more below
    junk_high: int = 0  # extra notes an octave or more above
    other_extra: int = 0
    onset_errors_ms: list[float] = field(default_factory=list)
    length_ratios: list[float] = field(default_factory=list)
    rows: list[dict] = field(default_factory=list)  # per reference note, for the bar view

    @property
    def total_ref(self) -> int:
        return self.matched + self.near_miss + self.octave + self.wrong + self.missed

    @property
    def extras(self) -> int:
        return self.chopped + self.wobble + self.junk_low + self.junk_high + self.other_extra


def _fit_tempo(pairs: list[tuple[float, float]]) -> tuple[float, float] | None:
    """Theil–Sen fit of time = offset + seconds_per_beat × beat; robust to a few bad matches."""
    if len(pairs) < 3:
        return None
    slopes = [
        (t2 - t1) / (b2 - b1)
        for k, (b1, t1) in enumerate(pairs)
        for (b2, t2) in pairs[k + 1 :]
        if b2 - b1 > 0.25
    ]
    if not slopes:
        return None
    spb = statistics.median(slopes)
    if spb <= 0:
        return None
    offset = statistics.median(t - spb * b for b, t in pairs)
    return offset, spb


def compare(ref: list[RefNote], heard: list[Heard], transpose: int | None = None) -> Report:
    heard = sorted(heard, key=lambda h: h.time)
    t = best_transposition(ref, heard) if transpose is None else transpose
    shifted = [h.pitch + t for h in heard]
    _, pairs = align([r.pitch for r in ref], shifted)

    exact = [(ref[i].beat, heard[j].time) for i, j in pairs if i is not None and j is not None and ref[i].pitch == shifted[j]]
    fit = _fit_tempo(exact)
    offset, spb = fit if fit else (None, None)
    report = Report(transpose=t, bpm=round(60 / spb, 1) if spb else None, offset_s=offset)

    owner: dict[int, int] = {}  # heard index -> reference index it belongs to (aligned)
    rows = {r.index: {"ref": r, "heard": [], "verdict": "missed"} for r in ref}
    for i, j in pairs:
        if i is not None and j is not None:
            owner[j] = i
            diff = shifted[j] - ref[i].pitch
            if diff == 0:
                verdict = "ok"
                report.matched += 1
                if spb:
                    report.onset_errors_ms.append((heard[j].time - (offset + spb * ref[i].beat)) * 1000)
                    report.length_ratios.append(heard[j].duration / (spb * ref[i].length))
            elif diff % 12 == 0:
                verdict = "octave"
                report.octave += 1
            elif abs(diff) <= 2:
                verdict = "near"
                report.near_miss += 1
            else:
                verdict = "wrong"
                report.wrong += 1
            rows[i]["verdict"] = verdict
            rows[i]["heard"].append((heard[j], diff, "main"))
        elif i is not None:
            report.missed += 1

    # Unaligned heard notes: attach to the reference note sounding at that time and classify.
    for j, h in enumerate(heard):
        if j in owner:
            continue
        i = _ref_at(ref, h.time, offset, spb) if spb else _neighbour(pairs, j)
        if i is None:
            report.other_extra += 1
            continue
        diff = shifted[j] - ref[i].pitch
        if diff == 0:
            kind = "chopped"
        elif abs(diff) <= 2:
            kind = "wobble"
        elif diff <= -12:
            kind = "junk_low"
        elif diff >= 12:
            kind = "junk_high"
        else:
            kind = "other_extra"
        setattr(report, kind, getattr(report, kind) + 1)
        rows[i]["heard"].append((h, diff, kind))

    for row in rows.values():
        row["heard"].sort(key=lambda x: x[0].time)
    report.rows = [rows[r.index] for r in ref]
    return report


def _ref_at(ref: list[RefNote], time: float, offset: float, spb: float) -> int | None:
    beat = (time - offset) / spb
    before = [r for r in ref if r.beat <= beat + 0.25]
    if not before:
        return ref[0].index if beat > -2 else None
    last = before[-1]
    return last.index if beat <= last.beat + last.length + 1 else None


def _neighbour(pairs, j: int) -> int | None:
    for i, jj in pairs:
        if jj == j:
            break
    previous = [i for i, jj in pairs if i is not None and jj is not None and jj < j]
    return previous[-1] if previous else None


# ---------- formatting ----------


def format_report(report: Report, beats_per_bar: float = 4, pickup: float = 0) -> str:
    out: list[str] = []
    n = report.total_ref
    pct = lambda x: f"{100 * x / n:.0f}%" if n else "-"
    out.append(f"Key shift applied to your take: {report.transpose:+d} semitones"
               + (f" ({report.transpose // 12:+d} octave{'s' if abs(report.transpose // 12) != 1 else ''})" if report.transpose % 12 == 0 and report.transpose else ""))
    out.append(f"Tempo you hummed at (estimated): {report.bpm} BPM" if report.bpm else "Tempo: too few matches to estimate")
    out.append("")
    out.append(f"Reference notes: {n}")
    out.append(f"  right                {report.matched:4d}  {pct(report.matched)}")
    out.append(f"  1-2 semitones off    {report.near_miss:4d}  {pct(report.near_miss)}")
    out.append(f"  wrong octave         {report.octave:4d}  {pct(report.octave)}")
    out.append(f"  wrong note           {report.wrong:4d}  {pct(report.wrong)}")
    out.append(f"  missed               {report.missed:4d}  {pct(report.missed)}")
    out.append(f"Extra notes heard: {report.extras}")
    out.append(f"  chopped (same note again)   {report.chopped:4d}")
    out.append(f"  wobble (1-2 semitones off)  {report.wobble:4d}")
    out.append(f"  junk an octave+ below       {report.junk_low:4d}")
    out.append(f"  junk an octave+ above       {report.junk_high:4d}")
    out.append(f"  other                       {report.other_extra:4d}")
    if report.onset_errors_ms:
        errors = [abs(e) for e in report.onset_errors_ms]
        out.append(f"Timing of right notes vs a steady beat: median {statistics.median(errors):.0f} ms off, "
                   f"{sum(e <= 100 for e in errors)}/{len(errors)} within 100 ms")
    if report.length_ratios:
        ratios = sorted(report.length_ratios)
        out.append(f"Note lengths heard / written: median {statistics.median(ratios):.2f} "
                   f"(1.0 = full length; {sum(r < 0.5 for r in ratios)} notes under half length)")
    out.append("")
    out.append("Bar by bar  (written -> heard; [x] chopped, ~ wobble, v low junk, ^ high junk, ? other, - missed)")
    bars: dict[int, list[str]] = {}
    for row in report.rows:
        ref: RefNote = row["ref"]
        heard = row["heard"]
        if not heard:
            cell = f"{note_name(ref.pitch)}-> -"
        else:
            parts = []
            for h, diff, kind in heard:
                name = note_name(h.pitch + report.transpose)
                mark = {"main": "", "chopped": "[x]", "wobble": "~", "junk_low": "v", "junk_high": "^", "other_extra": "?"}[kind]
                parts.append(mark + name)
            flag = {"ok": "", "near": " (off)", "octave": " (8ve)", "wrong": " (WRONG)", "missed": ""}[row["verdict"]]
            cell = f"{note_name(ref.pitch)}->{' '.join(parts)}{flag}"
        bars.setdefault(ref.bar(beats_per_bar, pickup), []).append(cell)
    for bar, cells in bars.items():
        out.append(f"  bar {bar:2d}: " + " | ".join(cells))
    return "\n".join(out)


# ---------- one-line summaries, for comparing pipelines across many takes ----------


def summarize(report: Report) -> dict:
    """The numbers one table row needs.

    Onset bias and spread are kept apart: a constant bias can simply be
    subtracted, a wide spread can't. Both are robust (median, scaled MAD) because
    a few notes matched to the wrong beat would otherwise swamp them. Note the
    tempo fit absorbs most of a constant bias on recorded takes; measure absolute
    bias on synthetic takes with known onsets. `errors` counts everything the
    transcriber should not have produced; near misses are separate because hum
    mode gives them half credit and much of it is the singer, not the transcriber.
    """
    onsets = report.onset_errors_ms
    return {
        "ref": report.total_ref,
        "right": report.matched,
        "near": report.near_miss,
        "octave": report.octave,
        "wrong": report.wrong,
        "missed": report.missed,
        "extra": report.extras,
        "errors": report.missed + report.wrong + report.octave + report.extras,
        "onset_bias_ms": round(statistics.median(onsets), 1) if onsets else None,
        "onset_spread_ms": round(_robust_spread(onsets), 1) if len(onsets) > 1 else None,
        "bpm": report.bpm,
    }


def error_rate(row: dict) -> float:
    """Errors per reference note: the figure that ranks takes from best to worst."""
    return row["errors"] / row["ref"] if row["ref"] else 0.0


MAD_TO_STD = 1.4826  # scales the median absolute deviation to a std for normal data


def _robust_spread(values: list[float]) -> float:
    centre = statistics.median(values)
    return MAD_TO_STD * statistics.median(abs(v - centre) for v in values)
