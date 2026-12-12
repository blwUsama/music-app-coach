import unittest

from compare import Heard, compare, load_reference, parse_length, parse_pitch

REFERENCE = """
[
    # bar 1
    ("Do4", "quarter note"), ("Re4", "quarter note"), ("Mi4", "quarter note"), ("Fa4", "quarter note"),
    # bar 2
    ("Sol4", "eight note"), ("La4", "eight note"), ("Si4", "quarter note"), ("rest", "quarter note"), ("Do5", "quarter note"),
    # bar 3
    ("Si4", "half note"), ("Sol4", "half note"),
]
"""


def performed(ref, transpose=0, bpm=100.0, start=1.0, length=0.9):
    """A perfect take of the reference: shifted key, any tempo."""
    spb = 60 / bpm
    return [Heard(r.pitch + transpose, start + r.beat * spb, r.length * spb * length) for r in ref]


class ParsingTests(unittest.TestCase):
    def test_note_names(self):
        self.assertEqual(parse_pitch("Do4"), 60)
        self.assertEqual(parse_pitch("Si4"), 71)
        self.assertEqual(parse_pitch("Fa#4"), 66)
        self.assertEqual(parse_pitch("Re5"), 74)
        self.assertEqual(parse_pitch("C4"), 60)
        self.assertEqual(parse_pitch("Bb3"), 58)
        self.assertEqual(parse_pitch("A4"), 69)

    def test_lengths(self):
        self.assertEqual(parse_length("eight note"), 0.5)
        self.assertEqual(parse_length("eighth note"), 0.5)
        self.assertEqual(parse_length("quarter note"), 1)
        self.assertEqual(parse_length("quarter note dot"), 1.5)
        self.assertEqual(parse_length("half note"), 2)
        self.assertEqual(parse_length("dotted half note"), 3)

    def test_rests_advance_time(self):
        ref = load_reference(REFERENCE)
        self.assertEqual(len(ref), 10)
        self.assertEqual([r.beat for r in ref][4:8], [4, 4.5, 5, 7])


class CompareTests(unittest.TestCase):
    def setUp(self):
        self.ref = load_reference(REFERENCE)

    def test_perfect_take_in_another_key_and_tempo(self):
        report = compare(self.ref, performed(self.ref, transpose=-5, bpm=83))
        self.assertEqual(report.transpose, 5)
        self.assertEqual(report.matched, 10)
        self.assertEqual(report.extras, 0)
        self.assertAlmostEqual(report.bpm, 83, delta=0.5)
        self.assertTrue(all(abs(e) < 1 for e in report.onset_errors_ms))

    def test_an_octave_lower_is_not_a_mistake(self):
        report = compare(self.ref, performed(self.ref, transpose=-12))
        self.assertEqual(report.transpose, 12)
        self.assertEqual(report.matched, 10)

    def test_classifies_transcriber_errors(self):
        take = performed(self.ref)
        spb = 0.6
        mi = take[2]
        extra = [
            Heard(mi.pitch, mi.time + 0.2, 0.1),  # chopped: same note again
            Heard(mi.pitch + 1, mi.time + 0.35, 0.08),  # wobble
            Heard(mi.pitch - 36, mi.time + 0.4, 0.1),  # low junk
        ]
        del take[6]  # Si4 in bar 2 never heard
        take[0] = Heard(take[0].pitch + 1, take[0].time, take[0].duration)  # first note a semitone sharp
        report = compare(self.ref, take + extra)
        self.assertEqual(report.transpose, 0)
        self.assertEqual(report.chopped, 1)
        self.assertEqual(report.wobble, 1)
        self.assertEqual(report.junk_low, 1)
        self.assertEqual(report.missed, 1)
        self.assertEqual(report.near_miss, 1)
        self.assertEqual(report.matched, 8)
        self.assertAlmostEqual(report.bpm, 60 / spb, delta=0.5)

    def test_short_notes_show_in_length_ratio(self):
        report = compare(self.ref, performed(self.ref, length=0.25))
        self.assertTrue(all(abs(r - 0.25) < 0.01 for r in report.length_ratios))


if __name__ == "__main__":
    unittest.main()


class SummaryTests(unittest.TestCase):
    def test_perfect_take_has_no_errors_and_no_bias(self):
        from compare import error_rate, summarize

        ref = load_reference(REFERENCE)
        row = summarize(compare(ref, performed(ref)))
        self.assertEqual(row["right"], len(ref))
        self.assertEqual(row["errors"], 0)
        self.assertEqual(error_rate(row), 0)
        self.assertAlmostEqual(row["onset_bias_ms"], 0, delta=1)

    def test_errors_count_missed_and_extra(self):
        from compare import summarize

        ref = load_reference(REFERENCE)
        take = performed(ref)
        take = take[:3] + take[4:] + [Heard(40, 0.2, 0.1)]  # one missed, one junk note
        row = summarize(compare(ref, take))
        self.assertEqual(row["missed"], 1)
        self.assertEqual(row["extra"], 1)
        self.assertEqual(row["errors"], 2)
