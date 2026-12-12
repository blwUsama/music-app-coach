namespace Hackstage.Api.Songs;

/// <summary>
/// Beat ↔ seconds over a tempo map. Same maths as web/src/audio/tempo.ts.
/// <paramref name="rate"/> scales speed: 0.5 = half speed.
/// </summary>
public static class TempoMath
{
    private readonly record struct Segment(double Beat, double Seconds, double SecondsPerBeat);

    private static List<Segment> Segments(IReadOnlyList<TempoChange> tempoChanges, double rate)
    {
        IReadOnlyList<TempoChange> changes = tempoChanges.Count > 0 ? tempoChanges : [new TempoChange(0, 120)];
        var result = new List<Segment>(changes.Count);
        double seconds = 0;
        for (var i = 0; i < changes.Count; i++)
        {
            if (i > 0) seconds += (changes[i].Beat - changes[i - 1].Beat) * result[i - 1].SecondsPerBeat;
            result.Add(new Segment(changes[i].Beat, seconds, 60 / (changes[i].Bpm * rate)));
        }
        return result;
    }

    public static double BeatToSeconds(double beat, IReadOnlyList<TempoChange> tempoChanges, double rate = 1)
    {
        var segments = Segments(tempoChanges, rate);
        var segment = segments[0];
        foreach (var s in segments) if (s.Beat <= beat) segment = s;
        return segment.Seconds + (beat - segment.Beat) * segment.SecondsPerBeat;
    }

    public static double SecondsToBeat(double seconds, IReadOnlyList<TempoChange> tempoChanges, double rate = 1)
    {
        var segments = Segments(tempoChanges, rate);
        var segment = segments[0];
        foreach (var s in segments) if (s.Seconds <= seconds) segment = s;
        return segment.Beat + (seconds - segment.Seconds) / segment.SecondsPerBeat;
    }

    /// <summary>Written tempo in effect at a beat (rate not applied).</summary>
    public static double BpmAt(double beat, IReadOnlyList<TempoChange> tempoChanges)
    {
        var bpm = tempoChanges.Count > 0 ? tempoChanges[0].Bpm : 120;
        foreach (var change in tempoChanges) if (change.Beat <= beat) bpm = change.Bpm;
        return bpm;
    }
}
