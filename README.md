# Hackstage – Music Practice Coach

Play a phrase, see your notes, your mistakes and your tempo curve.

Built for Hackstage, Bucharest, 12–13 December 2026.

## Layers

Each layer is a complete demo on its own and is tagged in git (`demo-L1`, `demo-L2`, …).

1. **Playback** – songs served by the API as JSON note events, synthesized in the browser.
2. **Piano roll** – notes drawn alongside playback with a moving playhead.
3. **Editing** – edit notes in the browser and replay instantly.
4. **Audio to notes** – upload or record audio, transcribed with Basic Pitch.
5. **Practice coach** – your take aligned to the score (DTW) with note, timing and tempo feedback.

## Running locally

Needs .NET 10, Node 20+ and Python 3.11.

```
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1   # once
powershell -ExecutionPolicy Bypass -File scripts/dev.ps1     # opens three windows
```

| Service | URL | |
|---|---|---|
| Web client | http://localhost:5173 | |
| API | http://localhost:5080 | test page at `/scalar` |
| Transcriber | http://127.0.0.1:5090 | called only by the API; ~5 s to warm up |

Or start them by hand: `uvicorn app:app --port 5090` in `transcriber/` (with its venv),
`dotnet run --project Hackstage.Api` in `api/`, `npm run dev` in `web/`.

## Tests

```
dotnet test api/Hackstage.sln                                         # API + coach
npm test --prefix web                                                 # web client
cd transcriber && .venv/Scripts/python -m unittest discover -s tests -t .   # transcription clean-up
```

## Docs

- [docs/note-format.md](docs/note-format.md) – the API contract (songs, transcription, coach requests)
- [docs/coach-result.md](docs/coach-result.md) – what the coach returns and how to show it
- [docs/decisions.md](docs/decisions.md) – stack decisions and ownership
