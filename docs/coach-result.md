# Coach result

Returned by `POST /coach` and `POST /coach/take` (see `note-format.md`).
Indexes refer to `song.notes` (target) and `played` (this response).

```json
{
  "songId": "ode-to-joy",
  "mode": "strict",
  "summary": {
    "score": 82,
    "noteAccuracy": 0.9,
    "timingAccuracy": 0.75,
    "counts": {
      "correct": 27, "wrongPitch": 1, "wrongOctave": 0,
      "missed": 2, "extra": 1,
      "early": 3, "late": 4, "tooShort": 1, "tooLong": 0, "close": 0
    }
  },
  "events": [
    { "type": "match", "target": 0, "played": 0, "pitch": "correct", "timing": "on-time", "offsetMs": -12, "length": "ok" },
    { "type": "match", "target": 1, "played": 1, "pitch": "octave",  "timing": "late",    "offsetMs": 140, "length": "short" },
    { "type": "missed", "target": 2 },
    { "type": "extra", "played": 2 }
  ],
  "played": [
    { "pitch": 64, "time": 0.01, "duration": 0.55, "velocity": 0.8, "beat": 0.02, "centsOff": -12, "confidence": 0.86 }
  ],
  "tempo": {
    "points": [ { "beat": 1, "bpm": 98.2, "targetBpm": 100 } ],
    "bars":   [ { "bar": 1, "beat": 0, "bpm": 99.1, "targetBpm": 100 } ],
    "steadiness": 3.4,
    "drift": [ { "beat": 8, "bpmPerBar": -1.5 } ],
    "dips": [ { "beat": 12, "bpm": 72, "targetBpm": 100, "cause": "hesitation" } ]
  },
  "tips": [
    "Bar 4 rushes: you sped up by about 8 BPM there.",
    "Two notes were missed in bar 6 – try it at 80 % speed."
  ]
}
```

## `summary`

| Field | Meaning |
|---|---|
| `score` | 0–100 overall: 70 % notes, 30 % timing |
| `noteAccuracy` | Target notes played with the correct pitch ÷ all target notes. Jam and hum also count `octave`; hum counts `close` as half |
| `timingAccuracy` | Matched notes played on time ÷ matched notes |
| `counts` | Totals of each verdict below |

## `played`

The notes heard, in recording order, each with `beat`: where it sits on the score
(for drawing). `centsOff` (−50..50, after the singer's overall tuning offset) and
`confidence` (0–1) come from the transcriber's pyin engine and are left out when
not measured.

## `events`: the alignment, in song order

The played notes are aligned to the score with dynamic time warping (DTW),
so one wrong, extra or missing note doesn't shift every verdict after it.

| `type` | Fields | Meaning |
|---|---|---|
| `match` | `target`, `played`, `pitch`, `timing`, `offsetMs`, `length` | A played note paired with a score note |
| `missed` | `target` | A score note with no played note |
| `extra` | `played` | A played note with no score note |

- `pitch`: `correct`, `wrong`, `octave` (the right note in the wrong octave), or, in hum mode
  only, `close` (a semitone off, in any octave). Humming wobbles and the transcriber can't tell
  that from a note sung a semitone off, so `close` gets half credit. Show it as "a semitone
  off", never as correct.
- `timing`: `on-time`, `early` or `late`. `offsetMs` is negative when early.
- `length`: `ok`, `short` (under 50 % of the written length) or `long` (over 160 %)

Timing tolerance: ±70 ms in strict mode, ±140 ms in jam and hum mode.
In strict mode, timing is measured against the steady beat that starts at
`startSeconds`. In jam and hum mode it is measured against the previous matched
note, so slowing down or speeding up gradually (rubato) isn't punished.

## `played`

The transcribed notes after subtracting `latencyMs`, each with an estimated
`beat` position in the score, so the front end can draw them on the piano roll.

## `tempo`

| Field | Meaning |
|---|---|
| `points` | Local tempo at each matched note, from the gap to the next matched note |
| `bars` | The same, averaged per bar (smoother; use this for the main chart) |
| `steadiness` | Average absolute BPM jump between neighbouring bars (lower is steadier) |
| `drift` | Signed BPM change per bar over a 3-bar sliding window (+ = rushing) |
| `dips` | One-off drops more than 15 % below the target tempo |

`targetBpm` is the written tempo at that beat multiplied by `rate`, so a
ritardando in the score is not reported as a mistake. Draw it as the target line.

A dip's `cause` is:

- `missed-note`: a note next to the dip was missed, so the dip may be the transcriber missing an onset, not the player.
- `hesitation`: every note around it matched cleanly, so the player really paused.

Present dips gently, as "you hesitated here", never as an error.

## `tips`

Up to three short sentences in plain language, the most important first.
