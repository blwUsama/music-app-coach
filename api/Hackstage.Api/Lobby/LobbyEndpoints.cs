using Hackstage.Api.Coach;
using Hackstage.Api.Songs;
using Hackstage.Api.Transcription;
using Microsoft.AspNetCore.Mvc;

namespace Hackstage.Api.Lobby;

public sealed record CreateLobbyRequest(string? SongId, CoachMode? Mode);

public sealed record JoinLobbyRequest(string? Name);

/// <summary>A take's coach result plus where it leaves the player in the lobby.</summary>
public sealed record LobbyTakeResult(CoachResult Result, LobbyView Lobby);

public static class LobbyEndpoints
{
    public static IEndpointRouteBuilder MapLobbyEndpoints(this IEndpointRouteBuilder app)
    {
        app.MapPost("/lobbies", (CreateLobbyRequest request, SongRepository repository, LobbyStore store) =>
        {
            if (string.IsNullOrWhiteSpace(request.SongId))
                return Results.ValidationProblem(new Dictionary<string, string[]> { ["songId"] = ["songId is required."] });
            if (repository.Load(request.SongId) is null) return Results.NotFound();
            // A hum-off defaults to hum mode: everyone may hum in their own key.
            var lobby = store.Create(request.SongId, request.Mode ?? CoachMode.Hum);
            return Results.Created($"/lobbies/{lobby.Code}", lobby);
        });

        app.MapGet("/lobbies/{code}", (string code, LobbyStore store) =>
            store.Get(code) is { } lobby ? Results.Ok(lobby) : Results.NotFound());

        app.MapPost("/lobbies/{code}/players", (string code, JoinLobbyRequest request, LobbyStore store) =>
        {
            var name = request.Name?.Trim() ?? "";
            if (name.Length is 0 or > LobbyStore.MaxNameLength)
                return Results.ValidationProblem(new Dictionary<string, string[]>
                    { ["name"] = [$"name must be 1–{LobbyStore.MaxNameLength} characters."] });
            var (playerId, error) = store.Join(code, name);
            if (error is not null) return Results.Conflict(new { error });
            return playerId is null ? Results.NotFound() : Results.Ok(new { playerId, name, lobby = store.Get(code) });
        });

        app.MapPost("/lobbies/{code}/takes", async (
            string code,
            IFormFile file,
            [FromForm] string? playerId,
            [FromForm] double? startSeconds,
            [FromForm] double? rate,
            [FromForm] double? latencyMs,
            ITranscriber transcriber,
            SongRepository repository,
            LobbyStore store,
            CancellationToken cancellationToken) =>
        {
            if (store.Settings(code) is not { } settings) return Results.NotFound();
            // Check the player before spending time on transcription.
            if (string.IsNullOrWhiteSpace(playerId) || !store.HasPlayer(code, playerId))
                return Results.ValidationProblem(new Dictionary<string, string[]> { ["playerId"] = ["Join the lobby first."] });

            var request = new CoachRequest(settings.SongId, null, startSeconds, rate, settings.Mode, latencyMs);
            var errors = CoachEndpoints.Validate(request, requirePlayed: false);
            if (errors.Count > 0) return Results.ValidationProblem(errors);
            var song = repository.Load(settings.SongId);
            if (song is null) return Results.NotFound();

            var (transcription, error) = await TranscriptionEndpoints.TranscribeAsync(file, transcriber, cancellationToken);
            if (error is not null) return error;

            var result = CoachEndpoints.Run(song, transcription!.Played, request);
            result = result with { Tips = Tips.WithTuning(result.Tips, transcription.TuningOffsetCents) };
            store.Submit(code, playerId, result.Summary.Score);
            return Results.Ok(new LobbyTakeResult(result, store.Get(code)!));
        }).DisableAntiforgery();

        return app;
    }
}
