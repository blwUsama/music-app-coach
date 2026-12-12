import unittest

import numpy as np

import tracking


def sine(hz: float, seconds: float, amplitude: float = 0.3) -> np.ndarray:
    t = np.arange(int(seconds * tracking.SAMPLE_RATE)) / tracking.SAMPLE_RATE
    return amplitude * np.sin(2 * np.pi * hz * t)


class PyinTests(unittest.TestCase):
    def test_a3_is_tracked_within_ten_cents(self):
        track = tracking.track_pyin(sine(220, 1.0), 65, 1050)
        voiced = ~np.isnan(track.f0_hz)
        self.assertGreater(voiced.mean(), 0.8)
        cents = np.nanmedian(track.cents()) - 5700  # A3 = MIDI 57
        self.assertLess(abs(cents), 10)

    def test_grid_is_ten_ms_and_arrays_line_up(self):
        track = tracking.track_pyin(sine(330, 0.5), 65, 1050)
        self.assertAlmostEqual(track.dt, 0.01)
        self.assertEqual(len(track.times), len(track.f0_hz))
        self.assertEqual(len(track.rms_db), len(track.f0_hz))
        self.assertEqual(len(track.voiced_prob), len(track.f0_hz))

    def test_silence_is_unvoiced_and_quiet(self):
        audio = np.concatenate([np.zeros(tracking.SAMPLE_RATE // 2), sine(220, 0.5)])
        track = tracking.track_pyin(audio, 65, 1050)
        first = track.times < 0.4
        self.assertTrue(np.isnan(track.f0_hz[first]).all())
        self.assertLess(track.rms_db[first].max(), track.rms_db[~first].max() - 40)


class ModeDetectionTests(unittest.TestCase):
    def test_pure_high_tone_is_whistle(self):
        import modes

        self.assertEqual(modes.detect(sine(1400, 1.0), tracking.SAMPLE_RATE), modes.WHISTLE)

    def test_low_tone_with_harmonics_is_voice(self):
        import modes

        voice = sum(sine(150 * k, 1.0, 0.3 / k) for k in range(1, 12))
        self.assertEqual(modes.detect(voice, tracking.SAMPLE_RATE), modes.VOICE)

    def test_aliases(self):
        import modes

        self.assertEqual(modes.family("hum"), modes.VOICE)
        self.assertEqual(modes.family("Whistle"), modes.WHISTLE)
        with self.assertRaises(ValueError):
            modes.family("yodel")
