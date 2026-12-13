using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using Hackstage.Api.Coach;

namespace Hackstage.Api.Tests.Lobby;

public sealed class LobbyEndpointTests : IDisposable
{
    private readonly ApiFactory _factory = new();
    private readonly HttpClient _client;

    public LobbyEndpointTests() => _client = _factory.CreateClient();

    public void Dispose() => _factory.Dispose();

    private async Task<string> CreateLobby()
    {
        var response = await _client.PostAsJsonAsync("/lobbies", new { songId = "twinkle-twinkle" });
        Assert.Equal(HttpStatusCode.Created, response.StatusCode);
        return (await response.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("code").GetString()!;
    }

    private async Task<string> Join(string code, string name)
    {
        var response = await _client.PostAsJsonAsync($"/lobbies/{code}/players", new { name });
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        return (await response.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("playerId").GetString()!;
    }

    /// <summary>Sends a take the fake transcriber hears as the song with <paramref name="wrong"/> notes a tone off.</summary>
    private async Task<JsonElement> SubmitTake(string code, string playerId, int wrong)
    {
        var song = (await _client.GetFromJsonAsync<Hackstage.Api.Songs.Song>("/songs/twinkle-twinkle"))!;
        var secondsPerBeat = 60 / song.Bpm;
        _factory.Transcriber.Notes = song.Notes
            .Select((n, i) => new PlayedNote(n.Pitch + (i < wrong ? 2 : 0), 1 + n.Start * secondsPerBeat, n.Duration * secondsPerBeat * 0.9, 0.8))
            .ToList();
        var form = new MultipartFormDataContent { { new ByteArrayContent(new byte[100]), "file", "take.wav" } };
        form.Add(new StringContent(playerId), "playerId");
        form.Add(new StringContent("1"), "startSeconds");
        var response = await _client.PostAsync($"/lobbies/{code}/takes", form);
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        return await response.Content.ReadFromJsonAsync<JsonElement>();
    }

    [Fact]
    public async Task Ranks_players_by_their_best_take()
    {
        var code = await CreateLobby();
        var ana = await Join(code, "Ana");
        var bob = await Join(code, "Bob");
        await Join(code, "Cleo");

        await SubmitTake(code, ana, wrong: 6);
        await SubmitTake(code, bob, wrong: 0);
        var last = await SubmitTake(code, ana, wrong: 10); // worse: Ana keeps her earlier best

        var players = last.GetProperty("lobby").GetProperty("players").EnumerateArray().ToList();
        Assert.Equal(["Bob", "Ana", "Cleo"], players.Select(p => p.GetProperty("name").GetString()));
        Assert.Equal(1, players[0].GetProperty("rank").GetInt32());
        Assert.Equal(2, players[1].GetProperty("takes").GetInt32());
        Assert.Equal(JsonValueKind.Null, players[2].GetProperty("best").ValueKind);
        Assert.Equal("hum", last.GetProperty("lobby").GetProperty("mode").GetString());
    }

    [Fact]
    public async Task Codes_are_case_insensitive()
    {
        var code = await CreateLobby();
        var response = await _client.GetAsync($"/lobbies/{code.ToLowerInvariant()}");
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
    }

    [Fact]
    public async Task Rejects_unknown_lobbies_songs_and_players_before_transcribing()
    {
        Assert.Equal(HttpStatusCode.NotFound, (await _client.GetAsync("/lobbies/ZZZZ")).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await _client.PostAsJsonAsync("/lobbies", new { songId = "nope" })).StatusCode);

        var code = await CreateLobby();
        var form = new MultipartFormDataContent { { new ByteArrayContent(new byte[100]), "file", "take.wav" } };
        form.Add(new StringContent("stranger"), "playerId");
        var response = await _client.PostAsync($"/lobbies/{code}/takes", form);

        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
        Assert.Equal(0, _factory.Transcriber.Calls);
    }

    [Fact]
    public async Task Rejects_empty_names()
    {
        var code = await CreateLobby();
        var response = await _client.PostAsJsonAsync($"/lobbies/{code}/players", new { name = "  " });
        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
    }
}
