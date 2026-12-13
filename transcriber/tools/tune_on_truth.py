"""Tune the pyin segmenter's knobs on annotated takes, with a held-out check.

  .venv/Scripts/python tools/tune_on_truth.py takes/truth/*.truth.json --trials 300

"Training" here means searching the named thresholds in segment.py (and the
dip window, minimum note length and tuning mode) for the values that score best
on takes with exact truth. Pitch tracking is the slow part, so each take is
tracked once and cached; every trial only re-runs the segmenter.

The objective is the mean over takes of (F(note) + steps) / 2: are the notes there
at the right time, and are the steps between them right. Neither depends on the
tuning offset, so global and follow compete fairly.

With only a few takes the best settings may just memorise them, so each take is
also held out in turn: settings are picked on the others and scored on it. Only
a win on held-out takes is worth adopting. Synthetic takes (--guard) must not get
worse either.
"""

import argparse
import json
import os
import random
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import modes  # noqa: E402
import pipeline  # noqa: E402
import segment  # noqa: E402
import tracking  # noqa: E402
from score_truth import in_stretch, resolve, score  # noqa: E402

# Candidate values per knob; the first is the current default.
SPACE = {
    "segment.BAND_CENTS": [70.0, 55.0, 60.0, 80.0],
    "segment.MIN_SWITCH_MS": [60.0, 40.0, 80.0, 100.0],
    "segment.VOICING_ON": [0.15, 0.1, 0.25],
    "segment.VOICING_OFF": [0.05, 0.03, 0.1],
    "segment.GAP_FILL_MS": [40.0, 20.0, 60.0],
    "segment.DIP_DB": [4.0, 3.0, 5.0],
    "segment.SLIDE_STEADY_MAX": [0.5, 0.4, 0.6],
    "segment.SCOOP_SKIP_SHARE": [0.3, 0.2, 0.4],
    "tracking.DIP_FRAME": [512, 400, 1024],
    "min_note_ms": [120.0, 80.0, 100.0, 150.0],
    "tuning": ["global", "follow"],
}
DEFAULT = {knob: values[0] for knob, values in SPACE.items()}
CACHE = ROOT / "takes" / "cache"


@dataclass
class Take:
    name: str
    audio: np.ndarray
    track: tracking.PitchTrack
    truth: dict


def load_take(audio_path: Path, truth: dict) -> Take:
    """Tracks once per recording; the track is cached on disk by file name and range."""
    audio = tracking.load(str(audio_path))
    family = modes.family(truth.get("mode", "auto"))
    if family == modes.AUTO:
        # Judge the stretch that was annotated: a take may hum first and whistle later.
        sr = tracking.SAMPLE_RATE
        start, end = truth.get("from_s", 0.0), truth.get("to_s", len(audio) / sr)
        family = modes.detect(audio[int(start * sr):int(end * sr)], sr)
    CACHE.mkdir(parents=True, exist_ok=True)
    cached = CACHE / f"{audio_path.stem}-{family}.npz"
    if cached.exists():
        data = np.load(cached)
        track = tracking.PitchTrack(data["times"], data["f0_hz"], data["voiced_prob"], data["rms_db"])
    else:
        track = tracking.track_pyin(audio, *modes.RANGES_HZ[family])
        np.savez(cached, times=track.times, f0_hz=track.f0_hz, voiced_prob=track.voiced_prob, rms_db=track.rms_db)
    return Take(audio_path.stem, audio, track, truth)


def apply(config: dict) -> None:
    for knob, value in config.items():
        if "." in knob:
            module, name = knob.split(".")
            setattr({"segment": segment, "tracking": tracking}[module], name, value)


def run(take: Take, config: dict) -> dict:
    apply(config)
    take.track.dip_db = tracking.loudness_db(take.audio, len(take.track.f0_hz), int(config["tracking.DIP_FRAME"]))
    notes, _ = pipeline._notes_v1(take.track, config["min_note_ms"], pipeline.V1, config["tuning"])
    notes = [n for n in notes if n.duration >= config["min_note_ms"] / 1000]
    return score(take.truth["notes"], in_stretch(notes, take.truth))


def objective(row: dict) -> float:
    steps = row["interval_acc"] if row["interval_acc"] is not None else 0.0
    return (row["f_notes"] + steps) / 2


def mean_objective(takes: list[Take], config: dict) -> float:
    return statistics.fmean(objective(run(t, config)) for t in takes)


def sample(rng: random.Random) -> dict:
    return {knob: rng.choice(values) for knob, values in SPACE.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("truths", nargs="+", help=".truth.json files (annotated) or audio next to its truth (synthetic)")
    parser.add_argument("--trials", type=int, default=300)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--audio-dir", default=str(ROOT / "takes" / "inbox"))
    parser.add_argument("--guard", nargs="*", default=[], help="synthetic takes that must not get worse")
    parser.add_argument("--save", help="write the trials (config, per-take objective) as JSON")
    args = parser.parse_args()

    takes = []
    for name in args.truths:
        audio, truth_path = resolve(name, Path(args.audio_dir))
        takes.append(load_take(audio, json.loads(truth_path.read_text(encoding="utf-8"))))
    print(f"{len(takes)} takes tracked: {', '.join(t.name for t in takes)}")

    rng = random.Random(args.seed)
    configs = [DEFAULT] + [sample(rng) for _ in range(args.trials)]
    table = []  # per config: objective per take
    for k, config in enumerate(configs):
        table.append([objective(run(t, config)) for t in takes])
        if (k + 1) % 50 == 0:
            print(f"  {k + 1}/{len(configs)} trials", flush=True)
    apply(DEFAULT)
    scores = np.array(table)  # configs x takes

    print("\nPer take, current defaults:")
    for i, t in enumerate(takes):
        print(f"  {t.name:28} {scores[0, i]:.3f}")
    print(f"  {'mean':28} {scores[0].mean():.3f}")

    if len(takes) > 1:
        print("\nHeld out in turn (settings picked on the other takes):")
        wins = []
        for i, t in enumerate(takes):
            others = np.delete(scores, i, axis=1).mean(axis=1)
            pick = int(np.argmax(others))
            wins.append(scores[pick, i] - scores[0, i])
            print(f"  {t.name:28} default {scores[0, i]:.3f} -> picked {scores[pick, i]:.3f} ({wins[-1]:+.3f})")
        print(f"  held-out gain: mean {statistics.fmean(wins):+.3f}, worst {min(wins):+.3f}")

    best = int(np.argmax(scores.mean(axis=1)))
    print(f"\nBest on all takes: {scores[best].mean():.3f} (default {scores[0].mean():.3f})")
    for knob in SPACE:
        mark = "" if configs[best][knob] == DEFAULT[knob] else f"   (default {DEFAULT[knob]})"
        print(f"  {knob:26} {configs[best][knob]}{mark}")

    # Which knobs matter: mean objective of the top tenth, per value.
    top = np.argsort(-scores.mean(axis=1))[: max(10, len(configs) // 10)]
    print("\nIn the top tenth of trials, how often each knob has each value:")
    for knob, values in SPACE.items():
        counts = {v: sum(configs[j][knob] == v for j in top) for v in values}
        print(f"  {knob:26} " + "  ".join(f"{v}: {c}" for v, c in counts.items()))

    if args.guard:
        import soundfile

        guard = []
        for name in args.guard:
            path = Path(name)
            truth = json.loads(path.with_suffix(".truth.json").read_text(encoding="utf-8"))
            guard.append(load_take(path, truth))
        before = [objective(run(t, DEFAULT)) for t in guard]
        after = [objective(run(t, configs[best])) for t in guard]
        apply(DEFAULT)
        worse = [(t.name, b, a) for t, b, a in zip(guard, before, after) if a < b - 1e-9]
        print(f"\nGuard ({len(guard)} synthetic takes): mean {statistics.fmean(before):.3f} -> {statistics.fmean(after):.3f}; "
              f"worse on {len(worse)}" + (": " + ", ".join(f"{n} {b:.2f}->{a:.2f}" for n, b, a in worse[:8]) if worse else ""))
        del soundfile

    if args.save:
        Path(args.save).write_text(json.dumps([{"config": c, "per_take": dict(zip([t.name for t in takes], row))}
                                               for c, row in zip(configs, table)], indent=1), encoding="utf-8")
        print(f"saved {args.save}")


if __name__ == "__main__":
    main()
