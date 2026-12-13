using Hackstage.Api.Songs;
using Hackstage.Api.Transcription;
using Microsoft.AspNetCore.Mvc;

namespace Hackstage.Api.Coach;

/// <summary>Body of POST /coach. See docs/note-format.md.</summary>
public sealed record CoachRequest(
    string? SongId,
    IReadOnlyList<PlayedNote>? Played,
    double? StartSeconds,
    double? Rate,
    CoachMode? Mode,
    double? LatencyMs);

public static class CoachEndpoints
{
    public const int MaxPlayedNotes = 5000;

    public static IEndpointRouteBuilder MapCoachEndpoints(this IEndpointRouteBuilder app)
    {
        app.MapPost("/coach", (CoachRequest request, SongRepository repository) =>
        {
            var errors = Validate(request);
            if (errors.Count > 0) return Results.ValidationProblem(errors);

            var song = repository.Load(request.SongId!);
            if (song is null) return Results.NotFound();

            return Results.Ok(Run(song, request.Played!, request));
        });

        app.MapPost("/coach/take", async (
            IFormFile file,
            [FromForm] string? songId,
            [FromForm] double? startSeconds,
            [FromForm] double? rate,
            [FromForm] string? mode,
            [FromForm] double? latencyMs,
            ITranscriber transcriber,
            SongRepository repository,
            CancellationToken cancellationToken) =>
        {
            CoachMode? parsedMode = mode?.Trim().ToLowerInvariant() switch
            {
                null or "" or "strict" => CoachMode.Strict,
                "jam" => CoachMode.Jam,
                "hum" => CoachMode.Hum,
                _ => null,
            };
            var request = new CoachRequest(songId, null, startSeconds, rate, parsedMode ?? CoachMode.Strict, latencyMs);
            var errors = Validate(request, requirePlayed: false);
            if (parsedMode is null) errors["mode"] = ["mode must be \"strict\", \"jam\" or \"hum\"."];
            if (errors.Count > 0) return Results.ValidationProblem(errors);

            // Check the song before spending time on transcription.
            var song = repository.Load(songId!);
            if (song is null) return Results.NotFound();

            var (transcription, error) = await TranscriptionEndpoints.TranscribeAsync(file, transcriber, cancellationToken);
            if (error is not null) return error;

            var result = Run(song, transcription!.Played, request);
            return Results.Ok(result with { Tips = Tips.WithTuning(result.Tips, transcription.TuningOffsetCents) });
        }).DisableAntiforgery();

        return app;
    }

    internal static CoachResult Run(Song song, IReadOnlyList<PlayedNote> played, CoachRequest options) =>
        CoachService.Analyze(song, played,
            options.StartSeconds ?? 0, options.Rate ?? 1, options.Mode ?? CoachMode.Strict, options.LatencyMs ?? 0);

    /// <summary>Checks everything except the played notes when <paramref name="requirePlayed"/> is false (audio takes).</summary>
    internal static Dictionary<string, string[]> Validate(CoachRequest request, bool requirePlayed = true)
    {
        var errors = new Dictionary<string, string[]>();
        if (string.IsNullOrWhiteSpace(request.SongId)) errors["songId"] = ["songId is required."];
        if (requirePlayed)
        {
            if (request.Played is null) errors["played"] = ["played is required (it may be empty)."];
            else if (request.Played.Count > MaxPlayedNotes) errors["played"] = [$"At most {MaxPlayedNotes} played notes."];
            else if (request.Played.Any(p => p is null || p.Pitch is < 0 or > 127 || p.Time < 0 || p.Duration < 0 || !double.IsFinite(p.Time + p.Duration)))
                errors["played"] = ["Each played note needs pitch 0–127, time ≥ 0 and duration ≥ 0."];
        }
        if (request.Rate is { } rate && rate is < 0.25 or > 2) errors["rate"] = ["rate must be 0.25–2."];
        if (request.StartSeconds is { } start && (start < 0 || !double.IsFinite(start))) errors["startSeconds"] = ["startSeconds must be ≥ 0."];
        if (request.LatencyMs is { } latency && latency is < 0 or > 1000) errors["latencyMs"] = ["latencyMs must be 0–1000."];
        return errors;
    }
}
