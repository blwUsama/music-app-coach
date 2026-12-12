using System.Text.RegularExpressions;

namespace Hackstage.Api.Songs;

public sealed class SongStorageOptions
{
    /// <summary>Read-only seed library (committed to git).</summary>
    public string SeedDirectory { get; set; } = "../../songs";

    /// <summary>Writable library for saved and uploaded songs. Wins over seeds with the same id.</summary>
    public string UserDirectory { get; set; } = "data/songs";
}

public sealed record SongFile(string Id, string Path);

public enum DeleteResult
{
    /// <summary>The song was removed.</summary>
    Deleted,
    /// <summary>An edited copy of a seed song was removed; the original seed shows again.</summary>
    RestoredSeed,
    /// <summary>Seed songs are read-only.</summary>
    SeedReadOnly,
    NotFound,
}

/// <summary>Finds MIDI files on disk. Song id = file name without extension.</summary>
public sealed partial class SongRepository
{
    private readonly string _seedDirectory;
    private readonly string _userDirectory;

    public SongRepository(SongStorageOptions options, string contentRoot)
    {
        _seedDirectory = System.IO.Path.GetFullPath(options.SeedDirectory, contentRoot);
        _userDirectory = System.IO.Path.GetFullPath(options.UserDirectory, contentRoot);
        Directory.CreateDirectory(_userDirectory);
    }

    public string UserDirectory => _userDirectory;

    public IReadOnlyList<SongFile> List()
    {
        var byId = new Dictionary<string, SongFile>(StringComparer.OrdinalIgnoreCase);
        foreach (var directory in new[] { _seedDirectory, _userDirectory })
        {
            if (!Directory.Exists(directory)) continue;
            foreach (var path in Directory.EnumerateFiles(directory, "*.mid"))
            {
                var id = System.IO.Path.GetFileNameWithoutExtension(path);
                if (IsValidId(id)) byId[id] = new SongFile(id, path); // user dir overwrites seeds
            }
        }
        return byId.Values.OrderBy(s => s.Id, StringComparer.Ordinal).ToList();
    }

    public SongFile? Find(string id)
    {
        if (!IsValidId(id)) return null;
        foreach (var directory in new[] { _userDirectory, _seedDirectory })
        {
            var path = System.IO.Path.Combine(directory, id + ".mid");
            if (File.Exists(path)) return new SongFile(id, path);
        }
        return null;
    }

    /// <summary>Reads a stored song as JSON, or null if there is no such song.</summary>
    public Song? Load(string id) => Find(id) is { } file ? Load(file) : null;

    public static Song Load(SongFile file) =>
        MidiSongConverter.FromMidi(MidiIo.Read(file.Path), file.Id, TitleFromId(file.Id));

    /// <summary>"ode-to-joy" -> "Ode To Joy". Used when a MIDI file has no track name.</summary>
    public static string TitleFromId(string id) =>
        System.Globalization.CultureInfo.InvariantCulture.TextInfo.ToTitleCase(id.Replace('-', ' '));

    private readonly Lock _writeLock = new();

    /// <summary>Writes the song to the user library (atomically) under song.Id.</summary>
    public SongFile Save(Song song)
    {
        if (!IsValidId(song.Id)) throw new ArgumentException($"Invalid song id '{song.Id}'.", nameof(song));
        lock (_writeLock) return WriteUnlocked(song);
    }

    /// <summary>Saves under a fresh id derived from the title. Choosing the id and writing happen under one lock.</summary>
    public SongFile SaveNew(Song song)
    {
        lock (_writeLock) return WriteUnlocked(song with { Id = FreeIdUnlocked(song.Title) });
    }

    /// <summary>A free id derived from the title: "My Tune" -> "my-tune", then "my-tune-2", …</summary>
    public string NewId(string title)
    {
        lock (_writeLock) return FreeIdUnlocked(title);
    }

    private string FreeIdUnlocked(string title)
    {
        var baseId = Slugify(title);
        var id = baseId;
        for (var n = 2; Find(id) is not null; n++) id = $"{baseId}-{n}";
        return id;
    }

    private SongFile WriteUnlocked(Song song)
    {
        var path = System.IO.Path.Combine(_userDirectory, song.Id + ".mid");
        var temp = path + ".tmp";
        MidiIo.Write(MidiSongConverter.ToMidi(song), temp);
        File.Move(temp, path, overwrite: true);
        return new SongFile(song.Id, path);
    }

    /// <summary>Removes a song from the user library. Seed files are never deleted.</summary>
    public DeleteResult Delete(string id)
    {
        if (!IsValidId(id)) return DeleteResult.NotFound;
        lock (_writeLock)
        {
            var userPath = System.IO.Path.Combine(_userDirectory, id + ".mid");
            var hasSeed = File.Exists(System.IO.Path.Combine(_seedDirectory, id + ".mid"));
            if (!File.Exists(userPath)) return hasSeed ? DeleteResult.SeedReadOnly : DeleteResult.NotFound;
            File.Delete(userPath);
            return hasSeed ? DeleteResult.RestoredSeed : DeleteResult.Deleted;
        }
    }

    public static string Slugify(string title)
    {
        var decomposed = title.Normalize(System.Text.NormalizationForm.FormD);
        var builder = new System.Text.StringBuilder();
        foreach (var c in decomposed)
        {
            if (System.Globalization.CharUnicodeInfo.GetUnicodeCategory(c) == System.Globalization.UnicodeCategory.NonSpacingMark) continue;
            builder.Append(char.IsAsciiLetterOrDigit(c) ? char.ToLowerInvariant(c) : '-');
        }
        var slug = NonAlphanumericRun().Replace(builder.ToString(), "-").Trim('-');
        if (slug.Length > 60) slug = slug[..60].TrimEnd('-');
        return slug.Length > 0 ? slug : "song";
    }

    [GeneratedRegex("-+")]
    private static partial Regex NonAlphanumericRun();

    /// <summary>Lowercase letters, digits and single hyphens only, so ids can never escape the song folders.</summary>
    public static bool IsValidId(string id) => IdPattern().IsMatch(id);

    [GeneratedRegex("^[a-z0-9]+(-[a-z0-9]+)*$")]
    private static partial Regex IdPattern();
}
