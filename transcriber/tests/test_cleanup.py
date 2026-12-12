import unittest

from cleanup import Note, clean, drop_short, from_basic_pitch, merge_retriggers, to_monophonic, to_played


class ToMonophonicTests(unittest.TestCase):
    def test_keeps_separate_notes(self):
        notes = [Note(60, 0, 0.5, 0.8), Note(62, 0.5, 1.0, 0.8)]
        self.assertEqual(to_monophonic(notes), notes)

    def test_simultaneous_onsets_keep_the_loudest(self):
        notes = [Note(72, 0.01, 0.5, 0.3), Note(60, 0.0, 0.5, 0.9)]
        self.assertEqual(to_monophonic(notes), [Note(60, 0.0, 0.5, 0.9)])

    def test_quiet_overtone_inside_a_note_is_dropped(self):
        notes = [Note(60, 0.0, 1.0, 0.9), Note(67, 0.3, 0.6, 0.2)]
        self.assertEqual(to_monophonic(notes), [Note(60, 0.0, 1.0, 0.9)])

    def test_next_melody_note_cuts_the_previous_short(self):
        notes = [Note(60, 0.0, 1.0, 0.8), Note(62, 0.6, 1.2, 0.8)]
        self.assertEqual(to_monophonic(notes), [Note(60, 0.0, 0.6, 0.8), Note(62, 0.6, 1.2, 0.8)])


class MergeRetriggersTests(unittest.TestCase):
    def test_touching_same_pitch_notes_merge(self):
        notes = [Note(60, 10.3277, 11.4887, 0.79), Note(60, 11.4887, 11.6512, 0.72)]
        self.assertEqual(merge_retriggers(notes), [Note(60, 10.3277, 11.6512, 0.79)])

    def test_touching_full_length_repeats_stay_separate(self):
        notes = [Note(60, 0.0, 0.62, 0.8), Note(60, 0.62, 1.24, 0.8)]
        self.assertEqual(merge_retriggers(notes), notes)

    def test_repeats_with_a_gap_stay_separate(self):
        notes = [Note(60, 0.0, 1.0, 0.8), Note(60, 1.05, 1.15, 0.8)]
        self.assertEqual(merge_retriggers(notes), notes)

    def test_different_pitches_never_merge(self):
        notes = [Note(60, 0.0, 0.5, 0.8), Note(62, 0.5, 1.0, 0.8)]
        self.assertEqual(merge_retriggers(notes), notes)


class CleanTests(unittest.TestCase):
    def test_drops_blips(self):
        notes = [Note(60, 0, 0.03, 0.8), Note(62, 0.1, 0.5, 0.8)]
        self.assertEqual(drop_short(notes, 0.06), [Note(62, 0.1, 0.5, 0.8)])

    def test_polyphonic_mode_keeps_chords(self):
        chord = [Note(60, 0, 1, 0.8), Note(64, 0, 1, 0.7), Note(67, 0, 1, 0.6)]
        self.assertEqual(len(clean(chord, monophonic=False)), 3)
        self.assertEqual(len(clean(chord, monophonic=True)), 1)

    def test_converts_basic_pitch_events_and_output_shape(self):
        events = [(0.5, 1.0, 64, 1.4, [])]
        played = to_played(clean(from_basic_pitch(events)))
        self.assertEqual(played, [{"pitch": 64, "time": 0.5, "duration": 0.5, "velocity": 1.0}])


if __name__ == "__main__":
    unittest.main()


class PlayedShapeTests(unittest.TestCase):
    def test_cents_and_confidence_only_when_measured(self):
        from cleanup import Note, to_played

        plain, measured = to_played([Note(60, 0, 1, 0.5), Note(62, 1, 2, 0.5, -12.34, 0.876)])
        self.assertNotIn("centsOff", plain)
        self.assertEqual(measured["centsOff"], -12.3)
        self.assertEqual(measured["confidence"], 0.88)
