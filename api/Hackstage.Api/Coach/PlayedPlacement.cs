namespace Hackstage.Api.Coach;

/// <summary>Estimates where each played note sits in the score, for drawing it on the piano roll.</summary>
public static class PlayedPlacement
{
    /// <summary>
    /// Matched notes are anchors (their time ↔ their score beat). Notes between anchors are
    /// interpolated; notes outside them follow the written tempo from the nearest anchor.
    /// </summary>
    public static List<PlayedOnScore> Place(CoachContext ctx, IReadOnlyList<AlignStep> path)
    {
        var anchors = path
            .Where(s => s.Type == StepType.Match)
            .Select(s => (Time: ctx.Played[s.Played].Time, Beat: ctx.Song.Notes[s.Target].Start))
            .OrderBy(a => a.Time)
            .ToList();

        return ctx.Played
            .Select(p => new PlayedOnScore(p.Pitch, Round(p.Time), Round(p.Duration), p.Velocity, Round(BeatAt(ctx, anchors, p.Time)),
                p.CentsOff, p.Confidence))
            .ToList();
    }

    private static double BeatAt(CoachContext ctx, List<(double Time, double Beat)> anchors, double time)
    {
        if (anchors.Count == 0) return ctx.RecordingToScore(time);

        var after = anchors.FindIndex(a => a.Time >= time);
        if (after > 0)
        {
            var (t0, b0) = anchors[after - 1];
            var (t1, b1) = anchors[after];
            return t1 - t0 < 1e-9 ? b0 : b0 + (b1 - b0) * (time - t0) / (t1 - t0);
        }

        // Before the first or after the last anchor: follow the written tempo from it.
        var anchor = after == 0 ? anchors[0] : anchors[^1];
        var anchorSeconds = ctx.ScoreToRecording(anchor.Beat);
        return ctx.RecordingToScore(anchorSeconds + (time - anchor.Time));
    }

    private static double Round(double value) => Math.Round(value, 4);
}
