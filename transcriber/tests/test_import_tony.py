import unittest

from tools.import_tony import truth_from_csv


def hz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


class TonyImportTests(unittest.TestCase):
    def test_reads_onset_frequency_duration(self):
        text = f"1.0,{hz(60):.3f},0.5\n1.5,{hz(62):.3f},0.5\n"
        truth = truth_from_csv(text)
        self.assertEqual([n["pitch"] for n in truth["notes"]], [60, 62])
        self.assertEqual((truth["from_s"], truth["to_s"]), (1.0, 2.0))

    def test_skips_header_and_extra_columns(self):
        text = "onset,frequency,duration,label\n" + f"2.0,{hz(57):.3f},0.25,a\n"
        self.assertEqual(truth_from_csv(text)["notes"][0]["pitch"], 57)

    def test_singer_sharp_throughout_is_on_the_grid(self):
        # 45 cents sharp: plain rounding would put every note a semitone up or down at random.
        notes = [60.45, 62.45, 64.45, 65.45]
        text = "".join(f"{k * 0.5:.2f},{hz(m):.3f},0.4\n" for k, m in enumerate(notes))
        truth = truth_from_csv(text)
        self.assertEqual([n["pitch"] for n in truth["notes"]], [60, 62, 64, 65])
        self.assertAlmostEqual(truth["tuning_offset_cents"], 45, delta=1)

    def test_onset_duration_frequency_order(self):
        text = f"1.0,0.5,{hz(64):.3f}\n"
        self.assertEqual(truth_from_csv(text)["notes"][0]["pitch"], 64)

    def test_no_notes_is_an_error(self):
        with self.assertRaises(ValueError):
            truth_from_csv("onset,frequency,duration\n")
