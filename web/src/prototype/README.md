# Prototype UI for layers 2–5

A first front end for the back-end features, so they can be demoed end to end.
It is built to be thrown away or rewritten. Nothing outside this folder depends on it.

| Tab | Layer | What it does |
|---|---|---|
| (always shown) | 2 | Canvas piano roll with bar numbers and a playhead. Click a bar number to play from there |
| Edit notes | 3 | Add, move, resize or delete notes, snap, zoom, undo/redo, Save (`PUT /songs/{id}`) and Save as new (`POST /songs`) |
| Hum a melody | 4 | Record from the mic or upload audio, converted to WAV in the browser, `POST /transcribe` → new song |
| Practice & coach | 5 | Count-in, record a take (or upload one), `POST /coach/take`, score, tips, tempo chart, and verdict colours on the piano roll |

## How it plugs in

`main.ts` has three lines marked `// PROTOTYPE`: an import, `mountPrototype(...)`
and `prototype.setSong(...)`. That is the whole interface. Existing files in
`ui/`, `audio/` and `api/` are unchanged and only imported from here.

## Removing it

Delete this folder and the three `// PROTOTYPE` lines in `main.ts`. That is
always enough, because nothing else imports from here.

It was first merged as one `--no-ff` merge, tagged `fe-prototype-merge`, and
the tag `before-fe-prototype` marks main as it was before. Later commits also
touch this folder (for example the delete button), so `git revert -m 1
fe-prototype-merge` alone no longer removes everything cleanly; deleting the
folder does.
