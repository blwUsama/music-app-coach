"""Debug plot: why did the transcriber hear what it heard?

  .venv/Scripts/python tools/plot_take.py --manifest takes/manifest.json [--only <id>]
  .venv/Scripts/python tools/plot_take.py take.wav --ref takes/beat-it.ref --bars 8 --pickup 0.5

One PNG per pass in takes/plots/. Top: the pitch curve (pYIN, in semitones, so
vibrato and scoops show as wiggles around the grid) with the transcribed notes
(filled) and the reference notes placed by the tempo fit (outlined). Bottom: the
loudness curve, where the dips that should split repeated notes are visible.
"""

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

VOICE_RANGE_HZ = (65.0, 1050.0)
WHISTLE_RANGE_HZ = (500.0, 4000.0)
FIGURE_INCHES_PER_S = 0.9
FIGURE_MIN_WIDTH = 10
FIGURE_HEIGHT = 7
PITCH_MARGIN_SEMITONES = 3


def plot_pass(audio, entry_id: str, mode: str, from_s: float, to_s: float, heard, report, out: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    import tracking

    start = int(from_s * tracking.SAMPLE_RATE)
    end = len(audio) if to_s == float("inf") else int(to_s * tracking.SAMPLE_RATE)
    fmin, fmax = WHISTLE_RANGE_HZ if mode == "whistle" else VOICE_RANGE_HZ
    track = tracking.track_pyin(audio[start:end], fmin, fmax)
    times = track.times + from_s
    midi = track.cents() / 100

    width = max(FIGURE_MIN_WIDTH, FIGURE_INCHES_PER_S * (times[-1] - times[0]))
    fig, (top, bottom) = plt.subplots(2, 1, sharex=True, figsize=(width, FIGURE_HEIGHT),
                                      gridspec_kw={"height_ratios": [3, 1]})
    top.plot(times, midi, color="black", linewidth=0.8, label="pitch curve (pYIN)")
    for h in heard:
        top.add_patch(Rectangle((h.time, h.pitch - 0.4), h.duration, 0.8, color="tab:blue", alpha=0.35))
    if report.bpm:
        spb = 60 / report.bpm
        for row in report.rows:
            r = row["ref"]
            colour = {"ok": "tab:green", "near": "tab:orange", "octave": "tab:purple",
                      "wrong": "tab:red", "missed": "tab:red"}[row["verdict"]]
            top.add_patch(Rectangle((report.offset_s + r.beat * spb, r.pitch - report.transpose - 0.5),
                                    r.length * spb, 1.0, fill=False, edgecolor=colour, linewidth=1.2))
    pitches = [h.pitch for h in heard] + list(midi[~np.isnan(midi)])
    if pitches:
        low, high = np.percentile(pitches, [2, 98])
        top.set_ylim(low - PITCH_MARGIN_SEMITONES, high + PITCH_MARGIN_SEMITONES)
    top.set_ylabel("MIDI pitch (60 = C4)")
    top.grid(True, axis="y", alpha=0.3)
    top.set_yticks(range(int(top.get_ylim()[0]), int(top.get_ylim()[1]) + 1))
    top.set_title(f"{entry_id} ({mode}): filled = transcribed, outlined = reference "
                  "(green ok, orange 1-2 st off, purple octave, red missed/wrong)")
    bottom.plot(times, track.rms_db, color="tab:gray", linewidth=0.8)
    bottom.set_ylabel("loudness (dB)")
    bottom.set_xlabel("time (s)")
    bottom.grid(True, alpha=0.3)
    loud = np.percentile(track.rms_db, 95)
    bottom.set_ylim(loud - 50, loud + 5)
    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=90)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("takes", nargs="*")
    parser.add_argument("--manifest")
    parser.add_argument("--only")
    parser.add_argument("--ref")
    parser.add_argument("--bars", type=int)
    parser.add_argument("--pickup", type=float, default=0)
    parser.add_argument("--mode", default="auto")
    parser.add_argument("--out", default="takes/plots")
    parser.add_argument("--engine", default="basic-pitch")
    parser.add_argument("--segmenter", default="v1")
    args = parser.parse_args()

    import pipeline
    import tracking
    from compare import compare
    from tools.compare_take import Entry, Transcriber, load_manifest, reference_for

    if args.manifest:
        entries = load_manifest(Path(args.manifest))
    elif args.takes and args.ref:
        entries = [Entry(Path(t), Path(args.ref), mode=args.mode, bars=args.bars, pickup=args.pickup) for t in args.takes]
    else:
        parser.error("give takes and --ref, or --manifest")
    if args.only:
        entries = [e for e in entries if args.only in (e.singer, e.mode, e.file.stem, e.id)]

    transcriber = Transcriber(pipeline.Settings(engine=args.engine, segmenter=args.segmenter))
    refs: dict = {}
    audio_cache: dict = {}
    for entry in entries:
        heard, _ = transcriber.heard(entry.file, entry.mode)
        heard = [h for h in heard if entry.from_s <= h.time < entry.to_s]
        report = compare(reference_for(entry, refs), heard)
        if entry.file not in audio_cache:
            audio_cache = {entry.file: tracking.load(str(entry.file))}
        out = Path(args.out) / f"{entry.id}-{args.engine}{'-' + args.segmenter if args.engine == 'pyin' else ''}.png"
        plot_pass(audio_cache[entry.file], entry.id, entry.mode, entry.from_s, entry.to_s, heard, report, out)
        print(f"wrote {out}")


if __name__ == "__main__":
    main()
