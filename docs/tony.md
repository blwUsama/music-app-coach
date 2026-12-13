No need to choose songs. Use recordings you already have, because what we need is the notes you actually sang, whatever the song. **Do 4 short ones, about 20 seconds of audio each.** Variety matters more than length.

## Setup (5 min)
1. Download **Tony** from the Tony page at sonicvisualiser.org (search "Tony melody annotation"), and install the Windows version.
2. Create the folder `transcriber\takes\truth\` if it isn't there yet.

## Which recordings, in this order
All are in `C:\Users\Usama\Projects\hackstage-clean\transcriber\takes\inbox\`.

| # | File | What it is | Annotate |
|---|---|---|---|
| 1 | `20261213-055232-528.wav` | Your hum of Dragoste de închiriat | **First 20 s only** |
| 2 | `20261130-171343-286.wav` | A sung take (16 s) | All of it |
| 3 | `20261130-164241-034.wav` | Singing, then whistling | **Only the whistled part, from 33 s on** |
| 4 | `20261213-060950-267.wav` | Your 06:09 take | First 20 s |

## In Tony, for each file
1. **File → Open** the WAV. Tony draws your pitch curve and proposes notes, shown as blocks.
2. **Play it** (space bar) and watch the blocks while you listen. Fix them:
   - **Two notes drawn as one block** (a repeated note): split it.
   - **Junk blocks** (breaths, clicks, noise): delete them.
   - **A note you sang but Tony missed**: add it.
   - **A block at the wrong pitch or start**: move it.

   The editing tools are in Tony's toolbar and Edit menu; hovering a tool shows what it does.
3. Rules:
   - **Mark what you sang, not what the song should be.** If you sang it flat or wrong, that's still the note.
   - **Get the starts right.** The ends can be rough.
   - **Don't trust Tony's blocks without listening.** It uses the same pitch tracker as our new pipeline, so unchecked blocks would flatter it.
   - Stopping after 20 s is fine. I only score the stretch you marked.
4. **Export:** File → Export Note Data → CSV. Save it in `transcriber\takes\truth\` with the same name as the WAV, for example `20261213-055232-528.csv`.

**After each file, send me its name.** I'll score it right away, so you'll see results after the first one. Once two files are in, I'll start tuning.

Expect 10–15 minutes per file; the first one will be the slowest.


Not quite. I need every note you actually sang, whether it matched the song or not. Don't judge your singing at all. Just make the blocks match what came out of your mouth:

The app merged two notes you sang: split the block.
The app made a note where you sang nothing (a breath, a click, a wobble): delete it.
You sang a note the app missed: add it.
A block starts clearly before or after you hear the note begin: move its start.
A block is an octave off from your pitch curve: move it onto the curve.
You sang a wrong note, or sang flat: leave it where your curve is. That's what you sang.
Change only blocks that are wrong. If a block matches what you sang, leave it, but do listen to every one, so an unchecked block doesn't look correct by default.

When you're done: export the layer you edited, the one with your corrections, as CSV to transcriber\takes\truth\dragoste-inchiriat-hum.csv, then send me the name. I'll compare it with what the app produced, and the differences show exactly where the app goes wrong on your voice.