using System.Text.Json.Serialization;
using Hackstage.Api.Coach;
using Hackstage.Api.Songs;
using Microsoft.AspNetCore.Mvc;

namespace Hackstage.Api.Transcription;

public sealed record TranscribeResponse(
    IReadOnlyList<PlayedNote> Played, double DurationSeconds, Song? Song,
    [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)] double? TuningOffsetCents = null);

public static class TranscriptionEndpoints
{
    public const long MaxAudioBytes = 20 * 1024 * 1024;

    public static IEndpointRouteBuilder MapTranscriptionEndpoints(this IEndpointRouteBuilder app)
    {
        app.MapPost("/transcribe", async (
            IFormFile file,
            [FromForm] bool? save,
            [FromForm] string? title,
            [FromForm] double? bpm,
            ITranscriber transcriber,
            SongRepository repository,
            CancellationToken cancellationToken) =>
        {
            var tempo = bpm ?? 120;
            if (tempo is < 20 or > 400) return Problem("bpm", "BPM must be between 20 and 400.");

            var (transcription, error) = await TranscribeAsync(file, transcriber, cancellationToken);
            if (error is not null) return error;

            if (save == false)
                return Results.Ok(new TranscribeResponse(transcription!.Played, transcription.DurationSeconds, null, transcription.TuningOffsetCents));

            var input = ToSongInput(transcription!.Played, string.IsNullOrWhiteSpace(title) ? "Recording" : title, tempo);
            var (song, errors) = SongValidator.Validate(input, "pending");
            if (song is null) return Results.ValidationProblem(errors);

            var saved = repository.SaveNew(song);
            return Results.Created($"/songs/{saved.Id}",
                new TranscribeResponse(transcription.Played, transcription.DurationSeconds, SongRepository.Load(saved),
                    transcription.TuningOffsetCents));
        }).DisableAntiforgery();

        return app;
    }

    /// <summary>Shared by /transcribe and /coach/take: size check, call, and error mapping.</summary>
    internal static async Task<(Transcription? Result, IResult? Error)> TranscribeAsync(
        IFormFile file, ITranscriber transcriber, CancellationToken cancellationToken)
    {
        if (file.Length == 0) return (null, Problem("file", "The audio file is empty."));
        if (file.Length > MaxAudioBytes) return (null, Problem("file", "Audio files must be at most 20 MB."));

        try
        {
            await using var stream = file.OpenReadStream();
            return (await transcriber.TranscribeAsync(stream, file.FileName, cancellationToken), null);
        }
        catch (TranscriptionRejectedException e)
        {
            return (null, Problem("file", e.Message));
        }
        catch (TranscriberUnavailableException e)
        {
            return (null, Results.Problem(e.Message, statusCode: StatusCodes.Status503ServiceUnavailable));
        }
    }

    /// <summary>Seconds → beats at a fixed tempo, starting the song at its first note.</summary>
    public static SongInput ToSongInput(IReadOnlyList<PlayedNote> played, string title, double bpm)
    {
        var offset = played.Count > 0 ? played.Min(p => p.Time) : 0;
        var beatsPerSecond = bpm / 60;
        var notes = played
            .Select(p => new SongNote(
                p.Pitch,
                Math.Round((p.Time - offset) * beatsPerSecond, 4),
                Math.Max(1.0 / MidiSongConverter.TicksPerBeat, Math.Round(p.Duration * beatsPerSecond, 4)),
                Math.Clamp(p.Velocity, 0, 1)))
            .ToList();
        return new SongInput(title.Trim(), bpm, new TimeSignature(4, 4), null, notes);
    }

    internal static IResult Problem(string field, string message) =>
        Results.ValidationProblem(new Dictionary<string, string[]> { [field] = [message] });
}
