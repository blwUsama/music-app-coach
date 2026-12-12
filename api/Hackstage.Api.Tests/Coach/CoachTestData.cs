using Hackstage.Api.Coach;
using Hackstage.Api.Songs;

namespace Hackstage.Api.Tests.Coach;

internal static class CoachTestData
{
    /// <summary>120 BPM 4/4 (0.5 s per beat), one quarter note per beat.</summary>
    public static Song Scale(params int[] pitches) => new(
        "scale", "Scale", 120, new TimeSignature(4, 4), [new TempoChange(0, 120)],
        pitches.Select((p, i) => new SongNote(p, i, 1, 0.8)).ToList());

    public static Song CMajor(int bars = 2) =>
        Scale(Enumerable.Range(0, bars * 4).Select(i => new[] { 60, 62, 64, 65, 67, 69, 71, 72 }[i % 8]).ToArray());

    /// <summary>Plays the song exactly, optionally starting later and with a per-note tweak.</summary>
    public static List<PlayedNote> PerfectTake(Song song, double start = 0, Func<int, PlayedNote, PlayedNote?>? tweak = null)
    {
        var result = new List<PlayedNote>();
        for (var i = 0; i < song.Notes.Count; i++)
        {
            var n = song.Notes[i];
            var note = new PlayedNote(n.Pitch, start + n.Start * 0.5, n.Duration * 0.5 * 0.9, 0.8);
            var tweaked = tweak is null ? note : tweak(i, note);
            if (tweaked is not null) result.Add(tweaked);
        }
        return result;
    }

    public static (CoachContext Ctx, List<AlignStep> Path) Align(
        Song song, IReadOnlyList<PlayedNote> played, CoachMode mode = CoachMode.Strict, double start = 0, double latencyMs = 0)
    {
        var ctx = new CoachContext(song, played, start, 1, mode, latencyMs);
        var path = Aligner.Align(
            song.Notes.Select((n, i) => new Aligner.Target(n.Pitch, ctx.ExpectedSeconds[i])).ToList(),
            ctx.Played.Select(p => new Aligner.Played(p.Pitch, p.Time)).ToList(),
            ctx.Weights);
        return (ctx, path);
    }
}
