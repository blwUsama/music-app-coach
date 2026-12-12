import unittest

import numpy as np

from cleanup import Note
from whistle import high_regions, replace_regions, track_to_notes, tuning_offset

DT = 512 / 22050  # one pYIN frame, ~23 ms


def hz(midi: float) -> float:
    return 440 * 2 ** ((midi - 69) / 12)


def track(*parts: tuple[float | None, float]) -> np.ndarray:
    """(midi or None for silence, seconds) pieces → an f0 array in Hz with NaN for unvoiced."""
    frames = []
    for midi, seconds in parts:
        n = round(seconds / DT)
        frames += [np.nan if midi is None else hz(midi)] * n
    return np.array(frames)


def notes_of(f0, onsets=()):
    return track_to_notes(f0, np.full(f0.shape, 0.9), set(onsets), DT)


class RegionTests(unittest.TestCase):
    def test_high_notes_make_padded_joined_regions(self):
        notes = [Note(52, 0, 1, 0.8), Note(88, 10, 10.3, 0.8), Note(89, 12.5, 12.8, 0.8), Note(88, 20, 20.2, 0.8)]
        self.assertEqual(high_regions(notes, 30), [(9.0, 13.8), (19.0, 21.2)])

    def test_humming_has_no_regions(self):
        self.assertEqual(high_regions([Note(52, 0, 1, 0.8), Note(64, 1, 2, 0.8)], 10), [])

    def test_regions_replace_only_the_notes_inside(self):
        notes = [Note(52, 0, 1, 0.8), Note(88, 5, 5.2, 0.8), Note(30, 6, 6.1, 0.8)]
        new = [Note(88, 4.5, 5.5, 0.9), Note(86, 5.6, 6.2, 0.9)]
        self.assertEqual(replace_regions(notes, [(4.0, 7.0)], new), [notes[0]] + new)


class TrackToNotesTests(unittest.TestCase):
    def test_steady_notes(self):
        notes = notes_of(track((81, 0.5), (83, 0.5)))
        self.assertEqual([n.pitch for n in notes], [81, 83])
        self.assertAlmostEqual(notes[0].duration, 0.5, delta=0.03)

    def test_short_wobble_does_not_start_a_note(self):
        notes = notes_of(track((81, 0.4), (82, 0.06), (81, 0.4)))
        self.assertEqual([n.pitch for n in notes], [81])

    def test_silence_ends_a_note_and_repeats_need_an_onset(self):
        gap = notes_of(track((81, 0.3), (None, 0.15), (81, 0.3)))
        self.assertEqual([n.pitch for n in gap], [81, 81])
        joined = notes_of(track((81, 0.6)))
        self.assertEqual(len(joined), 1)
        split = notes_of(track((81, 0.6)), onsets=[round(0.3 / DT)])
        self.assertEqual([n.pitch for n in split], [81, 81])

    def test_whole_take_slightly_flat_still_rounds_to_the_right_notes(self):
        notes = notes_of(track((80.6, 0.4), (82.6, 0.4), (84.6, 0.4)))  # 40 cents flat throughout
        self.assertEqual([n.pitch for n in notes], [81, 83, 85])
        self.assertAlmostEqual(tuning_offset(np.array([80.6, 82.6, 84.6])), -0.4, places=6)


if __name__ == "__main__":
    unittest.main()
