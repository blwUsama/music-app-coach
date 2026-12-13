# Song format (JSON note events)

This is the contract between the API (back end) and the web client (front end).
Songs are **stored** as MIDI and **served** as this JSON.

## Units

- **Beats are quarter notes.** A note at `start: 4` in 4/4 begins bar 2.
- Note positions and lengths are always in **beats**, never seconds. The client
  converts beats to seconds using the tempo map when it plays.
- `pitch` is a MIDI note number (60 = middle C = C4, 69 = A4 = 440 Hz).
- `velocity` is 0–1 (MIDI velocity / 127).

## Shape

```json
{
  "id": "ode-to-joy",
  "title": "Ode to Joy",
  "bpm": 100,
  "timeSignature": { "numerator": 4, "denominator": 4 },
  "tempoChanges": [
    { "beat": 0, "bpm": 100 }
  ],
  "notes": [
    { "pitch": 64, "start": 0, "duration": 1, "velocity": 0.8 },
    { "pitch": 64, "start": 1, "duration": 1, "velocity": 0.8 }
  ]
}
```

| Field | Type | Meaning |
|---|---|---|
| `id` | string | URL-safe song id (the MIDI file name without extension) |
| `title` | string | Display title |
| `bpm` | number | Tempo at beat 0; the same as `tempoChanges[0].bpm` |
| `timeSignature` | object | First time signature in the file; defaults to 4/4 |
| `tempoChanges` | array | Tempo map, sorted by `beat`, always starts at beat 0 |
| `notes` | array | Sorted by `start`, then `pitch` |

## Rules

- `tempoChanges` always has at least one entry, at beat 0.
- Notes may overlap (chords). Layers 1–5 use single-melody songs, but nothing
  in the format forbids chords.
- **Extra fields are allowed.** Clients must ignore fields they don't know.
  Later layers add fields such as `"verdict"` on notes; these are never
  written back into the stored MIDI.

## Endpoints

| Method | Path | Returns |
|---|---|---|
| GET | `/health` | `{ "status": "ok" }` |
| GET | `/songs` | `[{ "id": "...", "title": "..." }]` |
| GET | `/songs/{id}` | The song JSON above |
| GET | `/songs/{id}/midi` | The raw MIDI file (`audio/midi`) |
| POST | `/songs` | Save a new song from JSON → `201` + saved song |
| PUT | `/songs/{id}` | Overwrite a song from JSON → `200` + saved song |
| DELETE | `/songs/{id}` | Delete a saved song → `204` (see below) |
| POST | `/songs/upload` | Upload a MIDI file → `201` + saved song |
| POST | `/transcribe` | Audio file → notes; optionally saved as a song |
| POST | `/coach` | Target song + played notes → coach result |
| POST | `/coach/take` | Target song + audio take → coach result (transcribes first) |

Interactive test page (development only): `http://localhost:5080/scalar`.

## Saving songs (Layer 3)

`POST /songs` and `PUT /songs/{id}` take the song JSON above.

- `POST` ignores any `id` in the body and makes one from the title
  (`"My Tune"` → `my-tune`, then `my-tune-2`, … if taken).
- `PUT` saves under the id in the URL. Saving over a seed song is allowed:
  the edited copy goes to the user library and hides the seed, and the seed
  file itself is never changed.
- `tempoChanges` is optional. If it is missing or empty, `bpm` is used from beat 0.
- The response is the song **as stored**, read back from the saved MIDI file.
  Use it to replace the client's copy, because positions are rounded to
  MIDI ticks (480 per beat).

Validation (`400` with a `ValidationProblem` body listing each error):

| Field | Rule |
|---|---|
| `title` | 1–100 characters |
| `bpm`, `tempoChanges[].bpm` | 20–400 |
| `timeSignature` | numerator 1–32; denominator 1, 2, 4, 8, 16 or 32 |
| `tempoChanges` | sorted by beat, first at beat 0, beats ≥ 0 |
| `notes` | at most 10 000; pitch 0–127; start ≥ 0; duration > 0; velocity 0–1 |

`DELETE /songs/{id}` removes a song from the user library:

- `204`: deleted.
- `200` + the original song: the deleted song was an edited copy of a seed
  song, and the original seed shows again.
- `409`: seed songs themselves are read-only and can't be deleted.
- `404`: no such song.

`POST /songs/upload` takes `multipart/form-data`:

| Part | Required | Meaning |
|---|---|---|
| `file` | yes | A `.mid` file, at most 2 MB |
| `title` | no | Overrides the title stored in the file |

It returns `400` if the file isn't valid MIDI.

See the sections below for transcription and the coach.

## Played notes (Layers 4–5)

Audio has no tempo, so notes transcribed from a recording are in **seconds**,
measured from the start of the recording:

```json
{ "pitch": 64, "time": 1.52, "duration": 0.41, "velocity": 0.7 }
```

## Transcription (Layer 4)

`POST /transcribe` takes `multipart/form-data`:

| Part | Required | Default | Meaning |
|---|---|---|---|
| `file` | yes | | Audio: WAV, MP3, OGG or FLAC, at most 20 MB / 60 s. **Not WebM**: see below |
| `save` | no | `true` | Save the result as a new song |
| `title` | no | `Recording` | Title of the saved song |
| `bpm` | no | `120` | Tempo used to turn seconds into beats for the saved song |

**Browser recordings must be converted to WAV.** `MediaRecorder` produces
WebM/Opus, which the transcriber can't decode without ffmpeg. Decode the
recorded blob with `AudioContext.decodeAudioData`, mix it to mono, and write
a 16-bit PCM WAV (a 44-byte header plus samples). 22 050 Hz is enough, since
Basic Pitch resamples to that anyway, and it keeps uploads small (about 1.3 MB for 30 s).

The saved song starts at its first note (leading silence is trimmed).
The `played` notes keep their original recording times.

Response `200` (or `201` when saved):

```json
{
  "played": [ { "pitch": 64, "time": 0.12, "duration": 0.4, "velocity": 0.7 } ],
  "durationSeconds": 6.3,
  "song": { "...": "the saved song, or null when save=false" }
}
```

When the transcriber runs its pyin engine (`TRANSCRIBER_ENGINE=pyin`), each
played note may also carry `centsOff` (how far it sat from `pitch` after the
take's tuning offset; −30 = 30 cents flat) and `confidence` (0–1), and the
response carries `tuningOffsetCents` (the whole take sang this far off the
grid). The keys are left out, not null, when not measured, so clients must
treat them as optional. They are meant for green / orange / red notes
(within ±20 cents / 20–50 / wrong note) and a "you sang 30 cents flat" message.

Transcription keeps one note at a time (melody) and drops notes shorter than
60 ms. It takes about 0.2–1 s once the transcriber is warm (allow up to 10 s); show a loading state.
Errors: `400` (no file, unreadable audio, too long), `503` (transcriber not running).

## Coach (Layer 5)

`POST /coach` takes JSON:

```json
{
  "songId": "ode-to-joy",
  "played": [ { "pitch": 64, "time": 2.41, "duration": 0.5, "velocity": 0.8 } ],
  "startSeconds": 2.4,
  "rate": 1,
  "mode": "strict",
  "latencyMs": 40
}
```

| Field | Default | Meaning |
|---|---|---|
| `songId` | required | The target song |
| `played` | required | Played notes, in seconds from the start of the recording |
| `startSeconds` | `0` | Where beat 0 of the song falls in the recording (the end of the count-in) |
| `rate` | `1` | Practice speed the take was played at (0.8 = 80 %) |
| `mode` | `"strict"` | `"strict"`, `"jam"` (wrong octaves and tempo drift almost free) or `"hum"` (jam, plus a note a semitone off is "close": half credit instead of wrong) |
| `latencyMs` | `0` | Input latency from the calibration click test; subtracted from played times |

`POST /coach/take` does transcription and coaching in one call. It takes
`multipart/form-data` with `file` (audio) plus `songId`, `startSeconds`, `rate`,
`mode` and `latencyMs` as form fields.

Both return the coach result described in [coach-result.md](coach-result.md).
