using Hackstage.Api.Songs;
using Melanchall.DryWetMidi.Core;

namespace Hackstage.Api.Tests.Songs;

public class MidiSongConverterTests
{
    private static Song LoadSeed(string id) =>
        MidiSongConverter.FromMidi(MidiIo.Read(Path.Combine(AppContext.BaseDirectory, "songs", id + ".mid")), id);

    [Fact]
    public void Reads_title_tempo_and_time_signature()
    {
        var song = LoadSeed("ode-to-joy");

        Assert.Equal("Ode to Joy", song.Title);
        Assert.Equal(100, song.Bpm);
        Assert.Equal(new TimeSignature(4, 4), song.TimeSignature);
    }

    [Fact]
    public void Converts_ticks_to_beats()
    {
        var song = LoadSeed("ode-to-joy");

        Assert.Equal(30, song.Notes.Count);
        Assert.Equal(new SongNote(64, 0, 1, Math.Round(100 / 127.0, 3)), song.Notes[0]);
        // Dotted quarter then eighth: E4 at beat 12 (1.5 beats), D4 at beat 13.5 (0.5 beats).
        Assert.Equal((64, 12.0, 1.5), (song.Notes[12].Pitch, song.Notes[12].Start, song.Notes[12].Duration));
        Assert.Equal((62, 13.5, 0.5), (song.Notes[13].Pitch, song.Notes[13].Start, song.Notes[13].Duration));
    }

    [Fact]
    public void Repeated_notes_stay_separate()
    {
        var song = LoadSeed("twinkle-twinkle");

        Assert.Equal(60, song.Notes[0].Pitch);
        Assert.Equal(60, song.Notes[1].Pitch);
        Assert.Equal(1, song.Notes[1].Start);
    }

    [Fact]
    public void Reads_tempo_changes_and_three_four_time()
    {
        var song = LoadSeed("waltz-ritardando");

        Assert.Equal(new TimeSignature(3, 4), song.TimeSignature);
        Assert.Equal(
            [new TempoChange(0, 120), new TempoChange(9, 100), new TempoChange(12, 80)],
            song.TempoChanges);
    }

    [Fact]
    public void Notes_are_sorted_by_start()
    {
        var song = LoadSeed("c-major-scale");

        Assert.Equal(song.Notes.OrderBy(n => n.Start), song.Notes);
    }
}
