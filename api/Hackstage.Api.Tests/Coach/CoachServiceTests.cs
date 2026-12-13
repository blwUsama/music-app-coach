using Hackstage.Api.Coach;
using static Hackstage.Api.Tests.Coach.CoachTestData;

namespace Hackstage.Api.Tests.Coach;

public class CoachServiceTests
{
    [Fact]
    public void Clean_take_gets_praise()
    {
        var song = CMajor(2);
        var result = CoachService.Analyze(song, PerfectTake(song, start: 1.5), startSeconds: 1.5);

        Assert.Equal(100, result.Summary.Score);
        Assert.Equal(["Clean take! Try it 10 % faster."], result.Tips);
        Assert.Equal(song.Notes.Count, result.Played.Count);
    }

    [Fact]
    public void Played_notes_keep_intonation_from_the_transcriber()
    {
        var song = CMajor(1);
        var played = PerfectTake(song, tweak: (i, p) => i == 0 ? p with { CentsOff = -18, Confidence = 0.9 } : p);

        var result = CoachService.Analyze(song, played);

        Assert.Equal(-18, result.Played[0].CentsOff);
        Assert.Equal(0.9, result.Played[0].Confidence);
        Assert.Null(result.Played[1].CentsOff);
    }

    [Fact]
    public void Hum_mode_judges_the_melody_in_the_singers_key()
    {
        var song = CMajor(2);
        var lower = PerfectTake(song, tweak: (_, p) => p with { Pitch = p.Pitch - 3 });

        var hum = CoachService.Analyze(song, lower, mode: CoachMode.Hum);
        var strict = CoachService.Analyze(song, lower, mode: CoachMode.Strict);

        Assert.Equal(3, hum.KeyShift);
        Assert.Equal(100, hum.Summary.Score);
        Assert.StartsWith("You hummed 3 semitones below", hum.Tips[0]);
        Assert.Equal(0, strict.KeyShift);
        Assert.True(strict.Summary.Score < 50);
    }

    [Fact]
    public void Hum_mode_keeps_a_take_in_the_songs_key()
    {
        var song = CMajor(2);
        var result = CoachService.Analyze(song, PerfectTake(song), mode: CoachMode.Hum);

        Assert.Equal(0, result.KeyShift);
        Assert.DoesNotContain(result.Tips, t => t.Contains("semitone"));
    }

    [Theory]
    [InlineData(33.3, "about 33 cents sharp")]
    [InlineData(-40, "about 40 cents flat")]
    public void Mentions_a_take_sung_off_standard_pitch(double cents, string expected)
    {
        var tips = Tips.WithTuning(["Clean take! Try it 10 % faster."], cents);

        Assert.Equal(2, tips.Count);
        Assert.Contains(expected, tips[1]);
    }

    [Fact]
    public void Says_nothing_about_tuning_when_close_unknown_or_out_of_room()
    {
        Assert.Single(Tips.WithTuning(["a"], 12));
        Assert.Single(Tips.WithTuning(["a"], null));
        Assert.Equal(3, Tips.WithTuning(["a", "b", "c"], 45).Count);
    }

    [Fact]
    public void Silence_asks_to_check_the_microphone()
    {
        var result = CoachService.Analyze(CMajor(1), []);

        Assert.Contains("microphone", Assert.Single(result.Tips));
    }

    [Fact]
    public void Points_at_the_bar_with_the_most_mistakes()
    {
        var song = CMajor(3);
        var played = PerfectTake(song, tweak: (i, p) => i is 8 or 10 ? p with { Pitch = p.Pitch + 1 } : p);

        var result = CoachService.Analyze(song, played);

        Assert.StartsWith("Bar 3 has 2 wrong or missed notes", result.Tips[0]);
    }

    [Fact]
    public void Names_a_few_scattered_mistakes()
    {
        var song = CMajor(3);
        var played = PerfectTake(song, tweak: (i, p) => i switch
        {
            1 => p with { Pitch = p.Pitch + 1 },
            6 => null,
            _ => p,
        });

        var tips = CoachService.Analyze(song, played).Tips;

        Assert.Equal("Watch bar 1 (wrong note) and bar 2 (missed note).", tips[0]);
    }

    [Fact]
    public void Notices_a_late_player()
    {
        var song = CMajor(2);
        var played = PerfectTake(song, tweak: (_, p) => p with { Time = p.Time + 0.12 });

        var result = CoachService.Analyze(song, played);

        Assert.Contains(result.Tips, t => t.Contains("late"));
    }

    [Fact]
    public void A_single_pause_is_a_pause_not_a_slowdown_or_lateness()
    {
        var song = CMajor(6);
        var played = PerfectTake(song, tweak: (i, p) => i >= 12 ? p with { Time = p.Time + 0.6 } : p);

        var tips = CoachService.Analyze(song, played).Tips;

        Assert.Equal(["You hesitated going into bar 4. Practise that change slowly."], tips);
    }

    [Fact]
    public void Steady_rushing_is_reported_as_speeding_up()
    {
        var song = CMajor(6);
        var played = new List<PlayedNote>();
        double t = 0, beat = 0.5;
        foreach (var note in song.Notes)
        {
            played.Add(new PlayedNote(note.Pitch, t, beat * 0.9, 0.8));
            t += beat;
            beat *= 0.985;
        }

        var tips = CoachService.Analyze(song, played, mode: CoachMode.Jam).Tips;

        Assert.Contains(tips, t => t.StartsWith("You speed up around bar"));
    }

    [Fact]
    public void Rate_slows_the_expected_timing()
    {
        var song = CMajor(1);
        // Played at 50 %: every gap doubled.
        var played = PerfectTake(song).Select(p => p with { Time = p.Time * 2 }).ToList();

        Assert.True(CoachService.Analyze(song, played).Summary.Counts.Late > 0);
        Assert.Equal(0, CoachService.Analyze(song, played, rate: 0.5).Summary.Counts.Late);
    }

    [Fact]
    public void Never_more_than_three_tips()
    {
        var song = CMajor(4);
        var played = PerfectTake(song, tweak: (i, p) => p with
        {
            Pitch = i % 3 == 0 ? p.Pitch + 12 : p.Pitch,
            Time = p.Time + 0.15 + 0.02 * i,
            Duration = 0.05,
        });

        Assert.Equal(3, CoachService.Analyze(song, played).Tips.Count);
    }
}
