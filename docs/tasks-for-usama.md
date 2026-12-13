# Tasks for Usama (while Claude works on the transcriber)

Do them in this order. Only task 1 and task 2 are needed today; the rest help if you have time.

## 1. Install Tony (5 min)

Tony is a free melody-annotation tool from Queen Mary University of London. You open
a recording, it draws your pitch curve and suggests notes, and you correct the notes by ear.

- Download it from the Tony page on sonicvisualiser.org (search "Tony melody annotation").
  Pick the Windows installer.
- Open it once to check it starts.

## 2. Mark what you actually sang in 3–4 recordings (about 1 hour)

These become the exact answers for your own voice, like the synthetic takes have.
Every transcriber change after this gets scored against them.

All files are in `transcriber/takes/inbox/`.

| # | File | What to annotate |
|---|---|---|
| 1 | `20261213-055232-528.wav` | Tonight's 44 s hum: the whole file |
| 2 | `20261212-171343-286.wav` | A sung pass: the whole file |
| 3 | `20261212-164241-034.wav` | Only the whistled part, from about 33 s to the end |
| 4 (optional) | A new recording of you humming "da-da-da" through the first bars of Beat It | The whole file (the hard case: repeated notes) |

For the 4th, record it through the app with the transcriber running (it saves into
`takes/inbox/`), or record it any way you like and drop the WAV in that folder.

### How to annotate one file

1. In Tony, **File > Open** the WAV. Wait for the pitch curve and the suggested notes.
2. Listen through it (space bar plays) and fix the notes:
   - **Split** a note where you sang two notes and Tony drew one (repeats on the same pitch!).
   - **Delete** notes that aren't notes: breaths, clicks, noise.
   - **Move or redraw** a note whose pitch or start is wrong.
   - **Add** notes Tony missed.
3. Export the notes: **File > Export Note Data**, as CSV.
4. Save the CSV in `transcriber/takes/truth/` (make the folder if needed), named after
   the WAV: `20261213-055232-528.csv`.

### Rules that matter

- **Mark what you sang, not what Beat It says.** If you sang a note flat or wrong, mark
  the note you sang. We are testing the transcriber, not your singing.
- **Don't accept Tony's suggestions without listening.** Tony uses the same pitch
  tracker (pYIN) as the new pipeline, so unchecked suggestions would make the new
  pipeline look better than it is.
- **Note starts matter more than note ends.** Put the start where you hear the note
  begin; ends can be rough.
- **Partial files are fine.** For file 3, only mark the whistled part. Claude scores only
  the stretch you annotated.
- If the export's columns look odd, save it anyway. Claude adapts the importer.

### When a file is done

Tell Claude its name. Claude converts it and scores both engines on it.

## 3. Two recordings from your teammate (10 min of their time)

Most jury members will hum or sing, not whistle like you. Two takes from someone else
catch "works for Usama only" before the jury does.

- Each one hums the first 8 bars of Beat It once, then sings them on "da-da-da" once.
- Record through the app with the transcriber running, so they land in `takes/inbox/`.
- Tell Claude the file names and who sang.

## 4. Ear checks (2 min each, when Claude asks)

When Claude changes how notes are detected, it renders the notes as audio next to your
recording (like tonight's `listen` files). Listen and say which sounds more like what
you sang. Your ear beats any score we have so far.
