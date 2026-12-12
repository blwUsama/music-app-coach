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
