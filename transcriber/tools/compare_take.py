"""Transcribe takes of a known melody and report what the transcriber got wrong.

One reference, many takes (a full report per take):
  .venv/Scripts/python tools/compare_take.py takes/beat-it.ref takes/*.wav --pickup 0.5

Every take in a manifest, one summary row each, against a saved baseline:
  .venv/Scripts/python tools/compare_take.py --manifest takes/manifest.json --summary \
      --baseline takes/scores/v0.json [--save takes/scores/new.json]

A take can be audio (transcribed here, exactly as app.py does, with the settings
below) or a .json saved by the transcriber (its "played" notes). Takes recorded
through the app are kept in takes/inbox/ when the transcriber runs with
TRANSCRIBER_KEEP_DIR set (scripts/dev.ps1 does this).

Manifest: a JSON list of passes; one recording may hold several (see
tools/examples/manifest.example.json). Paths are relative to the manifest's folder.
"""

import argparse
import dataclasses
import json
import os
import statistics
import sys
from dataclasses import dataclass, field
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pipeline  # noqa: E402
from compare import Heard, compare, error_rate, format_report, load_reference, note_name, summarize  # noqa: E402

AUDIO = {".wav", ".mp3", ".ogg", ".flac"}


@dataclass
class Entry:
    """One pass of a melody inside a recording."""

    file: Path
    ref: Path
    mode: str = "auto"  # hum, sing, whistle or auto
    bars: int | None = None
    pickup: float = 0
    beats_per_bar: float = 4
    from_s: float = 0
    to_s: float = float("inf")
    singer: str = ""
    provisional: bool = False
    notes: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def id(self) -> str:
        window = f"@{self.from_s:g}-{self.to_s:g}" if self.from_s or self.to_s != float("inf") else ""
        return f"{self.file.stem}{window}"


def load_manifest(path: Path) -> list[Entry]:
    folder = path.parent
    known = set(Entry.__dataclass_fields__) - {"extra"}
    entries = []
    for item in json.loads(path.read_text(encoding="utf-8")):
        if item.get("skip"):
            continue
        fields = {k: v for k, v in item.items() if k in known}
        fields["file"] = folder / item["file"]
        fields["ref"] = folder / item["ref"]
        if fields.get("to_s") is None:
            fields["to_s"] = float("inf")
        entries.append(Entry(**fields, extra={k: v for k, v in item.items() if k not in known}))
    return entries


class Transcriber:
    """Transcribes each audio file once per run; manifest passes share recordings."""

    def __init__(self, settings: pipeline.Settings):
        self.settings = settings
        self.model = None
        self.cache: dict[tuple[Path, str], tuple[list[Heard], str]] = {}

    def heard(self, path: Path, mode: str = "auto") -> tuple[list[Heard], str]:
        key = (path, mode)
        if key not in self.cache:
            self.cache[key] = self._transcribe(path, mode)
        return self.cache[key]

    def _transcribe(self, path: Path, mode: str) -> tuple[list[Heard], str]:
        if path.suffix.lower() == ".json":
            played = json.loads(path.read_text(encoding="utf-8"))["played"]
            return [Heard(p["pitch"], p["time"], p["duration"]) for p in played], "notes saved by the transcriber"
        settings = self.settings
        if mode != "auto":
            settings = dataclasses.replace(settings, mode=mode)
        if self.model is None and settings.engine == pipeline.BASIC_PITCH:
            from basic_pitch import ICASSP_2022_MODEL_PATH
            from basic_pitch.inference import Model

            self.model = Model(ICASSP_2022_MODEL_PATH)
        import soundfile

        result = pipeline.transcribe(str(path), self.model, soundfile.info(str(path)).duration, settings)
        s = settings
        if s.engine != pipeline.BASIC_PITCH:
            return [Heard(n.pitch, n.start, n.duration) for n in result.notes], result.method
        source = (f"onset {s.onset_threshold}, frame {s.frame_threshold}, min note {s.min_note_ms:.0f} ms, "
                  f"from {s.min_frequency_hz or 0:.0f} Hz; {result.method}")
        return [Heard(n.pitch, n.start, n.duration) for n in result.notes], source


def reference_for(entry: Entry, cache: dict) -> list:
    if entry.ref not in cache:
        cache[entry.ref] = load_reference(entry.ref.read_text(encoding="utf-8"))
    ref = cache[entry.ref]
    if entry.bars:
        ref = [r for r in ref if r.bar(entry.beats_per_bar, entry.pickup) <= entry.bars]
    return ref


# ---------- summary table ----------

COLUMNS = ["right", "near", "octave", "wrong", "missed", "extra"]


def _fmt(value, width: int) -> str:
    return f"{'-' if value is None else value:>{width}}"


def print_summary(rows: dict[str, dict], baseline: dict[str, dict] | None) -> None:
    header = f"{'take':32} {'mode':7} " + " ".join(f"{c[:6]:>6}" for c in COLUMNS) + "   err%   bias spread"
    if baseline:
        header += "   v0 err%  delta"
    print(header)
    print("-" * len(header))
    for key, row in rows.items():
        line = (f"{key[:32]:32} {row['mode'][:7]:7} " + " ".join(_fmt(row[c], 6) for c in COLUMNS)
                + f" {100 * error_rate(row):6.0f} {_fmt(row['onset_bias_ms'], 6)} {_fmt(row['onset_spread_ms'], 6)}")
        if row.get("provisional"):
            line += " *"
        old = (baseline or {}).get(key)
        if old:
            line += f"   {100 * error_rate(old):7.0f} {100 * (error_rate(row) - error_rate(old)):+6.0f}"
        print(line)
    print()
    _print_totals("this run", rows)
    if baseline:
        _print_totals("baseline", {k: v for k, v in baseline.items() if k in rows})
    if any(r.get("provisional") for r in rows.values()):
        print("* provisional label (mode or pass window guessed, not yet checked by ear)")


def _print_totals(label: str, rows: dict[str, dict]) -> None:
    if not rows:
        return
    rates = sorted((error_rate(r), k) for k, r in rows.items())
    totals = {c: sum(r[c] for r in rows.values()) for c in COLUMNS + ["ref"]}
    biases = [r["onset_bias_ms"] for r in rows.values() if r["onset_bias_ms"] is not None]
    print(f"{label:9} {len(rows)} passes, {totals['ref']} ref notes | "
          + ", ".join(f"{c} {totals[c]}" for c in COLUMNS)
          + f" | err% median {100 * statistics.median(r for r, _ in rates):.0f}, "
          f"worst {100 * rates[-1][0]:.0f} ({rates[-1][1]})"
          + (f" | onset bias median {statistics.median(biases):.0f} ms" if biases else ""))


# ---------- main ----------


def settings_from(args) -> pipeline.Settings:
    return pipeline.Settings(
        min_note_ms=args.min_note_ms, onset_threshold=args.onset, frame_threshold=args.frame,
        min_frequency_hz=args.fmin or None, max_frequency_hz=args.fmax or None, whistle_pyin=not args.no_whistle,
        engine=args.engine, segmenter=args.segmenter)


def run_manifest(args, transcriber: Transcriber) -> None:
    entries = load_manifest(Path(args.manifest))
    if args.only:
        entries = [e for e in entries if args.only in (e.singer, e.mode, e.file.stem, e.id)]
    refs: dict = {}
    rows: dict[str, dict] = {}
    for entry in entries:
        heard, source = transcriber.heard(entry.file, args.mode or entry.mode)
        heard = [h for h in heard if entry.from_s <= h.time < entry.to_s]
        report = compare(reference_for(entry, refs), heard)
        rows[entry.id] = {**summarize(report), "mode": entry.mode, "singer": entry.singer,
                          "provisional": entry.provisional}
        if not args.summary:
            print("=" * 100)
            print(f"{entry.id}  ({entry.mode}, {len(heard)} notes heard; {source})")
            print("=" * 100)
            print(format_report(report, entry.beats_per_bar, entry.pickup))
            print()
    baseline = json.loads(Path(args.baseline).read_text(encoding="utf-8")) if args.baseline else None
    print_summary(rows, baseline)
    if args.save:
        Path(args.save).parent.mkdir(parents=True, exist_ok=True)
        Path(args.save).write_text(json.dumps(rows, indent=1), encoding="utf-8")
        print(f"saved {args.save}")


def run_takes(args, transcriber: Transcriber) -> None:
    reference = load_reference(Path(args.reference).read_text(encoding="utf-8"))
    if args.bars:
        reference = [r for r in reference if r.bar(args.beats_per_bar, args.pickup) <= args.bars]
    for take in args.takes:
        path = Path(take)
        if path.suffix.lower() not in AUDIO | {".json"}:
            print(f"skipping {take}: not audio or .json")
            continue
        heard, source = transcriber.heard(path)
        heard = [h for h in heard if args.from_s <= h.time < args.to_s]
        window = f", {args.from_s:g}-{args.to_s:g} s" if args.from_s or args.to_s != float("inf") else ""
        print("=" * 100)
        print(f"{path.name}{window}  ({len(heard)} notes heard; {source})")
        print("=" * 100)
        report = compare(reference, heard, transpose=args.transpose)
        print(format_report(report, args.beats_per_bar, args.pickup))
        if args.raw:
            print("\nEvery heard note (as recorded, before the key shift):")
            print("  " + " ".join(f"{note_name(h.pitch)}@{h.time:.2f}+{h.duration * 1000:.0f}ms" for h in heard))
        print()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("reference", nargs="?", help="reference melody: Python-style list of (note, length) tuples")
    parser.add_argument("takes", nargs="*", help="audio files or transcriber .json files")
    parser.add_argument("--pickup", type=float, default=0, help="beats of silence before the first bar's first note (for bar numbers)")
    parser.add_argument("--beats-per-bar", type=float, default=4)
    parser.add_argument("--transpose", type=int, help="force the key shift instead of finding the best one")
    parser.add_argument("--raw", action="store_true", help="also list every heard note")
    parser.add_argument("--bars", type=int, help="compare with only the first N bars of the reference")
    parser.add_argument("--from-s", type=float, default=0, help="only use notes heard from this time (seconds)")
    parser.add_argument("--to-s", type=float, default=float("inf"), help="only use notes heard before this time")
    batch = parser.add_argument_group("manifest runs")
    batch.add_argument("--manifest", help="JSON list of passes to score (replaces reference and takes)")
    batch.add_argument("--summary", action="store_true", help="one row per pass instead of full reports")
    batch.add_argument("--baseline", help="scores saved by an earlier --save, to compare against")
    batch.add_argument("--save", help="write this run's scores here (JSON)")
    batch.add_argument("--mode", help="transcribe every pass in this mode instead of the manifest's (e.g. auto)")
    batch.add_argument("--only", help="only passes whose singer, mode, file stem or id is this")
    live = pipeline.Settings()
    group = parser.add_argument_group("transcription settings (audio takes only; defaults = the live service)")
    group.add_argument("--engine", choices=pipeline.ENGINES, default=live.engine)
    group.add_argument("--segmenter", choices=pipeline.SEGMENTERS, default=live.segmenter, help="pyin engine only")
    group.add_argument("--min-note-ms", type=float, default=live.min_note_ms)
    group.add_argument("--onset", type=float, default=live.onset_threshold, help="Basic Pitch onset threshold")
    group.add_argument("--frame", type=float, default=live.frame_threshold, help="Basic Pitch frame threshold")
    group.add_argument("--fmin", type=float, default=live.min_frequency_hz, help="ignore pitches below this many Hz")
    group.add_argument("--fmax", type=float, default=live.max_frequency_hz, help="ignore pitches above this many Hz")
    group.add_argument("--no-whistle", action="store_true", help="don't re-do whistled stretches with pYIN")
    args = parser.parse_args()

    transcriber = Transcriber(settings_from(args))
    if args.manifest:
        run_manifest(args, transcriber)
    elif args.reference and args.takes:
        run_takes(args, transcriber)
    else:
        parser.error("give a reference and takes, or --manifest")


if __name__ == "__main__":
    main()
