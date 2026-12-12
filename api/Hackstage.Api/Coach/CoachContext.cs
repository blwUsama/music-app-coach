using Hackstage.Api.Songs;

namespace Hackstage.Api.Coach;

/// <summary>Inputs to one coaching run, with the expected timings precomputed.</summary>
public sealed class CoachContext
{
    public CoachContext(Song song, IReadOnlyList<PlayedNote> played, double startSeconds, double rate, CoachMode mode, double latencyMs)
    {
        Song = song;
        StartSeconds = startSeconds;
        Rate = rate;
        Mode = mode;
        Weights = CoachWeights.For(mode);
        // Latency makes every note arrive late by the same amount: take it off once, here.
        Played = played
            .Select(p => p with { Time = p.Time - latencyMs / 1000 })
            .OrderBy(p => p.Time)
            .ToList();
        ExpectedSeconds = song.Notes.Select(n => ScoreToRecording(n.Start)).ToArray();
        BarBeats = song.TimeSignature.Numerator * 4.0 / song.TimeSignature.Denominator;
    }

    public Song Song { get; }
    public IReadOnlyList<PlayedNote> Played { get; }
    public double StartSeconds { get; }
    public double Rate { get; }
    public CoachMode Mode { get; }
    public CoachWeights Weights { get; }

    /// <summary>When each score note should sound, in recording seconds.</summary>
    public double[] ExpectedSeconds { get; }

    /// <summary>Length of a bar in beats (quarter notes): 4 in 4/4, 3 in 3/4, 3 in 6/8.</summary>
    public double BarBeats { get; }

    public double ScoreToRecording(double beat) => StartSeconds + TempoMath.BeatToSeconds(beat, Song.TempoChanges, Rate);

    public double RecordingToScore(double seconds) => TempoMath.SecondsToBeat(seconds - StartSeconds, Song.TempoChanges, Rate);

    public double ExpectedDurationSeconds(int target)
    {
        var note = Song.Notes[target];
        return ScoreToRecording(note.Start + note.Duration) - ScoreToRecording(note.Start);
    }

    /// <summary>1-based bar number of a beat.</summary>
    public int BarOf(double beat) => (int)Math.Floor(beat / BarBeats + 1e-9) + 1;
}
