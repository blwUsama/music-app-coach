using Hackstage.Api.Coach;
using static Hackstage.Api.Coach.Aligner;

namespace Hackstage.Api.Tests.Coach;

public class AlignerTests
{
    /// <summary>Targets one per second; played notes on time unless times are given.</summary>
    private static List<AlignStep> Run(int[] target, int[] played, double[]? playedTimes = null, CoachWeights? w = null) =>
        Align(
            target.Select((p, i) => new Target(p, i)).ToList(),
            played.Select((p, i) => new Played(p, playedTimes?[i] ?? i)).ToList(),
            w ?? CoachWeights.Strict);

    private static string Describe(List<AlignStep> path) => string.Join(" ", path.Select(s => s.Type switch
    {
        StepType.Match => $"M{s.Target}:{s.Played}",
        StepType.Missed => $"-{s.Target}",
        _ => $"+{s.Played}",
    }));

    [Fact]
    public void Perfect_take_is_all_matches() =>
        Assert.Equal("M0:0 M1:1 M2:2", Describe(Run([60, 62, 64], [60, 62, 64])));

    [Fact]
    public void Wrong_note_is_a_match_with_wrong_pitch_not_a_gap() =>
        Assert.Equal("M0:0 M1:1 M2:2", Describe(Run([60, 62, 64], [60, 63, 64])));

    [Fact]
    public void Skipped_note_is_missed_and_the_rest_still_line_up() =>
        Assert.Equal("M0:0 -1 M2:1 M3:2", Describe(Run([60, 62, 64, 65], [60, 64, 65], [0, 2, 3])));

    [Fact]
    public void Inserted_note_is_extra() =>
        Assert.Equal("M0:0 +1 M1:2 M2:3", Describe(Run([60, 62, 64], [60, 61, 62, 64], [0, 0.5, 1, 2])));

    [Fact]
    public void Timing_decides_which_repeated_note_was_skipped()
    {
        // Score E E F; player hits the second E (t=1) and F.
        var path = Run([64, 64, 65], [64, 65], [1, 2]);

        Assert.Equal("-0 M1:0 M2:1", Describe(path));
    }

    [Fact]
    public void Octave_is_cheap_in_jam_and_costly_in_strict()
    {
        Assert.Equal(0.6, PitchCost(60, 72, CoachWeights.Strict));
        Assert.Equal(0.05, PitchCost(60, 48, CoachWeights.Jam));
        Assert.Equal(1.0, PitchCost(60, 61, CoachWeights.Jam));
    }

    [Fact]
    public void A_semitone_off_is_cheap_only_in_hum()
    {
        Assert.Equal(0.2, PitchCost(60, 61, CoachWeights.Hum));
        Assert.Equal(0.2, PitchCost(60, 47, CoachWeights.Hum)); // B2 for C4: a semitone off, other octave
        Assert.Equal(1.0, PitchCost(60, 62, CoachWeights.Hum));
        Assert.Equal(1.0, PitchCost(60, 61, CoachWeights.Strict));
    }

    [Fact]
    public void Empty_inputs()
    {
        Assert.Equal("-0 -1", Describe(Run([60, 62], [])));
        Assert.Equal("+0", Describe(Run([], [60])));
        Assert.Empty(Run([], []));
    }

    [Fact]
    public void Slow_but_correct_take_still_matches_everything()
    {
        // Played at roughly half speed: timing cost saturates but never beats a pitch match.
        var path = Run([60, 62, 64, 65, 67], [60, 62, 64, 65, 67], [0, 2, 4, 6, 8]);

        Assert.All(path, s => Assert.Equal(StepType.Match, s.Type));
    }
}
