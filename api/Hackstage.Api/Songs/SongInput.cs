namespace Hackstage.Api.Songs;

/// <summary>Request body for saving a song. Everything is nullable so missing fields become validation errors, not crashes.</summary>
public sealed record SongInput(
    string? Title,
    double? Bpm,
    TimeSignature? TimeSignature,
    IReadOnlyList<TempoChange>? TempoChanges,
    IReadOnlyList<SongNote>? Notes);

/// <summary>Validates a <see cref="SongInput"/> against the rules in docs/note-format.md.</summary>
public static class SongValidator
{
    public const int MaxNotes = 10_000;
    public const int MaxTitleLength = 100;
    private static readonly int[] Denominators = [1, 2, 4, 8, 16, 32];

    /// <returns>The normalized song (with the given id), or the errors keyed by field.</returns>
    public static (Song? Song, Dictionary<string, string[]> Errors) Validate(SongInput input, string id)
    {
        var errors = new Dictionary<string, List<string>>();
        void Error(string field, string message)
        {
            if (!errors.TryGetValue(field, out var list)) errors[field] = list = [];
            list.Add(message);
        }

        var title = input.Title?.Trim() ?? "";
        if (title.Length is 0 or > MaxTitleLength) Error("title", $"Title must be 1–{MaxTitleLength} characters.");

        if (input.Bpm is not { } bpm || !ValidBpm(bpm)) Error("bpm", "BPM must be between 20 and 400.");

        var signature = input.TimeSignature;
        if (signature is null) Error("timeSignature", "Time signature is required.");
        else
        {
            if (signature.Numerator is < 1 or > 32) Error("timeSignature.numerator", "Numerator must be 1–32.");
            if (!Denominators.Contains(signature.Denominator)) Error("timeSignature.denominator", "Denominator must be 1, 2, 4, 8, 16 or 32.");
        }

        var tempoChanges = input.TempoChanges is { Count: > 0 } given
            ? given
            : input.Bpm is { } b ? [new TempoChange(0, b)] : [];
        for (var i = 0; i < tempoChanges.Count; i++)
        {
            var change = tempoChanges[i];
            if (!ValidBpm(change.Bpm)) Error($"tempoChanges[{i}].bpm", "BPM must be between 20 and 400.");
            if (i == 0 && change.Beat != 0) Error("tempoChanges[0].beat", "The first tempo change must be at beat 0.");
            if (i > 0 && change.Beat <= tempoChanges[i - 1].Beat) Error($"tempoChanges[{i}].beat", "Tempo changes must be sorted by beat, one per beat.");
        }

        var notes = input.Notes ?? [];
        if (notes.Count > MaxNotes) Error("notes", $"At most {MaxNotes} notes.");
        for (var i = 0; i < notes.Count && errors.Count < 50; i++)
        {
            var note = notes[i];
            if (note is null) { Error($"notes[{i}]", "Note is null."); continue; }
            if (note.Pitch is < 0 or > 127) Error($"notes[{i}].pitch", "Pitch must be 0–127.");
            if (note.Start < 0 || !double.IsFinite(note.Start)) Error($"notes[{i}].start", "Start must be ≥ 0.");
            if (note.Duration <= 0 || !double.IsFinite(note.Duration)) Error($"notes[{i}].duration", "Duration must be > 0.");
            if (note.Velocity is < 0 or > 1 || double.IsNaN(note.Velocity)) Error($"notes[{i}].velocity", "Velocity must be 0–1.");
        }

        if (errors.Count > 0)
            return (null, errors.ToDictionary(e => e.Key, e => e.Value.ToArray()));

        var song = new Song(
            id, title, tempoChanges[0].Bpm, signature!, tempoChanges,
            notes.OrderBy(n => n.Start).ThenBy(n => n.Pitch).ToList());
        return (song, []);
    }

    private static bool ValidBpm(double bpm) => bpm is >= 20 and <= 400;
}
