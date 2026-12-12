"""Generate the seed MIDI files in songs/.

No dependencies: writes Standard MIDI File format 0 by hand.
Run from the repo root:  python tools/make_sample_songs.py
"""

from pathlib import Path
import struct

PPQ = 480  # ticks per quarter note

NOTE_NAMES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def midi_number(name: str) -> int:
    """'C4' -> 60, 'F#4' -> 66, 'Bb3' -> 58."""
    letter, rest = name[0], name[1:]
    shift = 0
    if rest and rest[0] in "#b":
        shift = 1 if rest[0] == "#" else -1
        rest = rest[1:]
    return 12 * (int(rest) + 1) + NOTE_NAMES[letter] + shift


def var_len(value: int) -> bytes:
    out = [value & 0x7F]
    value >>= 7
    while value:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    return bytes(reversed(out))


def meta(delta: int, kind: int, data: bytes) -> tuple[int, bytes]:
    return delta, bytes([0xFF, kind]) + var_len(len(data)) + data


def write_song(path: Path, title: str, bpm: float, time_sig: tuple[int, int],
               melody: list[tuple[str, float]], tempo_changes=()) -> None:
    """melody: (note name or 'R' for rest, length in beats)."""
    events: list[tuple[int, int, bytes]] = []  # (abs tick, order, bytes)

    def tempo_bytes(b: float) -> bytes:
        return struct.pack(">I", round(60_000_000 / b))[1:]

    events.append((0, 0, b"\xff\x03" + var_len(len(title)) + title.encode()))
    num, den = time_sig
    events.append((0, 0, b"\xff\x58\x04" + bytes([num, den.bit_length() - 1, 24, 8])))
    events.append((0, 0, b"\xff\x51\x03" + tempo_bytes(bpm)))
    for beat, new_bpm in tempo_changes:
        events.append((round(beat * PPQ), 0, b"\xff\x51\x03" + tempo_bytes(new_bpm)))

    tick = 0
    for name, beats in melody:
        length = round(beats * PPQ)
        if name != "R":
            pitch = midi_number(name)
            events.append((tick, 2, bytes([0x90, pitch, 100])))
            # Note-offs sort before note-ons at the same tick (order 1 < 2),
            # so repeated notes are re-struck cleanly.
            events.append((tick + length, 1, bytes([0x80, pitch, 0])))
        tick += length

    events.sort(key=lambda e: (e[0], e[1]))
    body = b""
    last = 0
    for abs_tick, _, data in events:
        body += var_len(abs_tick - last) + data
        last = abs_tick
    body += var_len(0) + b"\xff\x2f\x00"

    header = b"MThd" + struct.pack(">IHHH", 6, 0, 1, PPQ)
    track = b"MTrk" + struct.pack(">I", len(body)) + body
    path.write_bytes(header + track)


SONGS = {
    "c-major-scale": dict(
        title="C Major Scale", bpm=90, time_sig=(4, 4),
        melody=[(n, 1) for n in "C4 D4 E4 F4 G4 A4 B4 C5 B4 A4 G4 F4 E4 D4".split()]
        + [("C4", 2)],
    ),
    "ode-to-joy": dict(
        title="Ode to Joy", bpm=100, time_sig=(4, 4),
        melody=[(n, 1) for n in "E4 E4 F4 G4 G4 F4 E4 D4 C4 C4 D4 E4".split()]
        + [("E4", 1.5), ("D4", 0.5), ("D4", 2)]
        + [(n, 1) for n in "E4 E4 F4 G4 G4 F4 E4 D4 C4 C4 D4 E4".split()]
        + [("D4", 1.5), ("C4", 0.5), ("C4", 2)],
    ),
    "twinkle-twinkle": dict(
        title="Twinkle Twinkle Little Star", bpm=96, time_sig=(4, 4),
        melody=[(n, d) for n, d in [
            ("C4", 1), ("C4", 1), ("G4", 1), ("G4", 1), ("A4", 1), ("A4", 1), ("G4", 2),
            ("F4", 1), ("F4", 1), ("E4", 1), ("E4", 1), ("D4", 1), ("D4", 1), ("C4", 2),
        ]],
    ),
    "waltz-ritardando": dict(
        # 3/4 with a tempo change: exercises the parser's tempo map.
        title="Waltz with Ritardando", bpm=120, time_sig=(3, 4),
        melody=[(n, d) for n, d in [
            ("C4", 1), ("E4", 1), ("G4", 1), ("C5", 2), ("G4", 1),
            ("A4", 1), ("F4", 1), ("D4", 1), ("G4", 3),
            ("E4", 1), ("G4", 1), ("C5", 1), ("B4", 2), ("D5", 1),
            ("C5", 3),
        ]],
        tempo_changes=[(9, 100), (12, 80)],
    ),
}


if __name__ == "__main__":
    out_dir = Path(__file__).resolve().parent.parent / "songs"
    for song_id, spec in SONGS.items():
        write_song(out_dir / f"{song_id}.mid", spec["title"], spec["bpm"], spec["time_sig"],
                   spec["melody"], spec.get("tempo_changes", ()))
        print(f"wrote songs/{song_id}.mid")
