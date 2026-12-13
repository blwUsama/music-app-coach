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


class DriftTests(unittest.TestCase):
    def melody(self, seconds_per_note=0.4, repeats=8):
        steps = [60, 62, 64, 65, 67, 65, 64, 62] * repeats
        return curve(*[(m, seconds_per_note) for m in steps])

    def test_follows_a_singer_going_flat(self):
        # Over a semitone of drift, "60 sung 90 cents flat" and "59 sung 10 sharp" sound
        # the same, so the track may sit a whole semitone off; it must follow the shape.
        cents = self.melody()
        drift = np.linspace(30, -90, len(cents))  # 30 sharp to 90 flat
        track = segment.tuning_track(cents + drift, DT)
        middle = slice(len(cents) // 4, 3 * len(cents) // 4)
        self.assertLess(np.ptp(track[middle] - drift[middle]), 15)

    def test_steady_singer_gives_a_flat_track(self):
        track = segment.tuning_track(self.melody() - 35, DT)
        self.assertLess(np.ptp(track), 10)
        self.assertAlmostEqual(float(np.median(track)), -35, delta=5)

    def test_drifting_take_keeps_the_melody(self):
        cents = self.melody(repeats=6)
        drifted = cents + np.linspace(30, -90, len(cents))
        mask = np.isfinite(drifted)
        follow = [s.pitch for s in segment.quantize(drifted - segment.tuning_track(drifted, DT), mask, DT)]
        intended = [60, 62, 64, 65, 67, 65, 64, 62] * 6
        self.assertEqual(len(follow), len(intended))
        self.assertEqual(np.diff(follow).tolist(), np.diff(intended).tolist())  # every interval right

    def test_steady_take_is_unchanged_by_following(self):
        cents = self.melody() + 42  # near the edge, but steady
        mask = np.isfinite(cents)
        once = [s.pitch for s in segment.quantize(cents - segment.tuning_offset(cents, DT), mask, DT)]
        follow = [s.pitch for s in segment.quantize(cents - segment.tuning_track(cents, DT), mask, DT)]
        self.assertEqual(follow, once)


class VoicingMaskTests(unittest.TestCase):
    def mask(self, cents, prob=None, db=None):
        prob = np.where(np.isfinite(cents), 0.4, 0.01) if prob is None else prob
        db = np.where(np.isfinite(cents), -20.0, -70.0) if db is None else db
        return segment.voicing_mask(cents, prob, db, DT)

    def test_hysteresis_keeps_a_doubtful_frame_inside_a_note(self):
        prob = np.array([0.01, 0.3, 0.3, 0.08, 0.3, 0.01])
        self.assertEqual(segment.hysteresis(prob, 0.15, 0.05).tolist(), [False, True, True, True, True, False])

    def test_short_same_pitch_dropout_is_filled(self):
        # The tracker blinks while the voice carries on at the same loudness.
        cents = curve((64, 0.3), (None, 0.03), (64, 0.3))
        self.assertTrue(self.mask(cents, db=np.full(len(cents), -20.0)).all())

    def test_short_same_pitch_gap_with_a_loudness_dip_stays_a_split(self):
        cents = curve((64, 0.3), (None, 0.03), (64, 0.3))
        db = np.full(len(cents), -20.0)
        db[30:33] = -32  # the "d" of "da, da"
        self.assertEqual(len(segment.runs(self.mask(cents, db=db))), 2)

    def test_short_dropout_between_different_pitches_stays_a_boundary(self):
        cents = curve((64, 0.3), (None, 0.03), (67, 0.3))
        self.assertEqual(len(segment.runs(self.mask(cents))), 2)

    def test_long_silence_stays_silent(self):
        cents = curve((64, 0.3), (None, 0.2), (64, 0.3))
        self.assertEqual(len(segment.runs(self.mask(cents))), 2)

    def test_quiet_frames_are_gated_even_with_a_pitch(self):
        cents = curve((64, 0.6))
        db = np.full(len(cents), -20.0)
        db[:20] = -20 - segment.ENERGY_GATE_DB - 10  # near-silence under the gate
        mask = self.mask(cents, db=db)
        self.assertFalse(mask[:20].any())
        self.assertTrue(mask[20:].all())


def notes(cents):
    mask = np.isfinite(cents)
    return [(s.pitch, s.first, s.end) for s in segment.quantize(cents, mask, DT)]


class QuantizerTests(unittest.TestCase):
    def test_vibrato_on_a_held_note_stays_one_note(self):
        cents = curve((64, 1.5), vibrato_cents=80, vibrato_hz=6)
        self.assertEqual([p for p, _, _ in notes(cents)], [64])

    def test_step_gives_two_notes_with_the_boundary_in_place(self):
        cents = curve((64, 0.5), (67, 0.5))
        found = notes(cents)
        self.assertEqual([p for p, _, _ in found], [64, 67])
        self.assertLessEqual(abs(found[1][1] - 50), 2)  # within 20 ms of the true change

    def test_short_blip_is_ignored(self):
        cents = curve((64, 0.4), (66, 0.04), (64, 0.4))
        self.assertEqual([p for p, _, _ in notes(cents)], [64])

    def test_scoop_leaves_at_most_a_short_piece_before_the_note(self):
        # The piece is absorbed by clean-up (see CleanUpTests); here only its size matters.
        cents = np.concatenate([scoop(61, 64, 0.1), curve((64, 0.5))])
        found = notes(cents)
        self.assertEqual(found[-1][0], 64)
        self.assertTrue(all(end - first <= 10 for _, first, end in found[:-1]))

    def test_silence_splits_repeated_notes(self):
        cents = curve((64, 0.3), (None, 0.1), (64, 0.3))
        self.assertEqual([p for p, _, _ in notes(cents)], [64, 64])

    def test_semitone_steps_with_vibrato(self):
        cents = curve((64, 0.4), (65, 0.4), (64, 0.4), (62, 0.4), vibrato_cents=40)
        self.assertEqual([p for p, _, _ in notes(cents)], [64, 65, 64, 62])

    def test_cents_off_is_kept(self):
        cents = curve((64, 0.5), offset_cents=-30)
        found = segment.quantize(cents, np.isfinite(cents), DT)
        self.assertEqual(found[0].pitch, 64)
        self.assertAlmostEqual(found[0].cents_off, -30, delta=1)


class CleanUpTests(unittest.TestCase):
    def test_scoop_piece_joins_the_note(self):
        cents = np.concatenate([scoop(61, 64, 0.1), curve((64, 0.5))])
        found = segment.absorb_short(segment.quantize(cents, np.isfinite(cents), DT), min_frames=12)
        self.assertEqual([(s.pitch, s.first, s.end) for s in found], [(64, 0, 60)])

    def test_short_piece_joins_the_closer_pitch(self):
        pieces = [segment.Segment(0, 30, 64, 0), segment.Segment(30, 35, 66, 0), segment.Segment(35, 70, 67, 0)]
        found = segment.absorb_short(pieces, min_frames=10)
        self.assertEqual([(s.pitch, s.first, s.end) for s in found], [(64, 0, 30), (67, 30, 70)])

    def test_isolated_short_note_is_left_for_the_caller(self):
        pieces = [segment.Segment(0, 30, 64, 0), segment.Segment(40, 45, 66, 0)]
        self.assertEqual(len(segment.absorb_short(pieces, min_frames=10)), 2)


class SlideInTests(unittest.TestCase):
    def fold(self, cents):
        pieces = segment.quantize(cents, np.isfinite(cents), DT)
        return [(s.pitch, s.first, s.end) for s in segment.fold_slide_ins(pieces, cents, DT)]

    def test_slow_slide_into_a_phrase_is_part_of_the_note(self):
        cents = np.concatenate([curve((None, 0.2)), scoop(44, 48, 0.3), curve((48, 0.6))])
        self.assertEqual(self.fold(cents), [(48, 20, 110)])

    def test_held_pickup_note_stays(self):
        cents = np.concatenate([curve((None, 0.2), (46, 0.2), (48, 0.6))])
        self.assertEqual([p for p, _, _ in self.fold(cents)], [46, 48])

    def test_slide_between_notes_mid_phrase_is_left_alone(self):
        cents = np.concatenate([curve((44, 0.5)), scoop(44, 48, 0.3), curve((48, 0.6))])
        pieces = segment.quantize(cents, np.isfinite(cents), DT)
        self.assertEqual(segment.fold_slide_ins(pieces, cents, DT)[1:], pieces[1:])


class OctaveTests(unittest.TestCase):
    def test_short_octave_jump_is_folded_back(self):
        cents = curve((52, 0.4), (64, 0.06), (52, 0.4))
        folded = segment.fold_octave_blips(cents, DT)
        self.assertTrue(np.allclose(folded, 5200))

    def test_held_octave_leap_is_kept(self):
        cents = curve((52, 0.4), (64, 0.4))
        np.testing.assert_array_equal(segment.fold_octave_blips(cents, DT), cents)

    def test_short_fifth_is_not_an_octave_error(self):
        cents = curve((52, 0.4), (59, 0.06), (52, 0.4))
        np.testing.assert_array_equal(segment.fold_octave_blips(cents, DT), cents)

    def test_far_out_of_range_stretch_is_folded_toward_the_centre(self):
        cents = curve((52, 1.0), (55, 0.3), (69, 0.3), (52, 1.0))  # 69 is 17 above the centre
        folded = segment.fold_into_range(cents)
        self.assertTrue(np.allclose(folded[130:160], 5700))
        self.assertTrue(np.allclose(folded[100:130], 5500))

    def test_short_note_an_octave_off_both_neighbours_is_folded(self):
        pieces = [segment.Segment(0, 30, 64, 0), segment.Segment(30, 45, 77, 0), segment.Segment(45, 80, 65, 0)]
        self.assertEqual([s.pitch for s in segment.fold_octave_notes(pieces, DT)], [64, 65, 65])

    def test_long_octave_note_is_kept(self):
        pieces = [segment.Segment(0, 30, 64, 0), segment.Segment(30, 80, 76, 0), segment.Segment(80, 110, 64, 0)]
        self.assertEqual([s.pitch for s in segment.fold_octave_notes(pieces, DT)], [64, 76, 64])


class ConfidenceTests(unittest.TestCase):
    def test_steady_voiced_note_is_confident(self):
        self.assertGreater(segment.confidence(curve((64, 0.5)), np.full(50, 0.6)), 0.95)

    def test_wobbly_or_doubtful_notes_are_less_confident(self):
        steady = segment.confidence(curve((64, 0.5)), np.full(50, 0.6))
        wobbly = segment.confidence(curve((64, 0.5), vibrato_cents=90), np.full(50, 0.6))
        doubtful = segment.confidence(curve((64, 0.5)), np.full(50, 0.1))
        self.assertLess(wobbly, steady)
        self.assertLess(doubtful, 0.3)


def envelope(*parts) -> np.ndarray:
    """(dB, seconds) pieces -> a loudness curve."""
    return np.concatenate([np.full(round(sec / DT), db) for db, sec in parts])


class DipSplitTests(unittest.TestCase):
    def split(self, cents, db):
        seg = segment.quantize(cents, np.isfinite(cents), DT)
        return [(s.pitch, s.first, s.end) for s in segment.split_at_dips(seg, cents, db, DT, min_frames=12)]

    def test_six_db_dip_splits_a_repeated_note(self):
        cents = curve((64, 0.6))
        db = envelope((-20, 0.28), (-28, 0.04), (-20, 0.28))
        found = self.split(cents, db)
        self.assertEqual([p for p, _, _ in found], [64, 64])
        self.assertLessEqual(abs(found[1][1] - 30), 3)

    def test_two_db_ripple_does_not_split(self):
        cents = curve((64, 0.6))
        t = np.arange(60) * DT
        db = -20 + 1.0 * np.sin(2 * np.pi * 6 * t)
        self.assertEqual(len(self.split(cents, db)), 1)

    def test_dip_too_close_to_the_end_does_not_leave_a_sliver(self):
        cents = curve((64, 0.6))
        db = envelope((-20, 0.53), (-30, 0.03), (-20, 0.04))
        self.assertEqual(len(self.split(cents, db)), 1)


class RobustnessTests(unittest.TestCase):
    def test_piece_without_any_pitch_is_skipped_not_a_crash(self):
        cents = np.array([np.nan] * 5)
        self.assertIsNone(segment._segment(cents, 0, 5, 0, DT))

    def test_gap_filled_dropout_at_a_note_change_does_not_crash(self):
        cents = curve((64, 0.3), (None, 0.03), (64, 0.01), (67, 0.3))
        mask = np.ones(len(cents), dtype=bool)  # as if gap fill had bridged the dropout
        found = segment.quantize(cents, mask, DT)
        self.assertEqual([s.pitch for s in found], [64, 67])

    def test_single_dropout_inside_a_steady_note_does_not_poison_the_pitch(self):
        cents = curve((64, 1.2))
        cents[57] = np.nan  # gap-filled frame: the mask says voiced, the curve has no pitch
        found = segment.quantize(cents, np.ones(len(cents), dtype=bool), DT)
        self.assertEqual([s.pitch for s in found], [64])


class OnsetTests(unittest.TestCase):
    def test_late_voicing_moves_back_to_the_loudness_rise(self):
        db = envelope((-70, 0.2), (-20, 0.5))
        late = [segment.Segment(23, 70, 48, 0)]  # voicing came 30 ms after the voice did
        self.assertEqual(segment.onsets_from_loudness(late, db, DT)[0].first, 20)

    def test_never_reaches_into_the_previous_note_or_past_the_lookback(self):
        db = np.full(100, -20.0)
        notes = [segment.Segment(0, 40, 48, 0), segment.Segment(45, 100, 50, 0)]
        moved = segment.onsets_from_loudness(notes, db, DT)
        self.assertEqual(moved[1].first, 40)

    def test_note_after_a_pitch_change_is_left_alone(self):
        notes = [segment.Segment(0, 40, 48, 0), segment.Segment(40, 100, 50, 0)]
        self.assertEqual(segment.onsets_from_loudness(notes, np.full(100, -20.0), DT)[1].first, 40)


class VibratoPitchTests(unittest.TestCase):
    def test_wide_vibrato_note_gets_its_centre_pitch(self):
        for phase_shift in range(0, 20, 3):  # wherever the note starts in the cycle
            cents = curve((None, phase_shift * DT), (64, 1.0), vibrato_cents=80)
            found = [s.pitch for s in segment.quantize(cents, np.isfinite(cents), DT)]
            self.assertEqual(found, [64], f"shift {phase_shift}")


def notes_v2(cents):
    return [(s.pitch, s.first, s.end) for s in segment.quantize_v2(cents, np.isfinite(cents), DT)]


class OptimalFitTests(unittest.TestCase):
    def test_vibrato_stays_one_note(self):
        self.assertEqual([p for p, _, _ in notes_v2(curve((64, 1.5), vibrato_cents=80))], [64])

    def test_step_is_found_exactly(self):
        found = notes_v2(curve((64, 0.5), (67, 0.5)))
        self.assertEqual([p for p, _, _ in found], [64, 67])
        self.assertLessEqual(abs(found[1][1] - 50), 1)

    def test_semitone_steps_with_vibrato(self):
        cents = curve((64, 0.3), (65, 0.3), (64, 0.3), (62, 0.3), vibrato_cents=40)
        self.assertEqual([p for p, _, _ in notes_v2(cents)], [64, 65, 64, 62])

    def test_short_blip_is_absorbed_by_clean_up(self):
        # v2 isolates a 40 ms blip (it really is a different pitch); clean-up absorbs it, as in v1.
        cents = curve((64, 0.4), (66, 0.04), (64, 0.4))
        found = segment.absorb_short(segment.quantize_v2(cents, np.isfinite(cents), DT), min_frames=12)
        self.assertEqual([s.pitch for s in segment._merge_same_pitch(found)], [64])
