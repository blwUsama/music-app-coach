"""Audio file in, single-voice melody out. Shared by app.py and tools/compare_take.py.

Two engines, chosen by Settings.engine so the old one stays one flag away:

basic-pitch (v0):
1. Basic Pitch, cleaned up (cleanup.py). Notes under 120 ms are dropped: humming
   wobbles, and Basic Pitch turns every wobble into a short extra note.
2. Stretches where Basic Pitch heard whistle-high notes are re-done with pYIN
   (whistle.py), which hears whistling far better.

pyin: pYIN pitch track over the mode's range (tracking.py, modes.py), turned
into notes by the segmenter.

Tuned on recorded takes of a known melody; see README "Tuning against a known melody".
"""

from dataclasses import dataclass

from cleanup import Note, clean, from_basic_pitch

BASIC_PITCH = "basic-pitch"
PYIN = "pyin"
CREPE = "crepe"  # torchcrepe tiny + segmenter; needs torch (requirements-crepe.txt)
ENGINES = (BASIC_PITCH, PYIN, CREPE)
HOLD = "hold"  # whistle.py's segmenter, from v0
V1 = "v1"  # segment.py: tuning offset, voicing hysteresis, hysteresis quantizer
V2 = "v2"  # segment.py with the optimal piecewise-constant fit instead of the hysteresis quantizer
SEGMENTERS = (HOLD, V1, V2)


@dataclass(frozen=True)
class Settings:
    min_note_ms: float = 120
    onset_threshold: float = 0.5
    frame_threshold: float = 0.3
    min_frequency_hz: float | None = 60  # below any voice or instrument we expect; drops rumble
    max_frequency_hz: float | None = None
    whistle_pyin: bool = True
    engine: str = PYIN  # basic-pitch is v0, kept selectable
    mode: str = "auto"  # hum, sing, whistle or auto (pyin engine only)
    segmenter: str = V1  # pyin engine only
    tuning: str = "global"  # v1/v2 segmenter: "global" offset, or "follow" the singer's drift


@dataclass
class Result:
    notes: list[Note]
    whistle_regions: list[tuple[float, float]]
    engine_note: str = ""
    tuning_offset_cents: float | None = None  # engines that measure it (pyin + v1)

    @property
    def method(self) -> str:
        if self.engine_note:
            return self.engine_note
        if not self.whistle_regions:
            return "basic-pitch"
        spans = ", ".join(f"{a:.1f}-{b:.1f} s" for a, b in self.whistle_regions)
        return f"basic-pitch + pyin for whistling at {spans}"


def transcribe(path: str, model, duration_s: float, settings: Settings = Settings(), monophonic: bool = True) -> Result:
    if settings.engine in (PYIN, CREPE):
        return _transcribe_pyin(path, settings)
    if settings.engine != BASIC_PITCH:
        raise ValueError(f"Unknown engine {settings.engine!r}; use one of {ENGINES}")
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


def _transcribe_pyin(path: str, settings: Settings) -> Result:
    import modes
    import tracking

    family = modes.family(settings.mode)
    audio = tracking.load(path)
    if family != modes.AUTO:
        parts = [(0.0, len(audio) / tracking.SAMPLE_RATE, family)]
    else:
        # A take may hum one phrase and whistle the next: each stretch is tracked in its own range.
        parts = modes.regions(audio, tracking.SAMPLE_RATE)
    notes: list[Note] = []
    offsets: list[tuple[float, float]] = []  # (seconds, offset) per stretch
    for start, end, part_family in parts:
        a, b = int(start * tracking.SAMPLE_RATE), int(end * tracking.SAMPLE_RATE)
        part_notes, offset = _track_and_segment(audio[a:b], part_family, settings)
        notes += [Note(n.pitch, n.start + start, n.end + start, n.amplitude, n.cents_off, n.confidence)
                  for n in part_notes]
        if offset is not None:
            offsets.append((end - start, offset))
    notes = [n for n in notes if n.duration >= settings.min_note_ms / 1000]
    # Report the longest stretch's tuning: one number for the take, as before.
    offset = max(offsets)[1] if offsets else None
    ranges = ", ".join(f"{f} {s:.1f}-{e:.1f} s" for s, e, f in parts) if len(parts) > 1 else f"{parts[0][2]} range"
    return Result(notes, [], f"{settings.engine} ({ranges}) + {settings.segmenter} segmenter", offset)


def _track_and_segment(audio, family: str, settings: Settings) -> tuple[list[Note], float | None]:
    """Notes (times from the start of this audio) and the tuning offset, if measured."""
    import librosa

    import modes
    import tracking
    import whistle

    if settings.engine == CREPE:
        track = tracking.track_crepe(audio, *modes.RANGES_HZ[family])
    else:
        track = tracking.track_pyin(audio, *modes.RANGES_HZ[family])
    if settings.segmenter == HOLD:
        onsets = librosa.onset.onset_detect(y=audio, sr=tracking.SAMPLE_RATE, hop_length=tracking.HOP, units="frames")
        return whistle.track_to_notes(track.f0_hz, track.voiced_prob, set(onsets.tolist()), track.dt), None
    if settings.segmenter in (V1, V2):
        return _notes_v1(track, settings.min_note_ms, settings.segmenter, settings.tuning)
    raise ValueError(f"Unknown segmenter {settings.segmenter!r}; use one of {SEGMENTERS}")


def _notes_v1(track, min_note_ms: float, version: str = V1, tuning: str = "global") -> tuple[list[Note], float]:
    import numpy as np

    import segment

    take = segment.transcribe(track, min_note_ms, version, tuning)
    notes = [Note(s.pitch, s.first * track.dt, s.end * track.dt,
                  round(float(np.mean(track.voiced_prob[s.first:s.end])), 3), s.cents_off, c)
             for s, c in zip(take.segments, take.confidences)]
    return notes, take.tuning_offset_cents
