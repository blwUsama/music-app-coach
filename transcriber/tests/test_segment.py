import unittest

import numpy as np

import segment

DT = 0.01  # the tracker's 10 ms grid


def curve(*parts, vibrato_cents: float = 0, vibrato_hz: float = 6, offset_cents: float = 0) -> np.ndarray:
    """(midi or None, seconds) pieces -> a cents curve with NaN for silence, optional vibrato and detuning."""
    values = []
    for midi, seconds in parts:
        n = round(seconds / DT)
        values += [np.nan if midi is None else midi * 100.0] * n
    cents = np.array(values) + offset_cents
    t = np.arange(len(cents)) * DT
    return cents + vibrato_cents * np.sin(2 * np.pi * vibrato_hz * t)


def scoop(from_midi: float, to_midi: float, seconds: float) -> np.ndarray:
    return np.linspace(from_midi * 100, to_midi * 100, round(seconds / DT))


class TuningOffsetTests(unittest.TestCase):
    def test_in_tune_take_has_no_offset(self):
        self.assertAlmostEqual(segment.tuning_offset(curve((64, 1), (67, 1)), DT), 0, delta=1)

    def test_flat_take_with_scoops_and_vibrato(self):
        held = curve((64, 1), (None, 0.2), (67, 1), vibrato_cents=40, offset_cents=-35)
        scoops = scoop(62, 64, 0.15) - 35
        cents = np.concatenate([scoops, held, scoops])
        self.assertAlmostEqual(segment.tuning_offset(cents, DT), -35, delta=5)

    def test_offset_wraps_around_the_grid(self):
        # 45 cents sharp of E4 sits 55 cents flat of F4: the grid can't tell, the answer is ±50 at most
        offset = segment.tuning_offset(curve((64, 1), offset_cents=45), DT)
        self.assertAlmostEqual(offset, 45, delta=1)

    def test_too_little_voice_gives_zero(self):
        self.assertEqual(segment.tuning_offset(curve((None, 1), (64, 0.05)), DT), 0.0)


class VoicingMaskTests(unittest.TestCase):
    def mask(self, cents, prob=None, db=None):
        prob = np.where(np.isfinite(cents), 0.4, 0.01) if prob is None else prob
        db = np.where(np.isfinite(cents), -20.0, -70.0) if db is None else db
        return segment.voicing_mask(cents, prob, db, DT)

    def test_hysteresis_keeps_a_doubtful_frame_inside_a_note(self):
        prob = np.array([0.01, 0.3, 0.3, 0.08, 0.3, 0.01])
        self.assertEqual(segment.hysteresis(prob, 0.15, 0.05).tolist(), [False, True, True, True, True, False])

    def test_short_same_pitch_dropout_is_filled(self):
        cents = curve((64, 0.3), (None, 0.03), (64, 0.3))
        self.assertTrue(self.mask(cents).all())

    def test_short_dropout_between_different_pitches_stays_a_boundary(self):
        cents = curve((64, 0.3), (None, 0.03), (67, 0.3))
        self.assertEqual(len(segment.runs(self.mask(cents))), 2)

    def test_long_silence_stays_silent(self):
        cents = curve((64, 0.3), (None, 0.2), (64, 0.3))
        self.assertEqual(len(segment.runs(self.mask(cents))), 2)

    def test_quiet_frames_are_gated_even_with_a_pitch(self):
        cents = curve((64, 0.6))
        db = np.full(len(cents), -20.0)
        db[:20] = -60  # breathy start, 40 dB down
        mask = self.mask(cents, db=db)
        self.assertFalse(mask[:20].any())
        self.assertTrue(mask[20:].all())
