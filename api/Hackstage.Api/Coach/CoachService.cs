using Hackstage.Api.Songs;

namespace Hackstage.Api.Coach;

/// <summary>Runs the whole coach: align → verdicts → placement → tempo → tips.</summary>
public static class CoachService
{
    public static CoachResult Analyze(CoachContext ctx)
    {
        var targets = ctx.Song.Notes.Select((n, i) => new Aligner.Target(n.Pitch, ctx.ExpectedSeconds[i])).ToList();
        var played = ctx.Played.Select(p => new Aligner.Played(p.Pitch, p.Time)).ToList();
        var path = Aligner.Align(targets, played, ctx.Weights);

        var (events, summary) = NoteVerdicts.Build(ctx, path);
        var placed = PlayedPlacement.Place(ctx, path);
        var tempo = TempoAnalysis.Analyze(ctx, path);
        var tips = Tips.Write(ctx, events, summary, tempo);

        return new CoachResult(ctx.Song.Id, ctx.Mode, summary, events, placed, tempo, tips);
    }

    /// <summary>Key shifts tried in hum mode: one octave's worth, so every key is covered once.</summary>
    public const int MinKeyShift = -6, MaxKeyShift = 5;

    public static CoachResult Analyze(Song song, IReadOnlyList<PlayedNote> played, double startSeconds = 0, double rate = 1,
        CoachMode mode = CoachMode.Strict, double latencyMs = 0)
    {
        if (mode != CoachMode.Hum || played.Count == 0)
            return Analyze(new CoachContext(song, played, startSeconds, rate, mode, latencyMs));

        // Most people hum in whatever key is comfortable, not the song's. Hum mode judges the
        // melody, so it scores the take in every key and keeps the best; strict stays exact.
        CoachResult? best = null;
        for (var shift = MinKeyShift; shift <= MaxKeyShift; shift++)
        {
            var moved = played.Select(p => p with { Pitch = Math.Clamp(p.Pitch + shift, 0, 127) }).ToList();
            var result = Analyze(new CoachContext(song, moved, startSeconds, rate, mode, latencyMs));
            // Ties go to the smaller shift: the take as sung wins when it is as good.
            if (best is null || result.Summary.Score > best.Summary.Score
                || (result.Summary.Score == best.Summary.Score && Math.Abs(shift) < Math.Abs(best.KeyShift)))
                best = result with { KeyShift = shift };
        }
        return best! with { Tips = Tips.WithKeyShift(best.Tips, best.KeyShift) };
    }
}
