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

    public static CoachResult Analyze(Song song, IReadOnlyList<PlayedNote> played, double startSeconds = 0, double rate = 1,
        CoachMode mode = CoachMode.Strict, double latencyMs = 0) =>
        Analyze(new CoachContext(song, played, startSeconds, rate, mode, latencyMs));
}
