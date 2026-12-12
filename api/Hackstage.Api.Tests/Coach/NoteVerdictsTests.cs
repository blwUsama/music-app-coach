using Hackstage.Api.Coach;
using Hackstage.Api.Songs;
using static Hackstage.Api.Tests.Coach.CoachTestData;

namespace Hackstage.Api.Tests.Coach;

public class NoteVerdictsTests
{
    private static (List<CoachEvent> Events, CoachSummary Summary) Run(
        Song song, List<PlayedNote> played, CoachMode mode = CoachMode.Strict, double start = 0, double latencyMs = 0)
    {
        var (ctx, path) = Align(song, played, mode, start, latencyMs);
        return NoteVerdicts.Build(ctx, path);
    }

    [Fact]
    public void Perfect_take_scores_100()
    {
        var song = CMajor();
        var (events, summary) = Run(song, PerfectTake(song, start: 1.0), start: 1.0);

        Assert.Equal(100, summary.Score);
        Assert.All(events, e => Assert.Equal((Verdict.Correct, Verdict.OnTime, Verdict.Ok), (e.Pitch, e.Timing, e.Length)));
    }

    [Fact]
    public void Reports_wrong_pitch_octave_missed_and_extra()
    {
        var song = CMajor();
        var played = PerfectTake(song, tweak: (i, p) => i switch
        {
            1 => p with { Pitch = 63 },          // wrong
            2 => p with { Pitch = 64 + 12 },     // octave
            4 => null,                           // missed
            _ => p,
        });
        played.Add(new PlayedNote(80, 3.25, 0.1, 0.5)); // extra, between beats 6 and 7

        var (events, summary) = Run(song, played);

        Assert.Equal(Verdict.Wrong, events.Single(e => e.Target == 1).Pitch);
        Assert.Equal(Verdict.Octave, events.Single(e => e.Target == 2).Pitch);
        Assert.Equal(Verdict.Missed, events.Single(e => e.Target == 4).Type);
        Assert.Single(events, e => e.Type == Verdict.Extra);
        Assert.Equal(new VerdictCounts(5, 1, 1, 1, 1, 0, 0, 0, 0), summary.Counts);
        Assert.Equal(5.0 / 8, summary.NoteAccuracy);
    }

    [Fact]
    public void Jam_mode_counts_octaves_as_right()
    {
        var song = CMajor(1);
        var played = PerfectTake(song, tweak: (_, p) => p with { Pitch = p.Pitch - 12 });

        Assert.Equal(0, Run(song, played, CoachMode.Strict).Summary.NoteAccuracy);
        Assert.Equal(1, Run(song, played, CoachMode.Jam).Summary.NoteAccuracy);
    }

    [Fact]
    public void Hum_mode_gives_a_semitone_off_half_credit_as_close()
    {
        var song = CMajor(1);
        var played = PerfectTake(song, tweak: (i, p) => i switch
        {
            0 => p with { Pitch = p.Pitch - 1 },        // close
            1 => p with { Pitch = p.Pitch + 1 - 12 },   // close, an octave down
            2 => p with { Pitch = p.Pitch + 3 },        // wrong
            _ => p,
        });

        var (events, summary) = Run(song, played, CoachMode.Hum);

        Assert.Equal([Verdict.Close, Verdict.Close, Verdict.Wrong], events.Take(3).Select(e => e.Pitch));
        Assert.Equal(new VerdictCounts(1, 1, 0, 0, 0, 0, 0, 0, 0, 2), summary.Counts); // one bar: C D E F
        Assert.Equal((1 + 2 * 0.5) / 4, summary.NoteAccuracy); // close is half right, never fully right
        Assert.Equal(1.0 / 4, Run(song, played, CoachMode.Strict).Summary.NoteAccuracy);
        Assert.Equal(0, Run(song, played, CoachMode.Strict).Summary.Counts.Close);
    }

    [Fact]
    public void Early_and_late_beyond_tolerance()
    {
        var song = CMajor(1);
        var played = PerfectTake(song, tweak: (i, p) => i switch
        {
            1 => p with { Time = p.Time - 0.12 },
            2 => p with { Time = p.Time + 0.05 }, // inside ±70 ms
            3 => p with { Time = p.Time + 0.2 },
            _ => p,
        });

        var (events, summary) = Run(song, played);

        Assert.Equal((Verdict.Early, -120.0), (events[1].Timing, events[1].OffsetMs));
        Assert.Equal(Verdict.OnTime, events[2].Timing);
        Assert.Equal((Verdict.Late, 200.0), (events[3].Timing, events[3].OffsetMs));
        Assert.Equal((1, 1), (summary.Counts.Early, summary.Counts.Late));
    }

    [Fact]
    public void Latency_is_removed_before_judging()
    {
        var song = CMajor(1);
        var played = PerfectTake(song, tweak: (_, p) => p with { Time = p.Time + 0.09 });

        Assert.All(Run(song, played).Events, e => Assert.Equal(Verdict.Late, e.Timing));
        Assert.All(Run(song, played, latencyMs: 90).Events, e => Assert.Equal(Verdict.OnTime, e.Timing));
    }

    [Fact]
    public void Jam_mode_tolerates_a_gradual_slowdown()
    {
        var song = CMajor();
        // Each beat 30 ms longer than written: a slow, smooth ritardando.
        var played = PerfectTake(song, tweak: (i, p) => p with { Time = p.Time + 0.03 * i });

        Assert.True(Run(song, played, CoachMode.Strict).Summary.Counts.Late >= 4);
        Assert.Equal(0, Run(song, played, CoachMode.Jam).Summary.Counts.Late);
    }

    [Fact]
    public void Strict_mode_flags_a_pause_once_then_follows_the_player()
    {
        var song = CMajor(2);
        // On time, then a 0.6 s pause before note 4, then on time again from there.
        var played = PerfectTake(song, tweak: (i, p) => i >= 4 ? p with { Time = p.Time + 0.6 } : p);

        var (events, summary) = Run(song, played);

        Assert.Equal((Verdict.Late, 600.0), (events[4].Timing, events[4].OffsetMs));
        Assert.Equal(1, summary.Counts.Late);
        Assert.All(events.Skip(5), e => Assert.Equal(Verdict.OnTime, e.Timing));
    }

    [Fact]
    public void Strict_mode_still_catches_gradual_drift()
    {
        var song = CMajor(2);
        // 40 ms later every beat: never a jump, but adds up.
        var played = PerfectTake(song, tweak: (i, p) => p with { Time = p.Time + 0.04 * i });

        Assert.True(Run(song, played).Summary.Counts.Late >= 5);
    }

    [Fact]
    public void Short_and_long_notes()
    {
        var song = CMajor(1);
        var played = PerfectTake(song, tweak: (i, p) => i switch
        {
            0 => p with { Duration = 0.1 },  // 20 % of 0.5 s
            1 => p with { Duration = 1.0 },  // 200 %
            _ => p,
        });

        var (events, _) = Run(song, played);

        Assert.Equal(Verdict.Short, events[0].Length);
        Assert.Equal(Verdict.Long, events[1].Length);
        Assert.Equal(Verdict.Ok, events[2].Length);
    }

    [Fact]
    public void Silence_scores_zero()
    {
        var (events, summary) = Run(CMajor(1), []);

        Assert.Equal(0, summary.Score);
        Assert.All(events, e => Assert.Equal(Verdict.Missed, e.Type));
    }
}
