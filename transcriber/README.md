# Transcriber

Python FastAPI sidecar that turns audio into melody notes with Spotify's Basic Pitch,
plus librosa's pYIN for whistling. Only the .NET API calls it; browsers never do.

How a take is transcribed (`pipeline.py`):

1. Basic Pitch, cleaned into one melody line (`cleanup.py`). Notes under 120 ms
   and pitches under 60 Hz are dropped: humming wobbles, and Basic Pitch turns
   each wobble into a short extra note.
2. Wherever Basic Pitch hears notes at E5 or above (whistle range), that stretch
   is redone with pYIN (`whistle.py`). Basic Pitch misses most whistled notes;
   pYIN catches nearly all of them, in about 0.5 s per 15 s of whistling.

On recorded Beat It takes (first 8 bars, 42 notes) this took humming from about
28 extra notes per take to 7, and whistling from 27 missed notes to 0. About
half of hummed notes still come out a semitone off: humming glides, and every
method we tried agreed on that, so the coach's hum mode gives those half credit
instead of hiding them. Synthetic instrument takes are unchanged.

```
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt      # Python 3.11
.venv/Scripts/python -m uvicorn app:app --host 127.0.0.1 --port 5090
```

Start-up takes about 5 s: the model loads and then runs one warm-up transcription,
because TensorFlow's first prediction is ~20 s slower than the rest.

| Route | |
|---|---|
| `GET /health` | `{ "status": "ok", "model": true }` |
| `POST /transcribe` | multipart `file` (WAV/MP3/OGG/FLAC, ≤ 20 MB, ≤ 60 s), `monophonic` (default true), `min_note_ms` (default 120), `engine` (`basic-pitch` or `pyin`; default from `TRANSCRIBER_ENGINE`, else `pyin`), `mode` (`hum`, `sing`, `whistle` or `auto`; pyin only), `tuning` (`global` or `follow` the singer's drift; default from `TRANSCRIBER_TUNING`, else `global`) → `{ "played": [...], "durationSeconds": n }` |

With `engine=pyin` each played note also carries `centsOff` (how far from the
rounded pitch, after the take's tuning offset; −30 = 30 cents flat) and
`confidence` (0–1, from voicing and pitch steadiness), and the response carries
`tuningOffsetCents` (the whole take's constant offset). The .NET API ignores
these fields for now; passing them through is the next step for the
green / orange / red notes.

WebM (what browsers record) is **not** supported because it needs ffmpeg.
The web client converts recordings to WAV before uploading.

## Tests

```
.venv/Scripts/python -m unittest discover -s tests -t .   # clean-up, whistle and comparison rules
.venv/Scripts/python tools/smoke_test.py ../songs/ode-to-joy.mid   # end to end; service must be running
.venv/Scripts/python tools/make_take.py ../songs/ode-to-joy.mid take.wav --wrong 5 --skip 9   # a take with mistakes
```

## Known limitations

- A long note fading out can be split, giving one extra note of the same pitch
  (seen on the 3-beat final note of `waltz-ritardando` with the synthetic test tone).
  Short tails are merged automatically; long ones are left, because they look
  exactly like a real repeated note. Check this with real instruments.
- Monophonic mode keeps one note at a time; chords collapse to their loudest note.
- Notes shorter than 120 ms are dropped: sixteenths faster than about 125 BPM
  will go missing. Pass a lower `min_note_ms` for fast instrumental passages.
- Tuned on one singer and one melody. Re-check with `tools/compare_take.py`
  before changing the settings.

## Tuning against a known melody

`tools/compare_take.py` transcribes takes of a melody you know and reports what
the transcriber got wrong: chopped notes, semitone wobble, octave junk, missed
notes, note lengths and the tempo you sang at. It forgives the singer's key,
octave and tempo, so only transcription errors remain.

```
.venv/Scripts/python tools/compare_take.py takes/beat-it.ref takes/inbox/*.wav --pickup 0.5
.venv/Scripts/python tools/compare_take.py takes/beat-it.ref take.wav --onset 0.6 --fmin 80   # try settings
.venv/Scripts/python tools/compare_take.py takes/beat-it.ref take.wav --bars 8 --from-s 14 --to-s 29   # one take of several
```

References are Python-style lists of `("Si4", "eight note")` tuples (solfège or
letter names). `takes/` is git-ignored: it holds recordings and references.
When `TRANSCRIBER_KEEP_DIR` is set (`scripts/dev.ps1` sets it to `takes/inbox`),
the service saves every take it receives there, with the notes it returned.

### Scoring many takes at once

`takes/manifest.json` lists every pass of a melody in the recordings (one file may
hold several passes; see `tools/examples/manifest.example.json`). `--summary` prints
one row per pass plus the median and worst take, and `--baseline` adds the delta
against an earlier `--save`:

```
.venv/Scripts/python tools/compare_take.py --manifest takes/manifest.json --summary --save takes/scores/v0.json
.venv/Scripts/python tools/compare_take.py --manifest takes/manifest.json --summary --baseline takes/scores/v0.json
```

`err%` counts missed + wrong + octave + extra notes per reference note. Near misses
(1-2 semitones) are a separate column: hum mode gives them half credit.

### Tools for the pyin engine (tonight's work)

| Tool | What it does |
|---|---|
| `tools/draft_manifest.py` | Guesses passes, mode and bars for unlabelled recordings into `takes/manifest.json` (all provisional; judged by the best of both engines so the labels don't favour one) |
| `tools/review_sheet.py` | `takes/review/index.html`: listen to each pass, see its plot and both engines' scores, fix the manifest |
| `tools/plot_take.py` | Debug plot: pitch curve, notes, fitted reference, loudness (`--engine pyin`) |
| `tools/listen.py` | A/B by ear: your recording left, each engine's notes as tones right (`takes/listen/`) |
| `tools/import_tony.py` | Notes annotated in Tony (CSV) → `.truth.json` for `score_truth.py` |
| `tools/make_synthetic_set.py` | Renders 3 songs x 9 voice variants (vibrato, scoop, flat, legato, low, hum, ...) with exact truth into `takes/synthetic/` |
| `tools/score_truth.py` | Scores synthetic takes against their truth: mir_eval note F-measure and absolute onset bias |

```
.venv/Scripts/pip install -r requirements-dev.txt
.venv/Scripts/python tools/compare_take.py --manifest takes/manifest.json --summary --engine pyin --baseline takes/scores/v0.json
.venv/Scripts/python tools/score_truth.py takes/synthetic/*.wav --engine pyin
```

Engines: `pyin` (pYIN + `segment.py`, the default), `basic-pitch` (v0), `crepe`
(torchcrepe tiny + `segment.py`, optional: `requirements-crepe.txt`).
Segmenters for pyin/crepe: `v1` (hysteresis quantizer, default), `v2` (optimal
piecewise-constant fit), `hold` (v0's whistle segmenter). Switch the service back to
v0 with `TRANSCRIBER_ENGINE=basic-pitch`; nothing else changes.
