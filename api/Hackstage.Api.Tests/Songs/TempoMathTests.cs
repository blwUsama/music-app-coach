using Hackstage.Api.Songs;

namespace Hackstage.Api.Tests.Songs;

// Mirrors web/src/audio/tempo.test.ts so both sides agree.
public class TempoMathTests
{
    private static readonly TempoChange[] Steady = [new(0, 120)];
    private static readonly TempoChange[] Ritardando = [new(0, 120), new(9, 100), new(12, 80)];

    [Fact]
    public void Single_tempo() => Assert.Equal(2, TempoMath.BeatToSeconds(4, Steady));

    [Theory]
    [InlineData(9, 4.5)]
    [InlineData(12, 6.3)]
    [InlineData(14, 7.8)]
    public void Accumulates_across_tempo_changes(double beat, double seconds) =>
        Assert.Equal(seconds, TempoMath.BeatToSeconds(beat, Ritardando), 9);

    [Fact]
    public void Scales_with_rate() => Assert.Equal(4, TempoMath.BeatToSeconds(4, Steady, 0.5));

    [Fact]
    public void Defaults_to_120_bpm() => Assert.Equal(1, TempoMath.BeatToSeconds(2, []));

    [Theory]
    [InlineData(0)]
    [InlineData(3.25)]
    [InlineData(10.5)]
    [InlineData(17)]
    public void SecondsToBeat_inverts_BeatToSeconds(double beat) =>
        Assert.Equal(beat, TempoMath.SecondsToBeat(TempoMath.BeatToSeconds(beat, Ritardando, 0.8), Ritardando, 0.8), 9);

    [Fact]
    public void BpmAt_returns_the_tempo_in_effect()
    {
        Assert.Equal(120, TempoMath.BpmAt(0, Ritardando));
        Assert.Equal(100, TempoMath.BpmAt(9, Ritardando));
        Assert.Equal(80, TempoMath.BpmAt(20, Ritardando));
    }
}
