"""One local page to check the manifest's guessed labels by ear and by eye.

  .venv/Scripts/python tools/review_sheet.py [--manifest takes/manifest.json] [--no-plots]

Writes takes/review/index.html: per pass, an audio player that starts at the
pass, the guessed mode / bars / window, both engines' error rates, and the debug
plot. Fix a wrong guess in takes/manifest.json and drop "provisional". The page
stays in takes/ (git-ignored) because it embeds voice recordings.
"""

import argparse
import html
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

SCORES = {"v0 (basic-pitch)": "takes/scores/v0.json", "pyin + v1": "takes/scores/latest-pyin.json"}

PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Take labels to check</title>
<style>
body {{ font: 15px/1.5 system-ui, sans-serif; margin: 2rem auto; max-width: 1300px; color: #222; }}
h1 {{ font-size: 1.4rem; }} .pass {{ border-top: 1px solid #ccc; padding: 1rem 0; }}
.pass h2 {{ font-size: 1.05rem; margin: 0 0 .3rem; font-family: ui-monospace, monospace; }}
.meta {{ color: #555; }} .skip {{ opacity: .55; }} img {{ max-width: 100%; border: 1px solid #eee; }}
code {{ background: #f4f4f4; padding: 0 .25rem; }} table {{ border-collapse: collapse; }}
td, th {{ padding: .1rem .6rem; text-align: right; }} th {{ text-align: left; }}
</style></head><body>
<h1>Take labels to check ({count} passes)</h1>
<p>For each pass: listen, then fix <code>takes/manifest.json</code> if the guess is wrong
(<code>mode</code>: hum / sing / whistle, <code>bars</code>: 8 or null for all, <code>from_s</code>/<code>to_s</code>,
<code>"skip": true</code> for junk or another tune) and remove <code>"provisional"</code>.
Then rerun <code>tools/compare_take.py --manifest takes/manifest.json --summary --save takes/scores/v0.json</code>
and the pyin run with <code>--baseline takes/scores/v0.json</code>.</p>
<p>Plot: black = pitch curve (pYIN), filled blue = notes from pyin + segmenter v1, outlined = reference placed by
the tempo fit (green right, orange 1-2 semitones off, purple octave, red missed). Bottom: loudness.</p>
{passes}
</body></html>"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest", default="takes/manifest.json")
    parser.add_argument("--no-plots", action="store_true", help="reuse plots already in takes/review/")
    args = parser.parse_args()

    from tools.compare_take import load_manifest

    out = Path("takes/review")
    out.mkdir(parents=True, exist_ok=True)
    raw = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    kept = {e.id: e for e in load_manifest(Path(args.manifest))}
    scores = {name: json.loads(Path(p).read_text(encoding="utf-8")) if Path(p).exists() else {}
              for name, p in SCORES.items()}
    if not args.no_plots:
        import subprocess

        subprocess.run([sys.executable, "tools/plot_take.py", "--manifest", args.manifest, "--engine", "pyin",
                        "--out", str(out / "plots")], check=True)
    sections = []
    for item in raw:
        file = Path(args.manifest).parent / item["file"]
        start, end = item.get("from_s", 0), item.get("to_s")
        window = f"@{start:g}-{end:g}" if start or end is not None else ""
        pass_id = f"{file.stem}{window}"
        audio = os.path.relpath(file, out).replace(os.sep, "/")
        fragment = f"#t={start:g}" + (f",{end:g}" if end is not None else "")
        rows = "".join(
            f"<tr><th>{html.escape(name)}</th><td>{_rate(s.get(pass_id))}</td>"
            f"<td>{_counts(s.get(pass_id))}</td></tr>" for name, s in scores.items())
        plot = out / "plots" / f"{pass_id}-pyin-v1.png"
        image = f'<img loading="lazy" src="plots/{html.escape(plot.name)}" alt="debug plot">' if plot.exists() else ""
        skipped = item.get("skip") or pass_id not in kept
        sections.append(
            f'<div class="pass{" skip" if skipped else ""}"><h2>{html.escape(pass_id)}{" (skipped)" if skipped else ""}</h2>'
            f'<div class="meta">guess: mode <b>{html.escape(str(item.get("mode", "?")))}</b>, '
            f'bars <b>{item.get("bars") or "all"}</b>, {start:g}-{end if end is not None else "end"} s. '
            f'{html.escape(item.get("notes", ""))}</div>'
            f'<audio controls preload="none" src="{html.escape(audio + fragment)}"></audio>'
            f"<table>{rows}</table>{image}</div>")
    (out / "index.html").write_text(PAGE.format(count=len(raw), passes="\n".join(sections)), encoding="utf-8")
    print(f"wrote {out / 'index.html'}")


def _rate(row) -> str:
    return f"err {100 * row['errors'] / row['ref']:.0f}%" if row and row["ref"] else "-"


def _counts(row) -> str:
    if not row:
        return ""
    return ", ".join(f"{k} {row[k]}" for k in ("right", "near", "octave", "missed", "extra"))


if __name__ == "__main__":
    main()
