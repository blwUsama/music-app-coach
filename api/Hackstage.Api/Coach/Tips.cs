namespace Hackstage.Api.Coach;

/// <summary>Up to three plain-language tips, most important first. Gentle wording on purpose.</summary>
public static class Tips
{
    public const int Max = 3;
    public const double MinDriftBpmPerBar = 2;
    /// <summary>A whole take this far off standard pitch is worth mentioning (a quarter tone is 50).</summary>
    public const double MinTuningOffsetCents = 25;

    /// <summary>
    /// Adds a note about the singer's overall tuning, measured by the transcriber, when there is room.
    /// Notes are judged against the singer's own tuning, so it never costs points; it is
    /// still worth knowing when singing along with a backing track.
    /// </summary>
    public static List<string> WithTuning(IReadOnlyList<string> tips, double? tuningOffsetCents)
    {
        var result = tips.ToList();
        if (tuningOffsetCents is not { } cents || Math.Abs(cents) < MinTuningOffsetCents || result.Count >= Max)
            return result;
        var direction = cents > 0 ? "sharp" : "flat";
        result.Add($"Your whole take sat about {Math.Abs(Math.Round(cents))} cents {direction} of standard pitch. " +
                   "Notes were judged against your own tuning, but with a backing track you'd sound off.");
        return result;
    }

    /// <summary>Says which key the take was judged in, first: it explains why the notes on the roll moved.</summary>
    public static List<string> WithKeyShift(IReadOnlyList<string> tips, int keyShift)
    {
        var result = tips.ToList();
        if (keyShift == 0) return result;
        var steps = Math.Abs(keyShift);
        var direction = keyShift > 0 ? "below" : "above";
        result.Insert(0, $"You hummed {steps} semitone{(steps == 1 ? "" : "s")} {direction} the song's key. " +
                         "That's fine: hum mode judges the melody in your own key.");
        return result.Take(Max).ToList();
    }

    public static List<string> Write(CoachContext ctx, IReadOnlyList<CoachEvent> events, CoachSummary summary, TempoReport tempo)
    {
        var tips = new List<string>();
        var counts = summary.Counts;

        if (ctx.Played.Count == 0)
            return ["We didn't hear any notes. Check the microphone and try again."];

        // 1. The bar with the most wrong or missed notes.
        var countOctaves = ctx.Mode == CoachMode.Strict;
        var mistakes = events
            .Where(e => e.Target is not null && (e.Type == Verdict.Missed || e.Pitch == Verdict.Wrong || (countOctaves && e.Pitch == Verdict.Octave)))
            .ToList();
        var troubleBar = mistakes
            .GroupBy(e => ctx.BarOf(ctx.Song.Notes[e.Target!.Value].Start))
            .OrderByDescending(g => g.Count()).ThenBy(g => g.Key)
            .FirstOrDefault();
        if (troubleBar is { } bar && bar.Count() >= 2)
            tips.Add($"Bar {bar.Key} has {bar.Count()} wrong or missed notes. Try it on its own at 80 % speed.");
        else if (mistakes.Count is > 0 and <= 3)
            // Few, scattered mistakes: name each one.
            tips.Add("Watch " + JoinAnd(mistakes.Select(e =>
                $"bar {ctx.BarOf(ctx.Song.Notes[e.Target!.Value].Start)} ({Describe(e)})")) + ".");

        // 2. Speeding up or slowing down.
        // Only a trend two windows in a row agree on. A one-off pause shows up as a drop
        // and then a recovery, which is not "slowing down".
        var strongestDrift = tempo.Drift
            .Zip(tempo.Drift.Skip(1), (a, b) => (First: a, Second: b))
            .Where(p => Math.Sign(p.First.BpmPerBar) == Math.Sign(p.Second.BpmPerBar)
                        && Math.Min(Math.Abs(p.First.BpmPerBar), Math.Abs(p.Second.BpmPerBar)) >= MinDriftBpmPerBar)
            .Select(p => Math.Abs(p.First.BpmPerBar) >= Math.Abs(p.Second.BpmPerBar) ? p.First : p.Second)
            .OrderByDescending(d => Math.Abs(d.BpmPerBar))
            .FirstOrDefault();
        if (strongestDrift is { } drift)
            tips.Add(drift.BpmPerBar > 0
                ? $"You speed up around bar {ctx.BarOf(drift.Beat)}. Keep the beat steady there."
                : $"You slow down around bar {ctx.BarOf(drift.Beat)}. Keep the beat steady there.");

        // 3. A consistent lean ahead of or behind the beat.
        if (counts.Late >= 3 && counts.Late >= 2 * counts.Early)
            tips.Add("You tend to come in a little late. Listen for the click and land on it.");
        else if (counts.Early >= 3 && counts.Early >= 2 * counts.Late)
            tips.Add("You tend to rush ahead of the beat. Let each note wait for the click.");

        // 4. A real pause (not a missed onset).
        var hesitation = tempo.Dips.FirstOrDefault(d => d.Cause == Verdict.Hesitation);
        if (hesitation is not null)
        {
            // The dip is stamped where the slow gap starts; the pause is felt before the next note.
            var index = tempo.Points.ToList().FindIndex(p => p.Beat == hesitation.Beat);
            var nextBeat = index >= 0 && index + 1 < tempo.Points.Count ? tempo.Points[index + 1].Beat : hesitation.Beat;
            var onDownbeat = Math.Abs(nextBeat / ctx.BarBeats - Math.Round(nextBeat / ctx.BarBeats)) < 1e-6;
            tips.Add(onDownbeat
                ? $"You hesitated going into bar {ctx.BarOf(nextBeat)}. Practise that change slowly."
                : $"You hesitated in bar {ctx.BarOf(nextBeat)}. Practise that passage slowly.");
        }

        // 5. Octaves (strict only) and short notes.
        if (ctx.Mode == CoachMode.Strict && counts.WrongOctave >= 2)
            tips.Add($"{counts.WrongOctave} notes were in the wrong octave.");
        if (ctx.Mode == CoachMode.Hum && counts.Close >= 3)
            tips.Add($"{counts.Close} notes were a semitone off. Hum mode gives them half credit; aim to land them exactly.");
        if (counts.TooShort >= 3)
            tips.Add($"Hold notes for their full length: {counts.TooShort} were cut short.");

        if (tips.Count == 0)
            tips.Add(summary.Score >= 90
                ? "Clean take! Try it 10 % faster."
                : "Good effort. Play it again and compare.");

        return tips.Take(Max).ToList();
    }

    private static string Describe(CoachEvent e) =>
        e.Type == Verdict.Missed ? "missed note" : e.Pitch == Verdict.Octave ? "wrong octave" : "wrong note";

    private static string JoinAnd(IEnumerable<string> parts)
    {
        var list = parts.ToList();
        return list.Count <= 1 ? string.Concat(list) : string.Join(", ", list[..^1]) + " and " + list[^1];
    }
}
