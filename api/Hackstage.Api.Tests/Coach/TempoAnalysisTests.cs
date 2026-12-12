using Hackstage.Api.Coach;
using static Hackstage.Api.Tests.Coach.CoachTestData;

namespace Hackstage.Api.Tests.Coach;

public class TempoAnalysisTests
{
    private static TempoReport Run(Hackstage.Api.Songs.Song song, List<PlayedNote> played, CoachMode mode = CoachMode.Strict)
    {
        var (ctx, path) = Align(song, played, mode);
        return TempoAnalysis.Analyze(ctx, path);
    }

    [Fact]
    public void Steady_take_matches_target_everywhere()
    {
        var song = CMajor(4);
        var report = Run(song, PerfectTake(song));

        Assert.All(report.Points, p => Assert.Equal(120, p.Bpm, 1));
        Assert.Equal([1, 2, 3, 4], report.Bars.Select(b => b.Bar));
        Assert.Equal(0, report.Steadiness);
        Assert.All(report.Drift, d => Assert.Equal(0, d.BpmPerBar, 1));
        Assert.Empty(report.Dips);
    }

    [Fact]
    public void Rushing_shows_positive_drift()
    {
        var song = CMajor(4);
        // Each beat a little shorter than the last: speeding up.
        var played = new List<PlayedNote>();
        double t = 0, beat = 0.5;
        foreach (var note in song.Notes)
        {
            played.Add(new PlayedNote(note.Pitch, t, beat * 0.9, 0.8));
            t += beat;
            beat *= 0.98;
        }

        var report = Run(song, played, CoachMode.Jam);

        Assert.All(report.Drift, d => Assert.True(d.BpmPerBar > 2, $"drift {d.BpmPerBar}"));
        Assert.True(report.Bars[^1].Bpm > report.Bars[0].Bpm + 10);
    }

    [Fact]
    public void A_pause_between_clean_notes_is_a_hesitation()
    {
        var song = CMajor(2);
        var played = PerfectTake(song, tweak: (i, p) => i >= 5 ? p with { Time = p.Time + 0.4 } : p);

        var dip = Assert.Single(Run(song, played, CoachMode.Jam).Dips);

        Assert.Equal((4.0, Verdict.Hesitation), (dip.Beat, dip.Cause));
        Assert.Equal(66.67, dip.Bpm, 2); // one beat took 0.9 s instead of 0.5 s
    }

    [Fact]
    public void A_dip_next_to_a_missed_note_blames_the_missed_onset()
    {
        var song = CMajor(2);
        // Note 5 not heard and the player is slightly late afterwards.
        var played = PerfectTake(song, tweak: (i, p) => i == 5 ? null : i > 5 ? p with { Time = p.Time + 0.3 } : p);

        var dip = Assert.Single(Run(song, played, CoachMode.Jam).Dips);

        Assert.Equal(Verdict.MissedNote, dip.Cause);
    }

    [Fact]
    public void Written_tempo_changes_are_not_mistakes()
    {
        var song = CMajor(3) with { TempoChanges = [new(0, 120), new(4, 90), new(8, 60)] };
        var (ctx, _) = Align(song, []);
        var played = song.Notes.Select((n, i) => new PlayedNote(n.Pitch, ctx.ExpectedSeconds[i], 0.3, 0.8)).ToList();

        var report = Run(song, played);

        Assert.Equal([120, 90, 60], report.Bars.Select(b => b.TargetBpm));
        Assert.Equal(0, report.Steadiness, 1);
        Assert.Empty(report.Dips);
    }

    [Fact]
    public void Placement_puts_played_notes_on_their_beats()
    {
        var song = CMajor(1);
        var played = PerfectTake(song, start: 2);
        played.Add(new PlayedNote(90, 2 + 0.25 * 3, 0.1, 0.5)); // extra half-way between beats 1 and 2
        var (ctx, path) = Align(song, played, start: 2);

        var placed = PlayedPlacement.Place(ctx, path);

        Assert.Equal([0, 1, 1.5, 2, 3], placed.Select(p => p.Beat));
    }

    [Fact]
    public void Too_few_notes_gives_an_empty_report()
    {
        var song = CMajor(1);
        var report = Run(song, PerfectTake(song).Take(1).ToList());

        Assert.Empty(report.Points);
        Assert.Empty(report.Bars);
        Assert.Equal(0, report.Steadiness);
    }
}
