import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools.score_truth import in_stretch, resolve


class ScoreTruthTests(unittest.TestCase):
    def test_truth_file_finds_its_recording(self):
        with tempfile.TemporaryDirectory() as folder:
            audio = Path(folder) / "take.wav"
            audio.write_bytes(b"")
            found, truth = resolve(str(Path(folder) / "truth" / "take.truth.json"), Path(folder))
            self.assertEqual(found, audio)
            self.assertEqual(truth.name, "take.truth.json")

    def test_audio_finds_truth_next_to_it(self):
        audio, truth = resolve("takes/synthetic/x.wav", Path("unused"))
        self.assertEqual(truth, Path("takes/synthetic/x.truth.json"))

    def test_only_notes_in_the_annotated_stretch_count(self):
        heard = [SimpleNamespace(start=t) for t in (1.0, 32.8, 40.0, 49.0)]
        kept = in_stretch(heard, {"from_s": 33.0, "to_s": 48.5})
        self.assertEqual([h.start for h in kept], [32.8, 40.0])


class KeyShiftTests(unittest.TestCase):
    def test_whole_take_a_semitone_low_scores_full_marks_in_key_view(self):
        from tools.score_truth import score

        truth = [{"pitch": 60 + k, "start": k * 0.5, "end": k * 0.5 + 0.4} for k in range(6)]
        heard = [SimpleNamespace(pitch=n["pitch"] - 1, start=n["start"], end=n["end"]) for n in truth]
        row = score(truth, heard)
        self.assertEqual(row["f_onset"], 0)
        self.assertEqual((row["f_key"], row["key_shift"]), (1.0, 1))
