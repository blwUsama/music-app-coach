namespace Hackstage.Api.Coach;

/// <summary>
/// Aligns played notes to score notes with dynamic time warping.
///
/// Grid: rows = played notes, columns = score notes.
///   diagonal = pair them (cost from pitch, plus a little from timing),
///   right    = score note skipped  (missed),
///   down     = played note inserted (extra).
/// A wrong note costs less than "missed + extra", so it is reported as a wrong pitch.
/// </summary>
public static class Aligner
{
    public readonly record struct Target(int Pitch, double ExpectedSeconds);

    public readonly record struct Played(int Pitch, double Seconds);

    public static double PitchCost(int target, int played, CoachWeights w) =>
        target == played ? 0
        : (target - played) % 12 == 0 ? w.OctaveCost
        : IsClose(target, played, w.CloseSemitones) ? w.CloseCost
        : w.WrongPitchCost;

    /// <summary>Within `semitones` of the target, in any octave (pitch-class distance).</summary>
    public static bool IsClose(int target, int played, int semitones)
    {
        if (semitones <= 0) return false;
        var pitchClass = ((target - played) % 12 + 12) % 12;
        return Math.Min(pitchClass, 12 - pitchClass) <= semitones;
    }

    public static double MatchCost(Target t, Played p, CoachWeights w) =>
        PitchCost(t.Pitch, p.Pitch, w)
        + w.TimeWeight * Math.Min(1, Math.Abs(p.Seconds - t.ExpectedSeconds) / w.TimeScaleSeconds);

    public static List<AlignStep> Align(IReadOnlyList<Target> targets, IReadOnlyList<Played> played, CoachWeights w)
    {
        int n = played.Count, m = targets.Count;
        var cost = new double[n + 1, m + 1];
        for (var i = 1; i <= n; i++) cost[i, 0] = i * w.GapCost;
        for (var j = 1; j <= m; j++) cost[0, j] = j * w.GapCost;

        for (var i = 1; i <= n; i++)
        for (var j = 1; j <= m; j++)
        {
            var diagonal = cost[i - 1, j - 1] + MatchCost(targets[j - 1], played[i - 1], w);
            var missed = cost[i, j - 1] + w.GapCost;
            var extra = cost[i - 1, j] + w.GapCost;
            cost[i, j] = Math.Min(diagonal, Math.Min(missed, extra));
        }

        // Walk back from the corner. On ties prefer the diagonal, then "missed".
        var path = new List<AlignStep>(n + m);
        int r = n, c = m;
        while (r > 0 || c > 0)
        {
            if (r > 0 && c > 0 &&
                Same(cost[r, c], cost[r - 1, c - 1] + MatchCost(targets[c - 1], played[r - 1], w)))
            {
                path.Add(new AlignStep(StepType.Match, c - 1, r - 1));
                r--; c--;
            }
            else if (c > 0 && Same(cost[r, c], cost[r, c - 1] + w.GapCost))
            {
                path.Add(new AlignStep(StepType.Missed, c - 1, -1));
                c--;
            }
            else
            {
                path.Add(new AlignStep(StepType.Extra, -1, r - 1));
                r--;
            }
        }
        path.Reverse();
        return path;
    }

    private static bool Same(double a, double b) => Math.Abs(a - b) < 1e-9;
}
