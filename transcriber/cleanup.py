"""Turns raw Basic Pitch note events into a clean single-voice melody.

Pure functions, no audio or model code, so they are easy to test.
"""

from dataclasses import dataclass, replace

# Two notes starting closer than this are treated as starting together
# (usually a note and its overtone).
SAME_ONSET_S = 0.05

# A quieter note fully inside a louder one is treated as a ghost (overtone).
GHOST_RATIO = 0.5

# Basic Pitch sometimes splits the decaying end of a long note off as a short
# extra note of the same pitch, touching the first. Real repeated notes can touch
# too, but they are full-length notes, not short tails.
RETRIGGER_GAP_S = 0.012
TAIL_MAX_S = 0.2
TAIL_MAX_RATIO = 0.3


@dataclass(frozen=True)
class Note:
    pitch: int
    start: float
    end: float
    amplitude: float
    cents_off: float | None = None  # from the rounded pitch, after the take's tuning offset
    confidence: float | None = None  # 0..1: how sure the tracker was this note is real and steady

    @property
    def duration(self) -> float:
        return self.end - self.start


def from_basic_pitch(events) -> list[Note]:
    """Basic Pitch note events are (start_s, end_s, pitch, amplitude, pitch_bends)."""
    return [Note(int(e[2]), float(e[0]), float(e[1]), float(e[3])) for e in events]


def to_monophonic(notes: list[Note]) -> list[Note]:
    """Keeps one note at a time.

    - Notes starting together: keep the loudest.
    - A quiet note entirely inside a louder one: drop it (overtone).
    - A note starting while another still sounds: cut the earlier one short.
    """
    result: list[Note] = []
    for note in sorted(notes, key=lambda n: (n.start, -n.amplitude)):
        if not result or note.start >= result[-1].end:
            result.append(note)
            continue

        last = result[-1]
        if note.start - last.start < SAME_ONSET_S:
            if note.amplitude > last.amplitude:
                result[-1] = note
            continue
        if note.end <= last.end and note.amplitude < GHOST_RATIO * last.amplitude:
            continue
        result[-1] = replace(last, end=note.start)
        result.append(note)
    return result


def merge_retriggers(notes: list[Note]) -> list[Note]:
    """Joins a short same-pitch tail onto the note it was split from."""
    result: list[Note] = []
    for note in sorted(notes, key=lambda n: n.start):
        previous = next((n for n in reversed(result) if n.pitch == note.pitch), None)
        is_tail = (
            previous is not None
            and 0 <= note.start - previous.end <= RETRIGGER_GAP_S
            and note.duration < TAIL_MAX_S
            and note.duration < TAIL_MAX_RATIO * previous.duration
        )
        if is_tail:
            index = result.index(previous)
            result[index] = replace(previous, end=max(previous.end, note.end))
            continue
        result.append(note)
    return result


def drop_short(notes: list[Note], min_duration_s: float) -> list[Note]:
    return [n for n in notes if n.duration >= min_duration_s]


def clean(notes: list[Note], monophonic: bool = True, min_duration_s: float = 0.06) -> list[Note]:
    notes = merge_retriggers(notes)
    if monophonic:
        notes = to_monophonic(notes)
    return sorted(drop_short(notes, min_duration_s), key=lambda n: (n.start, n.pitch))


def to_played(notes: list[Note]) -> list[dict]:
    """The API's played-note shape (docs/note-format.md). Engines that don't measure
    cents or confidence (Basic Pitch) leave those keys out."""
    played = []
    for n in notes:
        note = {
            "pitch": n.pitch,
            "time": round(n.start, 4),
            "duration": round(n.duration, 4),
            "velocity": round(min(1.0, max(0.0, n.amplitude)), 3),
        }
        if n.cents_off is not None:
            note["centsOff"] = round(n.cents_off, 1)
        if n.confidence is not None:
            note["confidence"] = round(n.confidence, 2)
        played.append(note)
    return played
