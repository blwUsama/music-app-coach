using System.Text.Json.Serialization;

namespace Hackstage.Api.Coach;

// Response shape of POST /coach. See docs/coach-result.md.

public sealed record CoachResult(
    string SongId,
    CoachMode Mode,
    CoachSummary Summary,
    IReadOnlyList<CoachEvent> Events,
    IReadOnlyList<PlayedOnScore> Played,
    TempoReport Tempo,
    IReadOnlyList<string> Tips,
    // Semitones added to the played notes before judging (hum mode only; 0 = sung in the song's key).
    int KeyShift = 0);

public sealed record CoachSummary(int Score, double NoteAccuracy, double TimingAccuracy, VerdictCounts Counts);

public sealed record VerdictCounts(
    int Correct, int WrongPitch, int WrongOctave,
    int Missed, int Extra,
    int Early, int Late, int TooShort, int TooLong,
    int Close = 0);

public sealed record CoachEvent(
    string Type,
    [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)] int? Target = null,
    [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)] int? Played = null,
    [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)] string? Pitch = null,
    [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)] string? Timing = null,
    [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)] double? OffsetMs = null,
    [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)] string? Length = null);

/// <summary>A played note with latency removed and its estimated position in the score.</summary>
/// <summary>A played note placed on the score. CentsOff and Confidence come from the transcriber
/// (pyin engine) and are left out when it didn't measure them.</summary>
public sealed record PlayedOnScore(
    int Pitch, double Time, double Duration, double Velocity, double Beat,
    [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)] double? CentsOff = null,
    [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)] double? Confidence = null);

public sealed record TempoReport(
    IReadOnlyList<TempoPoint> Points,
    IReadOnlyList<BarTempo> Bars,
    double Steadiness,
    IReadOnlyList<DriftPoint> Drift,
    IReadOnlyList<TempoDip> Dips);

public sealed record TempoPoint(double Beat, double Bpm, double TargetBpm);

public sealed record BarTempo(int Bar, double Beat, double Bpm, double TargetBpm);

public sealed record DriftPoint(double Beat, double BpmPerBar);

public sealed record TempoDip(double Beat, double Bpm, double TargetBpm, string Cause);

/// <summary>String values used in the JSON, in one place.</summary>
public static class Verdict
{
    public const string Match = "match", Missed = "missed", Extra = "extra";
    public const string Correct = "correct", Wrong = "wrong", Octave = "octave", Close = "close";
    public const string OnTime = "on-time", Early = "early", Late = "late";
    public const string Ok = "ok", Short = "short", Long = "long";
    public const string MissedNote = "missed-note", Hesitation = "hesitation";
}
