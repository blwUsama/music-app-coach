using System.Net;
using System.Net.Http.Headers;
using System.Net.Http.Json;
using Hackstage.Api.Songs;

namespace Hackstage.Api.Tests.Songs;

public sealed class SongEndpointTests : IDisposable
{
    private readonly ApiFactory _factory = new();
    private readonly HttpClient _client;

    public SongEndpointTests() => _client = _factory.CreateClient();

    public void Dispose() => _factory.Dispose();

    private static object NewSong(string title = "Test Tune") => new
    {
        title,
        bpm = 90,
        timeSignature = new { numerator = 3, denominator = 4 },
        notes = new[] { new { pitch = 60, start = 0.0, duration = 1.0, velocity = 0.8 } },
    };

    [Fact]
    public async Task Lists_seed_songs_with_titles()
    {
        var songs = await _client.GetFromJsonAsync<SongSummary[]>("/songs");

        Assert.Contains(new SongSummary("ode-to-joy", "Ode to Joy"), songs!);
        Assert.Equal(4, songs!.Length);
    }

    [Fact]
    public async Task Gets_a_song_as_json_and_midi()
    {
        var song = await _client.GetFromJsonAsync<Song>("/songs/waltz-ritardando");
        var midi = await _client.GetAsync("/songs/waltz-ritardando/midi");

        Assert.Equal(15, song!.Notes.Count);
        Assert.Equal("audio/midi", midi.Content.Headers.ContentType!.MediaType);
    }

    [Theory]
    [InlineData("/songs/missing")]
    [InlineData("/songs/missing/midi")]
    [InlineData("/songs/..%2Fseed%2Fode-to-joy")]
    public async Task Unknown_or_unsafe_ids_are_not_found(string path) =>
        Assert.Equal(HttpStatusCode.NotFound, (await _client.GetAsync(path)).StatusCode);

    [Fact]
    public async Task Post_creates_a_song_with_an_id_from_the_title()
    {
        var first = await _client.PostAsJsonAsync("/songs", NewSong());
        var second = await _client.PostAsJsonAsync("/songs", NewSong());

        Assert.Equal(HttpStatusCode.Created, first.StatusCode);
        Assert.Equal("/songs/test-tune", first.Headers.Location!.ToString());
        Assert.Equal("test-tune-2", (await second.Content.ReadFromJsonAsync<Song>())!.Id);
        Assert.Equal(3, (await _client.GetFromJsonAsync<Song>("/songs/test-tune"))!.TimeSignature.Numerator);
    }

    [Fact]
    public async Task Put_over_a_seed_hides_it_without_changing_the_seed_file()
    {
        var seedPath = Path.Combine(_factory.Root, "seed", "ode-to-joy.mid");
        var seedBytes = await File.ReadAllBytesAsync(seedPath);

        var response = await _client.PutAsJsonAsync("/songs/ode-to-joy", NewSong("Ode, edited"));

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.Single((await _client.GetFromJsonAsync<Song>("/songs/ode-to-joy"))!.Notes);
        Assert.Equal(seedBytes, await File.ReadAllBytesAsync(seedPath));
    }

    [Fact]
    public async Task Delete_removes_a_saved_song()
    {
        var created = await (await _client.PostAsJsonAsync("/songs", NewSong("Throwaway"))).Content.ReadFromJsonAsync<Song>();

        var response = await _client.DeleteAsync($"/songs/{created!.Id}");

        Assert.Equal(HttpStatusCode.NoContent, response.StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await _client.GetAsync($"/songs/{created.Id}")).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await _client.DeleteAsync($"/songs/{created.Id}")).StatusCode);
    }

    [Fact]
    public async Task Delete_refuses_seeds_but_undoes_edits_to_them()
    {
        Assert.Equal(HttpStatusCode.Conflict, (await _client.DeleteAsync("/songs/ode-to-joy")).StatusCode);

        await _client.PutAsJsonAsync("/songs/ode-to-joy", NewSong("Edited Ode"));
        var response = await _client.DeleteAsync("/songs/ode-to-joy");
        var restored = await response.Content.ReadFromJsonAsync<Song>();

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.Equal("Ode to Joy", restored!.Title);
        Assert.Equal(4, (await _client.GetFromJsonAsync<SongSummary[]>("/songs"))!.Length);
    }

    [Fact]
    public async Task Invalid_songs_get_field_errors()
    {
        var response = await _client.PostAsJsonAsync("/songs", new { title = "", bpm = 1000 });
        var body = await response.Content.ReadAsStringAsync();

        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
        Assert.Contains("\"title\"", body);
        Assert.Contains("\"bpm\"", body);
    }

    [Fact]
    public async Task Uploads_a_midi_file_with_an_optional_title()
    {
        using var form = new MultipartFormDataContent();
        var file = new ByteArrayContent(await File.ReadAllBytesAsync(Path.Combine(_factory.Root, "seed", "twinkle-twinkle.mid")));
        file.Headers.ContentType = new MediaTypeHeaderValue("audio/midi");
        form.Add(file, "file", "twinkle.mid");
        form.Add(new StringContent("Steluța"), "title");

        var response = await _client.PostAsync("/songs/upload", form);
        var song = await response.Content.ReadFromJsonAsync<Song>();

        Assert.Equal(HttpStatusCode.Created, response.StatusCode);
        Assert.Equal(("steluta", "Steluța", 14), (song!.Id, song.Title, song.Notes.Count));
    }

    [Fact]
    public async Task Rejects_uploads_that_are_not_midi()
    {
        using var form = new MultipartFormDataContent();
        form.Add(new ByteArrayContent("not midi"u8.ToArray()), "file", "junk.mid");

        var response = await _client.PostAsync("/songs/upload", form);

        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
    }

    [Fact]
    public async Task Allows_the_vite_dev_origin()
    {
        var request = new HttpRequestMessage(HttpMethod.Get, "/songs");
        request.Headers.Add("Origin", "http://localhost:5173");

        var response = await _client.SendAsync(request);

        Assert.Equal("http://localhost:5173", response.Headers.GetValues("Access-Control-Allow-Origin").Single());
    }
}
