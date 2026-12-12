using Hackstage.Api.Songs;

namespace Hackstage.Api.Tests.Songs;

public sealed class SongRepositoryTests : IDisposable
{
    private readonly string _root = Directory.CreateTempSubdirectory("hackstage-tests-").FullName;
    private readonly SongRepository _repository;

    public SongRepositoryTests()
    {
        Directory.CreateDirectory(Path.Combine(_root, "seed"));
        File.Copy(Path.Combine(AppContext.BaseDirectory, "songs", "ode-to-joy.mid"), Path.Combine(_root, "seed", "ode-to-joy.mid"));
        _repository = new SongRepository(new SongStorageOptions { SeedDirectory = "seed", UserDirectory = "user" }, _root);
    }

    public void Dispose() => Directory.Delete(_root, recursive: true);

    private static Song MakeSong(string id, string title = "T") =>
        new(id, title, 100, new TimeSignature(4, 4), [new TempoChange(0, 100)], [new SongNote(60, 0, 1, 0.8)]);

    [Theory]
    [InlineData("My Tune", "my-tune")]
    [InlineData("  Ciocârlia  ", "ciocarlia")]
    [InlineData("Hora #2 (live!)", "hora-2-live")]
    [InlineData("???", "song")]
    public void Slugify_makes_safe_ids(string title, string expected) =>
        Assert.Equal(expected, SongRepository.Slugify(title));

    [Fact]
    public void NewId_avoids_existing_songs()
    {
        Assert.Equal("ode-to-joy-2", _repository.NewId("Ode to Joy"));
        _repository.Save(MakeSong("ode-to-joy-2"));
        Assert.Equal("ode-to-joy-3", _repository.NewId("Ode to Joy"));
    }

    [Fact]
    public void SaveNew_gives_concurrent_saves_distinct_ids()
    {
        var files = Enumerable.Range(0, 20).AsParallel()
            .Select(_ => _repository.SaveNew(MakeSong("ignored", "Same Title")))
            .ToList();

        Assert.Equal(20, files.Select(f => f.Id).Distinct().Count());
        Assert.Equal(21, _repository.List().Count); // + the seed
    }

    [Fact]
    public void Delete_removes_user_songs_but_never_seeds()
    {
        _repository.Save(MakeSong("my-tune"));

        Assert.Equal(DeleteResult.Deleted, _repository.Delete("my-tune"));
        Assert.Null(_repository.Find("my-tune"));
        Assert.Equal(DeleteResult.NotFound, _repository.Delete("my-tune"));
        Assert.Equal(DeleteResult.SeedReadOnly, _repository.Delete("ode-to-joy"));
        Assert.True(File.Exists(Path.Combine(_root, "seed", "ode-to-joy.mid")));
        Assert.Equal(DeleteResult.NotFound, _repository.Delete("../seed/ode-to-joy"));
    }

    [Fact]
    public void Deleting_an_edited_seed_brings_the_original_back()
    {
        _repository.Save(MakeSong("ode-to-joy", "Edited"));

        Assert.Equal(DeleteResult.RestoredSeed, _repository.Delete("ode-to-joy"));
        Assert.Equal(Path.Combine(_root, "seed", "ode-to-joy.mid"), _repository.Find("ode-to-joy")!.Path);
    }

    [Fact]
    public void Saved_song_overrides_seed_without_touching_it()
    {
        var seedBytes = File.ReadAllBytes(Path.Combine(_root, "seed", "ode-to-joy.mid"));

        _repository.Save(MakeSong("ode-to-joy", "Edited"));

        Assert.Equal(Path.Combine(_root, "user", "ode-to-joy.mid"), _repository.Find("ode-to-joy")!.Path);
        Assert.Single(_repository.List());
        Assert.Equal(seedBytes, File.ReadAllBytes(Path.Combine(_root, "seed", "ode-to-joy.mid")));
    }

    [Fact]
    public void Rejects_invalid_ids()
    {
        Assert.Throws<ArgumentException>(() => _repository.Save(MakeSong("../evil")));
        Assert.Null(_repository.Find("../seed/ode-to-joy"));
    }
}
