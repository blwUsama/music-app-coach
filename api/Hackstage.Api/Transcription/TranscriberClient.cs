using System.Net;
using System.Net.Http.Headers;
using System.Text.Json;
using Hackstage.Api.Coach;

namespace Hackstage.Api.Transcription;

/// <param name="TuningOffsetCents">The whole take's constant offset from the semitone grid, when the
/// transcriber measures it (pyin engine); null otherwise.</param>
public sealed record Transcription(IReadOnlyList<PlayedNote> Played, double DurationSeconds, double? TuningOffsetCents = null);

/// <summary>The transcriber rejected the audio (bad format, too long…). Message is safe to show.</summary>
public sealed class TranscriptionRejectedException(string message) : Exception(message);

/// <summary>The transcriber isn't running or didn't answer.</summary>
public sealed class TranscriberUnavailableException(string message, Exception? inner = null) : Exception(message, inner);

public interface ITranscriber
{
    Task<Transcription> TranscribeAsync(Stream audio, string fileName, CancellationToken cancellationToken);
}

public sealed class TranscriberOptions
{
    public string Url { get; set; } = "http://127.0.0.1:5090";
    public int TimeoutSeconds { get; set; } = 60;
}

/// <summary>Calls the Python sidecar (transcriber/app.py).</summary>
public sealed class TranscriberClient(HttpClient http) : ITranscriber
{
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);

    public async Task<Transcription> TranscribeAsync(Stream audio, string fileName, CancellationToken cancellationToken)
    {
        using var form = new MultipartFormDataContent();
        var file = new StreamContent(audio);
        file.Headers.ContentType = new MediaTypeHeaderValue("application/octet-stream");
        form.Add(file, "file", Path.GetFileName(fileName));

        HttpResponseMessage response;
        try
        {
            response = await http.PostAsync("/transcribe", form, cancellationToken);
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException && !cancellationToken.IsCancellationRequested)
        {
            throw new TranscriberUnavailableException("The transcriber isn't running or didn't answer in time.", e);
        }

        using (response)
        {
            if (response.StatusCode == HttpStatusCode.BadRequest)
            {
                var problem = await response.Content.ReadFromJsonAsync<JsonElement>(Json, cancellationToken);
                var detail = problem.TryGetProperty("detail", out var d) ? d.GetString() : null;
                throw new TranscriptionRejectedException(detail ?? "The audio couldn't be transcribed.");
            }
            if (!response.IsSuccessStatusCode)
                throw new TranscriberUnavailableException($"The transcriber failed ({(int)response.StatusCode}).");

            return await response.Content.ReadFromJsonAsync<Transcription>(Json, cancellationToken)
                ?? throw new TranscriberUnavailableException("The transcriber returned an empty response.");
        }
    }
}
