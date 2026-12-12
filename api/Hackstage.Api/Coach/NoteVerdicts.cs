namespace Hackstage.Api.Coach;

/// <summary>Turns the alignment path into per-note verdicts and the summary.</summary>
public static class NoteVerdicts
{
    public const double ShortRatio = 0.5;
    public const double LongRatio = 1.6;

    /// <summary>How much a note a semitone off counts for in hum mode.</summary>
    public const double CloseCredit = 0.5;

    /// <summary>Strict mode re-syncs to the player after a timing jump bigger than this.</summary>
    public const double ResyncJumpSeconds = 0.25;

    public static (List<CoachEvent> Events, CoachSummary Summary) Build(CoachContext ctx, IReadOnlyList<AlignStep> path)
    {
        var events = new List<CoachEvent>(path.Count);
        int correct = 0, wrong = 0, octave = 0, close = 0, missed = 0, extra = 0;
        int onTime = 0, early = 0, late = 0, tooShort = 0, tooLong = 0, matches = 0;
        AlignStep? previous = null;
        double gridShift = 0, previousOffset = 0;

        foreach (var step in path)
        {
            switch (step.Type)
            {
                case StepType.Missed:
                    missed++;
                    events.Add(new CoachEvent(Verdict.Missed, Target: step.Target));
                    continue;
                case StepType.Extra:
                    extra++;
                    events.Add(new CoachEvent(Verdict.Extra, Played: step.Played));
                    continue;
            }

            matches++;
            var target = ctx.Song.Notes[step.Target];
            var played = ctx.Played[step.Played];

            var pitch = target.Pitch == played.Pitch ? Verdict.Correct
                : (target.Pitch - played.Pitch) % 12 == 0 ? Verdict.Octave
                : Aligner.IsClose(target.Pitch, played.Pitch, ctx.Weights.CloseSemitones) ? Verdict.Close
                : Verdict.Wrong;
            if (pitch == Verdict.Correct) correct++;
            else if (pitch == Verdict.Octave) octave++;
            else if (pitch == Verdict.Close) close++;
            else wrong++;

            var offsetSeconds = TimingOffsetSeconds(ctx, step, previous) - gridShift;
            var jump = offsetSeconds - previousOffset;
            if (ctx.Mode == CoachMode.Strict && Math.Abs(jump) > ResyncJumpSeconds)
                // A sudden jump (a pause, or a lurch ahead): this note is flagged with its full
                // offset, then the beat follows the player from here, so one pause isn't
                // counted as every later note being late. Gradual drift never jumps, so it still counts.
                gridShift += jump;
            else
                previousOffset = offsetSeconds;
            var offsetMs = Math.Round(offsetSeconds * 1000);
            var timing = Math.Abs(offsetMs) <= ctx.Weights.ToleranceMs ? Verdict.OnTime
                : offsetMs < 0 ? Verdict.Early : Verdict.Late;
            if (timing == Verdict.OnTime) onTime++;
            else if (timing == Verdict.Early) early++;
            else late++;

            var ratio = played.Duration / Math.Max(1e-6, ctx.ExpectedDurationSeconds(step.Target));
            var length = ratio < ShortRatio ? Verdict.Short : ratio > LongRatio ? Verdict.Long : Verdict.Ok;
            if (length == Verdict.Short) tooShort++;
            else if (length == Verdict.Long) tooLong++;

            events.Add(new CoachEvent(Verdict.Match, step.Target, step.Played, pitch, timing, offsetMs, length));
            previous = step;
        }

        // In jam and hum mode the right note in another octave counts as right.
        // A note a semitone off ("close", hum mode only) gets half credit: it may be the
        // transcriber's wobble, but it may be the singer, and the score must not hide that.
        var rightNotes = ctx.Mode == CoachMode.Strict ? correct : correct + octave + CloseCredit * close;
        var targets = ctx.Song.Notes.Count;
        var noteAccuracy = targets == 0 ? 0 : rightNotes / targets;
        var timingAccuracy = matches == 0 ? 0 : (double)onTime / matches;
        var score = (int)Math.Round(100 * (0.7 * noteAccuracy + 0.3 * timingAccuracy));

        var counts = new VerdictCounts(correct, wrong, octave, missed, extra, early, late, tooShort, tooLong, close);
        return (events, new CoachSummary(score, Math.Round(noteAccuracy, 3), Math.Round(timingAccuracy, 3), counts));
    }

    /// <summary>
    /// Strict: against the steady beat. Jam and hum: against the previous matched note,
    /// so gradual tempo changes (rubato) are not punished.
    /// </summary>
    private static double TimingOffsetSeconds(CoachContext ctx, AlignStep step, AlignStep? previous)
    {
        var actual = ctx.Played[step.Played].Time;
        var expected = ctx.ExpectedSeconds[step.Target];
        if (ctx.Mode != CoachMode.Strict && previous is { } prev)
        {
            var actualGap = actual - ctx.Played[prev.Played].Time;
            var expectedGap = expected - ctx.ExpectedSeconds[prev.Target];
            return actualGap - expectedGap;
        }
        return actual - expected;
    }
}
