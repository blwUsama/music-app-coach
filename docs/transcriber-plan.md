# Hackstage transcriber plan

Dec 12, 2026 · @Usama

## Goal and context

The goal is a transcriber that turns one voice (singing, humming or whistling) into reliable notes for any singer, not only the one it was tuned on.

Hackstage is a melody practice coach built by 2 people. A user picks a song, sings it into the mic, and the app reports missed notes, wrong notes and timing. The flow is: mic → web (TypeScript/Vite) → api (.NET) → transcriber (Python FastAPI) → notes → api grades them against the song → feedback in the browser.

This document covers the transcriber only. It returns a list of notes, each with a pitch, a start time and a duration.

### Current state

- **Engine:** Spotify's Basic Pitch, a pretrained neural network built mostly for instruments (onset\_threshold 0.5, frame\_threshold 0.3).
- **cleanup.py:** forces one note at a time, merges re-triggered notes, drops notes shorter than about 60 ms.
- **whistle.py:** finds high-pitched regions and re-transcribes them with librosa pYIN plus librosa onset detection, with a tuning-offset estimate per take.
- **Hum mode:** a note within 1 semitone gets half credit.
- **Results on Beat It (first 8 bars, 42 notes):** humming went from about 28 extra notes per take to 7; whistling went from 27 missed notes to 0.
- **Main caveat:** everything was tuned on one singer and one melody.

### Tools already in the repo

- `tools/compare_take.py` transcribes a take of a known melody and reports missed, extra and wrong notes plus onset timing error, with automatic transposition and tempo fit. This is the scoring metric.
- `tools/make_take.py` generates synthetic takes from a MIDI file with injected mistakes.
- Recorded takes live in `transcriber/takes/` and are not committed to git.

### Known problems

- Octave and harmonic errors (the note comes out 12 semitones too high or low).
- Vibrato and scoops turn into extra notes.
- Deciding where notes start and end.
- Singers who are slightly flat or sharp overall.

## Glossary

| Term | Meaning | DSP parallel |
| --- | --- | --- |
| f0 (fundamental frequency) | The main pitch of the voice at one moment, in Hz. A low hum is about 120 Hz, a higher sung note about 400 Hz. | The lowest harmonic of a periodic signal |
| Frame / hop | The audio is analysed in short overlapping windows; the hop is the step between them, about 10 ms here. | STFT window and hop size |
| Pitch curve | The f0 value per frame over time, so a new signal sampled at about 100 Hz. | Output of a frame-based estimator |
| Voicing probability | Per-frame confidence that someone is actually singing, not silence or noise. | Detection confidence |
| Semitone | The step between two neighbouring piano keys. 12 semitones = 1 octave = a doubling of frequency. | A ratio of 2^(1/12) |
| Cent | One hundredth of a semitone, so 1200 cents per octave. Used to say how far off a note was, for example "E4, −30 cents". | Log-frequency unit: 1200 × log2(f / f\_ref) |
| Segmentation | Chopping the pitch curve into discrete notes, each with a start, an end and one pitch. | Quantization plus change-point detection |
| Onset / offset | Where a note starts / ends. | Event boundaries |
| Vibrato | A slow wobble around a held note, about 5–7 Hz and ±30–100 cents. | Low-frequency sinusoidal FM on a step |
| Scoop | Sliding up (or down) into a note instead of hitting it directly. | A ramp before the step |
| Octave error | The tracker reports a note 12 semitones too high or low (half or double the true f0). | Locking onto the wrong harmonic or subharmonic |
| Tuning offset | A constant amount, in cents, by which a singer is flat or sharp for a whole take. | A DC offset in the cents domain |

Working in cents instead of Hz makes pitch linear: every semitone is the same 100-unit step, wherever it sits on the keyboard.

## Pipeline overview

The transcriber is split into two independent jobs, so a better pitch tracker can be swapped in without touching the note logic.

&#91;embedded content: transcriber pipeline · 2 jobs\]

Basic Pitch does both jobs in one network trained mostly on instruments; the plan replaces it for voice with a voice-focused tracker (job 1) and DSP segmentation (job 2).

## Note representation

Every note keeps both its rounded note and how far off it was in cents, so rounding never hides bad intonation.

Rounding to the nearest semitone alone would paint a false picture: a singer 40 cents flat would look perfectly on the note. Throwing the leftover away is the problem, so the transcriber keeps it.

### Fields per note

| Field | Example | Used for |
| --- | --- | --- |
| `midi` | 64 (E4) | Right or wrong: compared with the song's note |
| `cents_off` | −30 | Intonation feedback, after removing the take's tuning offset |
| `start_s`, `duration_s` | 1.24, 0.38 | Timing feedback |
| `confidence` | 0.0–1.0 | Showing "couldn't hear that clearly" instead of "wrong" |

One take-level field travels with the list: `tuning_offset_cents`, the constant amount the singer was flat or sharp for the whole take.

### Colour by intonation (green, orange, red)

The piano roll stays on the semitone grid, and each note is tinted by how many cents it was off:

| Colour | Cents off (after the tuning offset) | Meaning |
| --- | --- | --- |
| Green | within ±20 | In tune |
| Orange | 20 to 50 | Right note, but noticeably flat or sharp; an up or down arrow shows which |
| Red | more than 50, so it rounds to a different note | Wrong note |

The thresholds are starting values to tune with real users. Hum mode can widen green, since humming is less precise.

### Two kinds of pitch feedback

- **Right or wrong** comes from the rounded note.
- **Good or sloppy intonation** comes from the cents.
- **A constant offset is a third message:** someone who sings everything 30 cents flat sang the melody correctly in a slightly different tuning. The app measures this once per take and says it separately ("you sang the whole take 30 cents flat"), instead of marking every note orange.

## Dataset and metrics

Build the test set before changing any parameter; otherwise every change is tuned to one voice singing Beat It.

### Recorded takes

- **15–20 takes from 3–4 different people.** More voices matters more than more takes. Include one low male voice and one high voice, since octave errors depend on range.
- **4–5 short melodies chosen to stress the system:** repeated same-pitch notes, octave leaps, a fast run, long held notes (vibrato), and a slow legato line (scoops and glides).
- **All three modes:** singing, humming, whistling.
- **The score is the label.** No hand-labeling needed.
- **Caveat:** the score mixes singer mistakes with transcriber mistakes. Where the transcription and the aligned score disagree, listen and decide which is right ("silver labels").
- **Freeze a baseline first:** tag today's pipeline as v0 and record its scores. Every change must beat v0 on held-out takes.

### Synthetic takes with exact ground truth

Extend `tools/make_take.py` to render audio from a pitch curve you control, adding vibrato (5–7 Hz, ±30–100 cents), scoops, glides between notes, slow tuning drift and energy dips on repeated notes. Every boundary is then known exactly, so the segmenter can be tested on its own.

### Metrics, in two layers

| Layer | What it judges | Metrics |
| --- | --- | --- |
| Pitch curve | The f0 tracker | Pitch accuracy within 50 cents, octave-error rate, voicing recall and false alarms |
| Notes | The segmenter | Note-level F-measure from `mir_eval.transcription` (onset within 50 ms, pitch within 50 cents), with and without offsets; missed / extra / wrong counts from `compare_take.py` |

- Report the median take and the worst take; the worst one is what a demo shows.
- Report onset error as mean (bias) and spread separately. A constant bias can simply be subtracted.

## Pitch tracker choice

Pick the tracker by measurement, not by reputation: all candidates sit behind one interface and are compared on the pitch-curve metrics.

**Interface:** every tracker returns, per frame (hop about 10 ms): time, f0 in Hz (or none), voicing probability. The segmenter only sees this, so trackers can be swapped freely.

| Candidate | Type | Notes |
| --- | --- | --- |
| pYIN (librosa) | Classic DSP | Already used in whistle.py; has its own smoothing; slower in Python but fine for short takes |
| torchcrepe (CREPE) | Pretrained neural net | Try its Viterbi decoding and its periodicity output as voicing |
| RMVPE | Pretrained neural net | Built for vocals, robust to noise |
| SwiftF0 | Pretrained, lightweight | Newer; benchmark it before trusting it |

### Pitch range per mode

| Mode | Range |
| --- | --- |
| Singing / humming | about 65–1050 Hz |
| Whistling | about 500–4000 Hz |

Mode can be detected automatically from a quick wide-range first pass (median pitch). That would fold whistle.py into the main pipeline as a parameter set instead of a separate route.

### Octave errors

- Estimate the singer's centre as the median pitch of confidently voiced frames.
- Apply a range prior of about ±1 octave around that centre.
- Short excursions (under about 100 ms) that jump almost exactly ±12 semitones from the smoothed curve are folded back.
- The same check runs again on finished notes (see Segmentation, stage 6).

**Why they happen:** a hummed 150 Hz note also has harmonics at 300, 450, 600 Hz. Laptop and cheap mics cut the lows, so the 300 Hz harmonic can be louder than the fundamental, and the tracker briefly reports 300 Hz. This is an octave error, not aliasing.

**Three ways to catch them (all own DSP, after the tracker):**

- **Shape in time (cheapest):** a jump of almost exactly 12 semitones that lasts only a few frames and returns to the same note on both sides is folded back. Real singers don't do that; a real octave leap holds.
- **Spectrum check:** when the tracker says 300 Hz, check for real energy at 150 Hz; if it's there, 150 Hz is probably the true note.
- **Calibration range:** if the user's range is around 150 Hz, 300 Hz is already suspicious.

## Segmentation design

Segmentation turns the pitch curve into a step function in the cents domain, taking each decision from the signal that carries it best.

| Decision | Best evidence |
| --- | --- |
| Where a note starts | Energy rise, voicing onset, start of a pitch transition |
| Which pitch it has | The stable middle of the note, not its attack |
| Where a note ends | Voicing drop, energy dip, or the next onset |
| Splitting repeated same-pitch notes | Energy dips only; the pitch curve shows no jump |

### Stages

1. **Voicing mask with hysteresis.** Turn on above about 0.6 voicing probability, off below about 0.4, combined with an energy gate set in dB relative to the take's own loudness. Fill unvoiced gaps under about 30–40 ms only when the pitch matches on both sides; otherwise the gap is a boundary.
2. **Tuning offset.** Histogram of cents mod 100 over stable frames only (small pitch slope), as a circular mean. Scoop and glide frames would bias it. Correct the global offset; report slow drift as feedback instead of hiding it.
3. **Segment the curve.**
   - **v1, hysteresis quantizer:** median-filter the curve (about 50–70 ms), hold the current note while within about ±70 cents of its centre, switch only after the deviation lasts a minimum time. The wide band absorbs vibrato. Simple but greedy.
   - **v2, optimal piecewise-constant fit:** choose boundaries that minimise each segment's L1 deviation from its own median plus a penalty β per new segment, with a minimum length (dynamic programming or PELT; cheap at 100 frames/s). Vibrato becomes variance inside a segment, so β is tuned against vibrato variance (A²/2 for amplitude A).
   - **Optional later: note-level HMM** in the style of the Tony / pYIN-note tracker (attack, stable and silence states per semitone, Viterbi).
4. **Split repeated notes.** Inside a stable-pitch segment, split at local minima of the smoothed energy (about 20 ms, in dB) at least about 3–6 dB deep. Spectral flux is weak on humming.
5. **Assign pitch and times.**
   - Pitch = median of frames with small pitch slope; skip the first 30–40% if it scoops in. A scoop never becomes its own note.
   - Onset = the attack, including the scoop, because listeners place the note there. Measure any constant bias and subtract it.
   - Glide frames between notes are "transition" frames; the boundary goes at the glide start or its steepest point, whichever measures better.
6. **Clean-up.**
   - Merge neighbours with the same pitch, a gap under about 50 ms and no energy dip.
   - A note under the minimum length is absorbed by the neighbour closest in pitch.
   - A short note ±12 from both neighbours is an octave error and is folded.
   - Minimum note length can scale with tempo, for example 0.4 × the song's shortest note.
7. **Confidence and cents.** Each note gets `cents_off` and a `confidence` from mean voicing probability and pitch stability (see Note representation).

### Why vibrato needs hysteresis and time, not just a threshold

- Rounding every frame to the nearest semitone turns vibrato into fake notes (E, F, E, D#, E…), because frames near the vibrato peaks cross the ±50-cent boundary.
- A threshold of 51 cents is not enough: a sine spends most of its time near its peaks, so several frames per cycle sit right at the edge. Real vibrato also varies between singers (±30 to ±80 cents) and the tracker adds jitter.
- No fixed threshold survives every singer, so three things work together:
  - **Hysteresis:** switch only past a wider band (about ±70 cents), like a Schmitt trigger.
  - **Time rule:** the pitch must stay past the band for about 60 ms; a vibrato peak is over by then, a real note change is not.
  - **Sliding median:** a window of about one vibrato cycle (150–200 ms) cancels the wobble and finds the centre. Use it to decide which note; use the raw curve to place the start.
- The vibrato width can also be measured per take and the band set from it.
- All of this is job 2 (your own segmentation code), the same whichever pitch tracker is used.

### Loudness envelope: splitting repeated notes

The pitch curve cannot separate two notes on the same pitch ("da, da" both on E: about 100 frames all on E). The loudness envelope can.

- **Envelope:** loudness over time, ignoring pitch. Classic shape ADSR: attack, decay, sustain, release. A voice has a small attack and a long sustain.
- **How to compute it:** same 10 ms frames as the pitch curve; RMS of each frame, converted to dB, smoothed over about 20 ms. This gives a second curve next to the pitch curve.
- **Split rule:** same pitch, but an energy dip of about 3–6 dB followed by a fresh attack → two notes.
- **Consonants help:** the "d" in "da" or "l" in "la" makes a few unvoiced frames, a gap in the pitch curve, which is also a split point.
- **Spectral side of the attack:** an attack also changes the spectrum (a broadband transient, bright harmonics that fade first). Spectral flux detects that; it works well on consonants and plucked instruments but is weak on humming, so energy is the main cue for voice.
- **A time threshold alone is risky:** it would chop a note held for two beats in half.

### Tempo (BPM) and time signature

- Use tempo for global limits, such as the minimum note length (at 120 BPM a 30 ms note is almost certainly junk).
- Never snap notes onto the beat grid: that would hide the timing mistakes the coach is meant to point out.

### How much to use the reference song

- **Allowed (global):** octave and transposition registration, tuning, tempo (for the minimum note length), expected note count.
- **Not allowed (per note):** the reference must never decide individual notes, or the coach hears what it expects and grading becomes self-fulfilling.
- **Possible later:** score-informed assessment, aligning the pitch curve to the song with DTW and judging each song note's aligned region. More robust, but worse at catching confident wrong notes, so it would supplement free transcription, not replace it.

## Parameter tuning

"Training on my voice" means tuning about 8–12 pipeline parameters against the labeled takes, not fine-tuning a neural network on a few minutes of audio.

- **Parameters:** voicing thresholds, energy gate, median-filter length, β, minimum segment length, energy-dip depth, merge gap, stable-slope threshold.
- **Search:** a full grid explodes at this size; use random search or Optuna's TPE sampler.
- **Objective:** mean note-level F-measure across folds; also watch the worst fold.
- **Folds:** leave-one-singer-out and leave-one-melody-out, not random splits. Overfitting to one singer or one melody is the real risk.
- **Picking values:** prefer the middle of a flat plateau over the sharpest peak. A sharp peak on 15 takes is overfitting.

## Which component owns each idea

| Component | Owns |
| --- | --- |
| Pitch tracker (pYIN, or a neural net such as CREPE / RMVPE) | Job 1 only: per frame, the pitch and how sure it is that the voice is on |
| Own DSP code (segmentation) | Cents, tuning offset, hysteresis + minimum time, sliding median, octave folding, loudness envelope and its dips, deciding that a voicing gap means a new note |
| api (.NET) | Grading against the song, green / orange / red colours, timing feedback |

## Demo strategy

The demo choice is between a pipeline overfit to Usama's voice and a more general one; whistling is the safest thing to show either way.

### Starting point (generation 1)

- Reference: the Beat It chorus, about 15 seconds, written as an array of notes with pitch (e.g. A4) and length (half, quarter, sixteenth).
- Takes: one 45-second recording per take with humming, whistling and singing; 15 takes in total.
- Built mostly by vibe coding against that reference. Result: the song is recognisable but sounds goofy; presentable as a demo if notes can be corrected by hand.
- Next step needs real DSP and music-theory work, not more vibe coding.

### Options

| Option | Upside | Risk |
| --- | --- | --- |
| A. Overfit to Usama's voice | Solid-looking MVP on stage | Falls apart if judges try it with their own voice |
| B. Make it robust for any voice | Survives a live test by others | May be less accurate on Usama's own takes |

### Option C: calibration step (middle path)

Tune on Usama's voice, but start every session with a short calibration: the user hums one long note, then a short scale up and down. A few seconds of audio turn four guesses into four measurements:

| Measured | Used for |
| --- | --- |
| Tuning offset (e.g. 20 cents flat overall) | Cents correction for the whole session |
| Voice range | Pitch-tracker limits around this voice; fewer octave errors |
| Loudness on this mic | Energy gate and loudness-dip threshold |
| Vibrato width on the long note | Width of the hysteresis band |

- Harmonics and timbre need no calibration: pYIN only looks at the period and handles different timbres.
- Cheap to build, looks like a polished onboarding step, and covers the case where a judge grabs the mic.

### Recommendation for the limited time

- Open the demo with whistling: already 0 missed notes, and a whistle is close to a pure sine, so pitch is easy to track.
- Reuse the pYIN path from whistle.py for humming, with a lower pitch range. The code already exists, so it is cheap.
- Add the simple segmentation on top: sliding median, hysteresis with a minimum time, splits at loudness dips.
- Skip the neural trackers and the parameter tuning until after the hackathon.
- Before the demo, have the teammate hum Beat It twice. If it breaks on his voice, better to find out before going on stage.

### Still open

- [ ] Option A, B, or a mix?
- [ ] Usama's third point on the demo (to be added).

## Build order

Each milestone ends with a score from the evaluation tools, so progress is measured, not guessed.

- [ ] **M0 Baseline:** tag the current pipeline as v0 and record its scores on the existing takes.
- [ ] **M1 Evaluation:** add `mir_eval` note F-measure and pitch-curve metrics to the scoring tools; report median, worst and onset bias.
- [ ] **M2 Synthetic takes:** extend `make_take.py` to render from a controlled pitch curve (vibrato, scoops, glides, drift, energy dips).
- [ ] **M3 Recorded takes:** 15–20 takes, 3–4 voices, 4–5 melodies, all three modes.
- [ ] **M4 Tracker interface and bake-off:** pYIN, torchcrepe, RMVPE behind one interface; pick by pitch-curve metrics.
- [ ] **M5 Note format:** add `cents_off`, `confidence` and the take's `tuning_offset_cents` to the transcriber's output and the api contract.
- [ ] **M6 Segmenter v1:** voicing hysteresis, tuning offset, hysteresis quantizer, energy-dip splits, clean-up.
- [ ] **M7 Segmenter v2:** piecewise-constant fit with penalty β; keep whichever scores better.
- [ ] **M8 Tuning:** Optuna search with leave-one-singer-out and leave-one-melody-out folds.
- [ ] **M9 UI:** green / orange / red notes and the tuning-offset message in the web piano roll.

## Open decisions and notes for Claude in VS Code

### Open decisions

- [ ] Green / orange thresholds: start at ±20 and 50 cents, or something else? Wider in hum mode?
- [ ] Correct slow tuning drift, or only report it?
- [ ] Segmenter v2 (penalty fit) straight away, or v1 first?
- [ ] Is score-informed assessment (DTW) in scope for the hackathon?
- [x] How Claude in VS Code should work: decided, see Working style below.

* [ ] Usama's question: could a hybrid "democratic" solution combine the existing approaches, for example several pitch trackers voting per frame?

### Notes for Claude in VS Code

- Work one milestone from Build order at a time, and run the scoring tools after each one.
- Keep the f0 tracker and the segmenter separate, joined only by the per-frame interface (time, f0, voicing probability).
- Never let the reference song decide individual notes; global use only (see Segmentation design).
- Recorded takes stay out of git (`transcriber/takes/`).

### Working style for Claude in VS Code

- Speedrun mode for Hackstage: Claude writes the code and fixes issues directly; no hints-only teaching during the hackathon.
- Keep it fun. When Claude knows the answer, give it directly; don't hold it back. When neither Claude nor Usama knows, point to leads: name the subjects and context to investigate (pitch curve, segmentation, neural network, and so on) so Usama can research and ask others.
- Plan the work as a roadmap of small, modular commits, one milestone at a time.

### Expected blockers, most likely first

1. **Thresholds:** first values for dip depth, hysteresis band and minimum time will be wrong. Change one knob at a time and rerun `compare_take.py`.
2. **Repeated notes:** humming barely dips, so splits get missed or long notes get chopped. Expect real time here.
3. **Timing offset:** onsets land consistently early or late. Measure the mean error and subtract it.
4. **Octave flips on low voices:** fixed by the fold-back rule.

### Debug plot (build it early)

One figure, time on the x-axis: the pitch curve in cents above the loudness curve in dB, with detected notes and the score's notes drawn as two sets of boxes. When something breaks, the cause is visible: a loudness dip that chopped a note, a vibrato peak that crossed the band.

### Input mode for the demo

Ask users to sing on "da, da, da". The vowel gives clean pitch and every "d" gives a free split point. Humming has clean pitch but no splits on repeated notes.

## Tonight's order (about 9 hours)

Lowest effort and highest payoff first; everything below the line waits until after the hackathon.

1. Debug plot plus a v0 baseline score on the existing takes.
2. pYIN for all voice input (reuse whistle.py), with a pitch range per mode.
3. Segmenter v1: sliding median, hysteresis band, minimum time.
4. Octave fold-back rule.
5. Tuning offset and `cents_off` per note in the output.
6. Splits at loudness dips and voicing gaps.
7. Onset bias: measure the mean error and subtract it.
8. Two takes from the teammate as a robustness check.
9. Stretch: calibration step; green / orange / red notes in the web UI.

After the hackathon: neural trackers, segmenter v2, Optuna tuning, synthetic takes, DTW.

## Prompt for Claude in VS Code

```text
You are helping me improve the transcriber service of Hackstage, a hackathon melody practice coach (web: TypeScript/Vite, api: .NET, transcriber: Python FastAPI in transcriber/). The full plan is in docs/transcriber-plan.md; read it first, then read transcriber/ and tools/ (compare_take.py, make_take.py, cleanup.py, whistle.py).

I have about 9 hours. This is speedrun mode: once I approve the roadmap, you write the code. When you know the answer, give it. When neither of us knows, name the topics I should research.

Step 1, before writing any code: give me a roadmap of commits for the "Tonight's order" list in the plan.

Commit rules:
- Small and modular: one idea per commit, so I can roll back to any point and investigate. A two-line commit (e.g. a health check or a config value) is fine; don't split for the sake of splitting.
- Every commit leaves the service running and the tests passing.
- Keep the old pipeline selectable (a mode or flag) until the new one beats it, so rollback never needs git surgery.
- Any commit that changes transcription behaviour ends with a compare_take.py run on the takes in transcriber/takes/; report missed / extra / wrong notes and onset error against the v0 baseline.
- Readable code: named parameters for every threshold (no magic numbers), short docstrings saying why, not what.
- Commit messages: conventional style (feat:, fix:, chore:, test:), one line plus a short body.

For each commit in the roadmap give: the message, files touched, what it changes, and how I verify it (command or plot). Group commits by the numbered steps in the plan. Then wait for my go before coding.
```
