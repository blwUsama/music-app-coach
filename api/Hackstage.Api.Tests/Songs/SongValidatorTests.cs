using Hackstage.Api.Songs;

namespace Hackstage.Api.Tests.Songs;

public class SongValidatorTests
{
    private static readonly SongInput Valid = new(
        "My Tune", 100, new TimeSignature(4, 4), null,
        [new SongNote(64, 1, 1, 0.8), new SongNote(60, 0, 1, 0.8)]);

    [Fact]
    public void Accepts_a_valid_song_and_normalizes_it()
    {
        var (song, errors) = SongValidator.Validate(Valid, "my-tune");

        Assert.Empty(errors);
        Assert.NotNull(song);
        Assert.Equal("my-tune", song.Id);
        Assert.Equal([new TempoChange(0, 100)], song.TempoChanges); // filled from bpm
        Assert.Equal([60, 64], song.Notes.Select(n => n.Pitch));    // sorted by start
    }

    [Fact]
    public void Bpm_follows_the_first_tempo_change()
    {
        var (song, _) = SongValidator.Validate(Valid with { TempoChanges = [new TempoChange(0, 80), new TempoChange(4, 60)] }, "x");

        Assert.Equal(80, song!.Bpm);
    }

    [Theory]
    [InlineData("title")]
    [InlineData("bpm")]
    [InlineData("timeSignature")]
    public void Requires_fields(string field)
    {
        var input = field switch
        {
            "title" => Valid with { Title = "  " },
            "bpm" => Valid with { Bpm = null },
            _ => Valid with { TimeSignature = null },
        };

        var (song, errors) = SongValidator.Validate(input, "x");

        Assert.Null(song);
        Assert.Contains(field, errors.Keys);
    }

    [Fact]
    public void Reports_each_bad_note_field()
    {
        var input = Valid with { Notes = [new SongNote(128, -1, 0, 2)] };

        var (_, errors) = SongValidator.Validate(input, "x");

        Assert.Equal(
            ["notes[0].duration", "notes[0].pitch", "notes[0].start", "notes[0].velocity"],
            errors.Keys.Order());
    }

    [Fact]
    public void Rejects_bad_time_signature_and_tempo_map()
    {
        var input = Valid with
        {
            TimeSignature = new TimeSignature(0, 3),
            TempoChanges = [new TempoChange(1, 100), new TempoChange(1, 500)],
        };

        var (_, errors) = SongValidator.Validate(input, "x");

        Assert.Contains("timeSignature.numerator", errors.Keys);
        Assert.Contains("timeSignature.denominator", errors.Keys);
        Assert.Contains("tempoChanges[0].beat", errors.Keys);
        Assert.Contains("tempoChanges[1].beat", errors.Keys);
        Assert.Contains("tempoChanges[1].bpm", errors.Keys);
    }

    [Fact]
    public void Allows_an_empty_song()
    {
        var (song, errors) = SongValidator.Validate(Valid with { Notes = null }, "x");

        Assert.Empty(errors);
        Assert.Empty(song!.Notes);
    }
}
