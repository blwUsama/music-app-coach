using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using Hackstage.Api.Coach;
using Hackstage.Api.Transcription;

namespace Hackstage.Api.Tests.Transcription;

public sealed class TranscriptionEndpointTests : IDisposable
{
    private readonly ApiFactory _factory = new();
    private readonly HttpClient _client;

    public TranscriptionEndpointTests() => _client = _factory.CreateClient();

    public void Dispose() => _factory.Dispose();

    private static MultipartFormDataContent Form(params (string Name, string Value)[] fields)
    {
        var form = new MultipartFormDataContent { { new ByteArrayContent(new byte[100]), "file", "take.wav" } };
        foreach (var (name, value) in fields) form.Add(new StringContent(value), name);
        return form;
    }

    [Fact]
    public async Task Transcribes_and_saves_a_song_starting_at_the_first_note()
    {
        _factory.Transcriber.Notes = [new PlayedNote(60, 1.0, 0.5, 0.8), new PlayedNote(64, 1.5, 0.5, 0.8)];

        var response = await _client.PostAsync("/transcribe", Form(("title", "Humming"), ("bpm", "120")));
        var json = await response.Content.ReadFromJsonAsync<JsonElement>();

        Assert.Equal(HttpStatusCode.Created, response.StatusCode);
        Assert.Equal(1.0, json.GetProperty("played")[0].GetProperty("time").GetDouble());
        var song = json.GetProperty("song");
        Assert.Equal("humming", song.GetProperty("id").GetString());
        Assert.Equal(0, song.GetProperty("notes")[0].GetProperty("start").GetDouble());
        Assert.Equal(1, song.GetProperty("notes")[1].GetProperty("start").GetDouble()); // 0.5 s at 120 BPM
    }

    [Fact]
    public async Task Cents_confidence_and_tuning_offset_pass_through_when_measured()
    {
        _factory.Transcriber.Notes = [new PlayedNote(60, 0, 0.5, 0.8, CentsOff: -12.5, Confidence: 0.9),
                                      new PlayedNote(62, 0.5, 0.5, 0.8)];
        _factory.Transcriber.TuningOffsetCents = -30;

        var response = await _client.PostAsync("/transcribe", Form(("save", "false")));
        var json = await response.Content.ReadFromJsonAsync<JsonElement>();

        var played = json.GetProperty("played");
        Assert.Equal(-12.5, played[0].GetProperty("centsOff").GetDouble());
        Assert.Equal(0.9, played[0].GetProperty("confidence").GetDouble());
        Assert.False(played[1].TryGetProperty("centsOff", out _)); // not measured: left out, not null
        Assert.Equal(-30, json.GetProperty("tuningOffsetCents").GetDouble());
    }

    [Fact]
    public async Task Tuning_offset_is_left_out_when_not_measured()
    {
        _factory.Transcriber.Notes = [new PlayedNote(60, 0, 0.5, 0.8)];

        var json = await (await _client.PostAsync("/transcribe", Form(("save", "false")))).Content.ReadFromJsonAsync<JsonElement>();

        Assert.False(json.TryGetProperty("tuningOffsetCents", out _));
    }

    [Fact]
    public void Transcriber_json_with_the_new_fields_deserializes()
    {
        const string body = """
            {"played":[{"pitch":50,"time":1.31,"duration":0.15,"velocity":0.567,"centsOff":-7.0,"confidence":1.0}],
             "durationSeconds":15.1,"tuningOffsetCents":-3.8}
            """;
        var result = JsonSerializer.Deserialize<Hackstage.Api.Transcription.Transcription>(body, new JsonSerializerOptions(JsonSerializerDefaults.Web))!;

        Assert.Equal(-7.0, result.Played[0].CentsOff);
        Assert.Equal(1.0, result.Played[0].Confidence);
        Assert.Equal(-3.8, result.TuningOffsetCents);
    }

    [Fact]
    public async Task Save_false_returns_notes_only()
    {
        _factory.Transcriber.Notes = [new PlayedNote(60, 0, 0.5, 0.8)];

        var response = await _client.PostAsync("/transcribe", Form(("save", "false")));
        var json = await response.Content.ReadFromJsonAsync<JsonElement>();

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.Equal(JsonValueKind.Null, json.GetProperty("song").ValueKind);
        Assert.Equal(4, (await _client.GetFromJsonAsync<JsonElement[]>("/songs"))!.Length); // nothing saved
    }

    [Fact]
    public async Task Rejected_audio_is_a_400_with_the_transcriber_message()
    {
        _factory.Transcriber.Failure = new TranscriptionRejectedException("Recordings must be at most 60 seconds.");

        var response = await _client.PostAsync("/transcribe", Form());

        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
        Assert.Contains("60 seconds", await response.Content.ReadAsStringAsync());
    }

    [Fact]
    public async Task Missing_sidecar_is_a_503()
    {
        _factory.Transcriber.Failure = new TranscriberUnavailableException("The transcriber isn't running.");

        var response = await _client.PostAsync("/transcribe", Form());

        Assert.Equal(HttpStatusCode.ServiceUnavailable, response.StatusCode);
    }

    [Fact]
    public async Task Coach_take_transcribes_then_coaches()
    {
        // Twinkle at 96 BPM, played perfectly after a 1 s count-in.
        var song = (await _client.GetFromJsonAsync<Hackstage.Api.Songs.Song>("/songs/twinkle-twinkle"))!;
        var secondsPerBeat = 60 / song.Bpm;
        _factory.Transcriber.Notes = song.Notes
            .Select(n => new PlayedNote(n.Pitch, 1 + n.Start * secondsPerBeat, n.Duration * secondsPerBeat * 0.9, 0.8))
            .ToList();

        var response = await _client.PostAsync("/coach/take",
            Form(("songId", "twinkle-twinkle"), ("startSeconds", "1"), ("mode", "jam")));
        var json = await response.Content.ReadFromJsonAsync<JsonElement>();

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.Equal(100, json.GetProperty("summary").GetProperty("score").GetInt32());
        Assert.Equal("jam", json.GetProperty("mode").GetString());
    }

    [Fact]
    public async Task Coach_take_mentions_the_singers_tuning()
    {
        var song = (await _client.GetFromJsonAsync<Hackstage.Api.Songs.Song>("/songs/twinkle-twinkle"))!;
        var secondsPerBeat = 60 / song.Bpm;
        _factory.Transcriber.Notes = song.Notes
            .Select(n => new PlayedNote(n.Pitch, 1 + n.Start * secondsPerBeat, n.Duration * secondsPerBeat * 0.9, 0.8))
            .ToList();
        _factory.Transcriber.TuningOffsetCents = -38;

        var response = await _client.PostAsync("/coach/take", Form(("songId", "twinkle-twinkle"), ("startSeconds", "1")));
        var tips = (await response.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("tips");

        Assert.Contains(tips.EnumerateArray(), t => t.GetString()!.Contains("38 cents flat"));
    }

    [Fact]
    public async Task Coach_take_checks_the_song_before_transcribing()
    {
        var response = await _client.PostAsync("/coach/take", Form(("songId", "nope")));

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
        Assert.Equal(0, _factory.Transcriber.Calls);
    }

    [Fact]
    public async Task Coach_take_rejects_an_unknown_mode()
    {
        var response = await _client.PostAsync("/coach/take", Form(("songId", "ode-to-joy"), ("mode", "loose")));

        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
        Assert.Contains("\"mode\"", await response.Content.ReadAsStringAsync());
    }

    [Fact]
    public void Song_input_from_played_notes_uses_the_given_tempo()
    {
        var input = TranscriptionEndpoints.ToSongInput(
            [new PlayedNote(62, 2.0, 0.3, 0.5), new PlayedNote(64, 2.6, 0.6, 1.2)], " Take ", 100);

        Assert.Equal("Take", input.Title);
        Assert.Equal([(0.0, 0.5), (1.0, 1.0)], input.Notes!.Select(n => (n.Start, n.Duration)));
        Assert.Equal(1, input.Notes![1].Velocity);
    }
}
