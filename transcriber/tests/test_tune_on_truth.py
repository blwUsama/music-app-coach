import unittest

import segment
from tools.tune_on_truth import DEFAULT, SPACE, apply, objective


class TunerTests(unittest.TestCase):
    def test_defaults_are_the_live_values(self):
        for knob, value in DEFAULT.items():
            if knob.startswith("segment."):
                self.assertEqual(getattr(segment, knob.split(".")[1]), value, knob)

    def test_apply_sets_and_restores(self):
        apply({**DEFAULT, "segment.DIP_DB": 3.0})
        self.assertEqual(segment.DIP_DB, 3.0)
        apply(DEFAULT)
        self.assertEqual(segment.DIP_DB, SPACE["segment.DIP_DB"][0])

    def test_objective_averages_presence_and_steps(self):
        self.assertEqual(objective({"f_notes": 0.8, "interval_acc": 0.6}), 0.7)
        self.assertEqual(objective({"f_notes": 0.8, "interval_acc": None}), 0.4)
