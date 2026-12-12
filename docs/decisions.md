# Decisions

## Settled

| Topic | Decision | Why |
|---|---|---|
| Who plays audio | The browser. The API only serves data. | No server load; the sound is identical before and after edits. |
| Storage format | MIDI files | Compact standard that DAWs, notation software and Basic Pitch all read and write. |
| Client format | JSON note events in beats (see `note-format.md`) | Readable while debugging, easy to edit, room for custom fields. |
| API | ASP.NET Core minimal API (.NET 10), DryWetMIDI for MIDI | Back-end owner's stack. |
| Transcription | Python FastAPI sidecar running Basic Pitch; the .NET API forwards to it | Basic Pitch is Python-only; the browser still talks to a single API. |
| Web client | Vanilla TypeScript + Vite + Tone.js | Fewest moving parts; a canvas piano roll needs no framework. |
| Visual | Canvas piano roll first; sheet music is a stretch goal | Simpler, and the editor and coach overlays need it anyway. |
| Coach pipeline | Record → transcribe → compare first; live pitch tracking is a stretch goal | Reuses Layer 4, and works with a pre-recorded take as a demo fallback. |
| Song storage | Seed songs in `songs/` (committed); saved and uploaded songs in `api/Hackstage.Api/data/songs/` (ignored by git) | A demo never modifies tracked files. |
| Coach analysis | On the back end (`POST /coach`), not in the browser | Keeps the algorithm in one tested place; the front end only draws the result. |
| Alignment | DTW over notes; strict and jam modes are cost-weight presets | One wrong, extra or missing note doesn't shift every verdict after it. |
| Strict timing | Measured against the steady beat, but re-synced after a sudden jump (over 250 ms) | One pause is one late note, not every note after it; gradual drift still counts. |
| Audio upload format | WAV/MP3/OGG/FLAC; browsers convert recordings to WAV | WebM needs ffmpeg, a system dependency every demo laptop would need. |
| MIDI text | UTF-8 | Romanian titles (ă, â, î, ș, ț) survive saving. |
| Transcriber start-up | Load the model and run one warm-up transcription | TensorFlow's first prediction takes ~20 s; never in front of the jury. |

## Ownership

- Back end (`api/`, `transcriber/`): Usama
- Front end (`web/`): teammate; Usama takes over if needed
- The contract between them: `docs/note-format.md`

## Open

- Are we allowed to write code before the event? Check the Hackstage rules.
- What is the single memorable demo moment for the jury?
