using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using Hackstage.Api.Songs;

namespace Hackstage.Api.Tests.Coach;

public sealed class CoachEndpointTests : IDisposable
{
    private readonly ApiFactory _factory = new();
    private readonly HttpClient _client;

    public CoachEndpointTests() => _client = _factory.CreateClient();

    public void Dispose() => _factory.Dispose();

    [Fact]
    public async Task Coaches_a_perfect_take_of_a_seed_song()
    {
        var song = (await _client.GetFromJsonAsync<Song>("/songs/ode-to-joy"))!;
        var secondsPerBeat = 60 / song.Bpm;
        var played = song.Notes.Select(n => new { pitch = n.Pitch, time = 2 + n.Start * secondsPerBeat, duration = n.Duration * secondsPerBeat * 0.9, velocity = 0.8 });

        var response = await _client.PostAsJsonAsync("/coach", new { songId = "ode-to-joy", played, startSeconds = 2, mode = "jam" });
        var json = await response.Content.ReadFromJsonAsync<JsonElement>();

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.Equal("jam", json.GetProperty("mode").GetString());
        Assert.Equal(100, json.GetProperty("summary").GetProperty("score").GetInt32());
        Assert.Equal("on-time", json.GetProperty("events")[0].GetProperty("timing").GetString());
    }

    [Fact]
    public async Task Hum_mode_reports_close_notes()
    {
        var song = (await _client.GetFromJsonAsync<Song>("/songs/c-major-scale"))!;
        var secondsPerBeat = 60 / song.Bpm;
        var played = song.Notes.Select((n, i) => new { pitch = n.Pitch - 12 + (i == 0 ? 1 : 0), time = n.Start * secondsPerBeat, duration = n.Duration * secondsPerBeat * 0.9, velocity = 0.8 });

        var response = await _client.PostAsJsonAsync("/coach", new { songId = "c-major-scale", played, mode = "hum" });
        var json = await response.Content.ReadFromJsonAsync<JsonElement>();

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.Equal("hum", json.GetProperty("mode").GetString());
        Assert.Equal("close", json.GetProperty("events")[0].GetProperty("pitch").GetString());
        Assert.Equal(1, json.GetProperty("summary").GetProperty("counts").GetProperty("close").GetInt32());
        var expected = Math.Round((song.Notes.Count - 0.5) / song.Notes.Count, 3); // the close note is half right
        Assert.Equal(expected, json.GetProperty("summary").GetProperty("noteAccuracy").GetDouble());
    }

    [Fact]
    public async Task Missed_events_omit_played_fields()
    {
        var response = await _client.PostAsJsonAsync("/coach", new { songId = "c-major-scale", played = Array.Empty<object>() });
        var first = (await response.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("events")[0];

        Assert.Equal("missed", first.GetProperty("type").GetString());
        Assert.False(first.TryGetProperty("played", out _));
    }

    [Fact]
    public async Task Unknown_song_is_not_found() =>
        Assert.Equal(HttpStatusCode.NotFound,
            (await _client.PostAsJsonAsync("/coach", new { songId = "nope", played = Array.Empty<object>() })).StatusCode);

    [Fact]
    public async Task Invalid_requests_get_field_errors()
    {
        var response = await _client.PostAsJsonAsync("/coach", new { rate = 5, latencyMs = -1 });
        var body = await response.Content.ReadAsStringAsync();

        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
        foreach (var field in new[] { "songId", "played", "rate", "latencyMs" }) Assert.Contains($"\"{field}\"", body);
    }
}
