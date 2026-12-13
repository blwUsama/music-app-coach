import unittest
from types import SimpleNamespace

import numpy as np

from tools.listen import SAMPLE_RATE, render


class ListenTests(unittest.TestCase):
    def test_note_sounds_only_where_it_was_heard(self):
        y = render([SimpleNamespace(pitch=69, start=1.0, duration=0.5)], seconds=3.0, shift=0)
        second = lambda a, b: np.abs(y[int(a * SAMPLE_RATE):int(b * SAMPLE_RATE)]).max()
        self.assertEqual(second(0.0, 0.99), 0)
        self.assertGreater(second(1.1, 1.4), 0.1)
        self.assertEqual(second(1.6, 3.0), 0)

    def test_note_past_the_end_does_not_crash(self):
        render([SimpleNamespace(pitch=60, start=2.9, duration=5.0)], seconds=3.0, shift=12)
