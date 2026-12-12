namespace Hackstage.Api.Songs;

/// <summary>JSON song shape. See docs/note-format.md. All positions are in beats (quarter notes).</summary>
public sealed record Song(
    string Id,
    string Title,
    double Bpm,
    TimeSignature TimeSignature,
    IReadOnlyList<TempoChange> TempoChanges,
    IReadOnlyList<SongNote> Notes);

public sealed record TimeSignature(int Numerator, int Denominator);

public sealed record TempoChange(double Beat, double Bpm);

public sealed record SongNote(int Pitch, double Start, double Duration, double Velocity);
