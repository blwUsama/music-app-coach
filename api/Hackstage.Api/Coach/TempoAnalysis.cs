namespace Hackstage.Api.Coach;

/// <summary>Local tempo, per-bar tempo, steadiness, drift and dips. See docs/coach-result.md.</summary>
public static class TempoAnalysis
{
    public const double DipRatio = 0.85;
    public const int DriftWindowBars = 3;

    private sealed record Span(double Beat, double EndBeat, double Bpm, double TargetBpm, bool SkipsANote);

    public static TempoReport Analyze(CoachContext ctx, IReadOnlyList<AlignStep> path)
    {
        var spans = LocalTempo(ctx, path);
        var points = spans.Select(s => new TempoPoint(s.Beat, Round(s.Bpm), Round(s.TargetBpm))).ToList();
        var bars = PerBar(ctx, spans);
        return new TempoReport(points, bars, Steadiness(bars), Drift(bars), Dips(spans));
    }

    /// <summary>Tempo between each pair of neighbouring matched notes.</summary>
    private static List<Span> LocalTempo(CoachContext ctx, IReadOnlyList<AlignStep> path)
    {
        var missedTargets = path.Where(s => s.Type == StepType.Missed).Select(s => s.Target).ToHashSet();
        var matches = path.Where(s => s.Type == StepType.Match).ToList();
        var spans = new List<Span>();

        for (var k = 0; k + 1 < matches.Count; k++)
        {
            var (a, b) = (matches[k], matches[k + 1]);
            double beatA = ctx.Song.Notes[a.Target].Start, beatB = ctx.Song.Notes[b.Target].Start;
            double timeA = ctx.Played[a.Played].Time, timeB = ctx.Played[b.Played].Time;
            if (beatB - beatA < 1e-9 || timeB - timeA < 1e-3) continue; // chords, or notes on top of each other

            var bpm = 60 * (beatB - beatA) / (timeB - timeA);
            var targetBpm = 60 * (beatB - beatA) / (ctx.ScoreToRecording(beatB) - ctx.ScoreToRecording(beatA));
            var skipsANote = Enumerable.Range(a.Target + 1, Math.Max(0, b.Target - a.Target - 1)).Any(missedTargets.Contains)
                || missedTargets.Contains(a.Target - 1) || missedTargets.Contains(b.Target + 1);
            spans.Add(new Span(beatA, beatB, bpm, targetBpm, skipsANote));
        }
        return spans;
    }

    /// <summary>Average of the spans in each bar, weighted by how many beats each covers.</summary>
    private static List<BarTempo> PerBar(CoachContext ctx, List<Span> spans) =>
        spans
            .GroupBy(s => ctx.BarOf(s.Beat))
            .OrderBy(g => g.Key)
            .Select(g =>
            {
                var weight = g.Sum(s => s.EndBeat - s.Beat);
                return new BarTempo(
                    g.Key,
                    (g.Key - 1) * ctx.BarBeats,
                    Round(g.Sum(s => s.Bpm * (s.EndBeat - s.Beat)) / weight),
                    Round(g.Sum(s => s.TargetBpm * (s.EndBeat - s.Beat)) / weight));
            })
            .ToList();

    /// <summary>
    /// Average absolute jump between neighbouring bars, measured as distance from the target,
    /// so a written ritardando doesn't count as unsteady.
    /// </summary>
    private static double Steadiness(List<BarTempo> bars)
    {
        if (bars.Count < 2) return 0;
        var deviations = bars.Select(b => b.Bpm - b.TargetBpm).ToList();
        return Round(deviations.Zip(deviations.Skip(1), (x, y) => Math.Abs(y - x)).Average());
    }

    /// <summary>Signed trend (BPM per bar, relative to target) over a sliding window. + = rushing.</summary>
    private static List<DriftPoint> Drift(List<BarTempo> bars)
    {
        var drift = new List<DriftPoint>();
        if (bars.Count < 2) return drift;
        var window = Math.Min(DriftWindowBars, bars.Count);
        for (var start = 0; start + window <= bars.Count; start++)
        {
            var slice = bars.Skip(start).Take(window).ToList();
            var slope = Slope(slice.Select(b => (double)b.Bar).ToList(), slice.Select(b => b.Bpm - b.TargetBpm).ToList());
            drift.Add(new DriftPoint(slice[window / 2].Beat, Round(slope)));
        }
        return drift;
    }

    /// <summary>One-off drops below 85 % of target. A dip next to a missed note may be a missed onset, not the player.</summary>
    private static List<TempoDip> Dips(List<Span> spans)
    {
        bool IsDip(int i) => i >= 0 && i < spans.Count && spans[i].Bpm < DipRatio * spans[i].TargetBpm;

        return Enumerable.Range(0, spans.Count)
            .Where(i => IsDip(i) && !IsDip(i - 1) && !IsDip(i + 1))
            .Select(i => new TempoDip(
                spans[i].Beat, Round(spans[i].Bpm), Round(spans[i].TargetBpm),
                spans[i].SkipsANote ? Verdict.MissedNote : Verdict.Hesitation))
            .ToList();
    }

    private static double Slope(IReadOnlyList<double> x, IReadOnlyList<double> y)
    {
        double meanX = x.Average(), meanY = y.Average();
        var denominator = x.Sum(v => (v - meanX) * (v - meanX));
        return denominator < 1e-12 ? 0 : x.Zip(y, (a, b) => (a - meanX) * (b - meanY)).Sum() / denominator;
    }

    private static double Round(double value) => Math.Round(value, 2);
}
