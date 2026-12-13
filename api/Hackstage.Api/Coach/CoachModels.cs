using System.Text.Json.Serialization;

namespace Hackstage.Api.Coach;

/// <summary>A note heard in a recording. Times in seconds from the start of the recording.</summary>
/// <param name="CentsOff">How far the note sat from <paramref name="Pitch"/>, after the take's tuning offset
/// (−30 = 30 cents flat). Only the transcriber's pyin engine measures it; null otherwise.</param>
/// <param name="Confidence">0–1: how sure the transcriber is the note is real and steady. Null when not measured.</param>
public sealed record PlayedNote(
    int Pitch, double Time, double Duration, double Velocity,
    [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)] double? CentsOff = null,
    [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)] double? Confidence = null);

[JsonConverter(typeof(JsonStringEnumConverter<CoachMode>))]
public enum CoachMode
{
    [JsonStringEnumMemberName("strict")] Strict,
    [JsonStringEnumMemberName("jam")] Jam,
    /// <summary>Jam, and a note a semitone off is "close" (half credit), not wrong. Hummed pitch wobbles.</summary>
    [JsonStringEnumMemberName("hum")] Hum,
}

/// <summary>Cost weights and tolerances. Modes are just presets of these.</summary>
public sealed record CoachWeights(
    double OctaveCost,
    double WrongPitchCost,
    double GapCost,
    double TimeWeight,
    double TimeScaleSeconds,
    double ToleranceMs,
    int CloseSemitones = 0,
    double CloseCost = 1.0)
{
    /// <summary>Wrong octave costs; timing is checked against the steady beat.</summary>
    public static readonly CoachWeights Strict = new(0.6, 1.0, 0.9, 0.3, 1.0, 70);

    /// <summary>Octaves almost free; timing loosely weighted and checked note-to-note (rubato).</summary>
    public static readonly CoachWeights Jam = new(0.05, 1.0, 0.9, 0.1, 2.0, 140);

    /// <summary>Jam, plus notes a semitone off (in any octave) align cheaply and are judged "close".</summary>
    public static readonly CoachWeights Hum = Jam with { CloseSemitones = 1, CloseCost = 0.2 };

    public static CoachWeights For(CoachMode mode) => mode switch
    {
        CoachMode.Jam => Jam,
        CoachMode.Hum => Hum,
        _ => Strict,
    };
}

public enum StepType { Match, Missed, Extra }

/// <summary>One step of the alignment path. Indexes into the target and played lists.</summary>
public readonly record struct AlignStep(StepType Type, int Target, int Played);
