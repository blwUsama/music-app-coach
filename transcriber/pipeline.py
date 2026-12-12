"""Audio file in, single-voice melody out. Shared by app.py and tools/compare_take.py.

1. Basic Pitch, cleaned up (cleanup.py). Notes under 120 ms are dropped: humming
   wobbles, and Basic Pitch turns every wobble into a short extra note.
2. Stretches where Basic Pitch heard whistle-high notes are re-done with pYIN
   (whistle.py), which hears whistling far better.

Tuned on recorded takes of a known melody; see README "Tuning against a known melody".
"""

from dataclasses import dataclass

from cleanup import Note, clean, from_basic_pitch


@dataclass(frozen=True)
class Settings:
    min_note_ms: float = 120
    onset_threshold: float = 0.5
    frame_threshold: float = 0.3
    min_frequency_hz: float | None = 60  # below any voice or instrument we expect; drops rumble
    max_frequency_hz: float | None = None
    whistle_pyin: bool = True


@dataclass
class Result:
    notes: list[Note]
    whistle_regions: list[tuple[float, float]]

    @property
    def method(self) -> str:
        if not self.whistle_regions:
            return "basic-pitch"
        spans = ", ".join(f"{a:.1f}-{b:.1f} s" for a, b in self.whistle_regions)
        return f"basic-pitch + pyin for whistling at {spans}"


def transcribe(path: str, model, duration_s: float, settings: Settings = Settings(), monophonic: bool = True) -> Result:
    from basic_pitch.inference import predict

    _, _, events = predict(
        path, model,
        onset_threshold=settings.onset_threshold,
        frame_threshold=settings.frame_threshold,
        minimum_note_length=max(10.0, settings.min_note_ms),
        minimum_frequency=settings.min_frequency_hz,
        maximum_frequency=settings.max_frequency_hz,
    )
    notes = clean(from_basic_pitch(events), monophonic=monophonic, min_duration_s=settings.min_note_ms / 1000)
    if not settings.whistle_pyin:
        return Result(notes, [])

    import whistle

    regions = whistle.high_regions(notes, duration_s)
    if not regions:
        return Result(notes, [])

    import librosa

    audio, sr = librosa.load(path, sr=22050, mono=True)
    replacements = [n for a, b in regions for n in whistle.transcribe_region(audio, sr, a, b)]
    return Result(whistle.replace_regions(notes, regions, replacements), regions)
