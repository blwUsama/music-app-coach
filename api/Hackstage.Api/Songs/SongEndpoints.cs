using Melanchall.DryWetMidi.Core;
using Microsoft.AspNetCore.Mvc;

namespace Hackstage.Api.Songs;

public sealed record SongSummary(string Id, string Title);

public static class SongEndpoints
{
    public static IEndpointRouteBuilder MapSongEndpoints(this IEndpointRouteBuilder app)
    {
        var songs = app.MapGroup("/songs");

        songs.MapGet("/", (SongRepository repository) =>
            repository.List().Select(s => new SongSummary(s.Id, ReadTitle(s))));

        songs.MapGet("/{id}", (string id, SongRepository repository) =>
        {
            var file = repository.Find(id);
            if (file is null) return Results.NotFound();

            return Results.Ok(Load(file));
        });

        songs.MapPost("/", (SongInput input, SongRepository repository) =>
        {
            var (song, errors) = SongValidator.Validate(input, id: "pending");
            if (song is null) return Results.ValidationProblem(errors);

            var saved = repository.SaveNew(song);
            return Results.Created($"/songs/{saved.Id}", Load(saved));
        });

        songs.MapPut("/{id}", (string id, SongInput input, SongRepository repository) =>
        {
            if (!SongRepository.IsValidId(id))
                return Results.ValidationProblem(new Dictionary<string, string[]>
                {
                    ["id"] = ["Ids use lowercase letters, digits and single hyphens."],
                });

            var (song, errors) = SongValidator.Validate(input, id);
            if (song is null) return Results.ValidationProblem(errors);

            return Results.Ok(Load(repository.Save(song)));
        });

        songs.MapDelete("/{id}", (string id, SongRepository repository) => repository.Delete(id) switch
        {
            DeleteResult.Deleted => Results.NoContent(),
            // The edited copy is gone and the original is back: return it so the client can show it.
            DeleteResult.RestoredSeed => Results.Ok(Load(repository.Find(id)!)),
            DeleteResult.SeedReadOnly => Results.Problem(
                "Built-in songs can't be deleted. Edits you save over one can.",
                statusCode: StatusCodes.Status409Conflict),
            _ => Results.NotFound(),
        });

        songs.MapPost("/upload", async (IFormFile file, [FromForm] string? title, SongRepository repository) =>
        {
            if (file.Length > MaxUploadBytes)
                return Problem("file", "MIDI files must be at most 2 MB.");

            MidiFile midi;
            try
            {
                await using var stream = new MemoryStream();
                await file.CopyToAsync(stream);
                stream.Position = 0;
                midi = MidiIo.Read(stream);
            }
            catch (Exception)
            {
                return Problem("file", "That file isn't a valid MIDI file.");
            }

            Song parsed;
            try
            {
                parsed = MidiSongConverter.FromMidi(midi, "pending", Path.GetFileNameWithoutExtension(file.FileName));
            }
            catch (NotSupportedException e)
            {
                return Problem("file", e.Message);
            }

            // Re-validate as if it were JSON, so uploads obey the same limits.
            var input = new SongInput(
                string.IsNullOrWhiteSpace(title) ? parsed.Title : title,
                parsed.Bpm, parsed.TimeSignature, parsed.TempoChanges, parsed.Notes);
            var (song, errors) = SongValidator.Validate(input, "pending");
            if (song is null) return Results.ValidationProblem(errors);

            var saved = repository.SaveNew(song);
            return Results.Created($"/songs/{saved.Id}", Load(saved));
        }).DisableAntiforgery();

        songs.MapGet("/{id}/midi", (string id, SongRepository repository) =>
        {
            var file = repository.Find(id);
            return file is null
                ? Results.NotFound()
                : Results.File(file.Path, "audio/midi", file.Id + ".mid");
        });

        return app;
    }

    private const long MaxUploadBytes = 2 * 1024 * 1024;

    private static IResult Problem(string field, string message) =>
        Results.ValidationProblem(new Dictionary<string, string[]> { [field] = [message] });

    private static Song Load(SongFile file) => SongRepository.Load(file);

    /// <summary>Track name from the MIDI file; falls back to the id. Seed files are tiny, so parsing per request is fine.</summary>
    private static string ReadTitle(SongFile file)
    {
        try
        {
            return MidiSongConverter.ReadTitle(MidiIo.Read(file.Path)) ?? SongRepository.TitleFromId(file.Id);
        }
        catch (Exception) // any parse failure: fall back rather than break the list
        {
            return SongRepository.TitleFromId(file.Id);
        }
    }
}
