using Hackstage.Api.Songs;
using Melanchall.DryWetMidi.Core;

namespace Hackstage.Api.Tests.Songs;

public class MidiRoundTripTests
{
    private static Song RoundTrip(Song song)
    {
        using var stream = new MemoryStream();
        MidiIo.Write(MidiSongConverter.ToMidi(song), stream);
        stream.Position = 0;
        return MidiSongConverter.FromMidi(MidiIo.Read(stream), song.Id);
    }

    private static Song MakeSong(params SongNote[] notes) => new(
        "test", "Test Tune", 90, new TimeSignature(3, 4), [new TempoChange(0, 90)], notes);

    [Fact]
    public void Preserves_title_tempo_signature_and_notes()
    {
        var song = MakeSong(
            new SongNote(60, 0, 1, 0.8),
            new SongNote(64, 1, 0.5, 0.5),
            new SongNote(67, 1.5, 1.5, 1));

        var back = RoundTrip(song);

        Assert.Equal("Test Tune", back.Title);
        Assert.Equal(90, back.Bpm);
        Assert.Equal(new TimeSignature(3, 4), back.TimeSignature);
        Assert.Equal([(60, 0.0, 1.0), (64, 1.0, 0.5), (67, 1.5, 1.5)],
            back.Notes.Select(n => (n.Pitch, n.Start, n.Duration)));
        Assert.Equal(0.803, back.Notes[0].Velocity); // 0.8 * 127 = 101.6 -> 102 -> 0.803
    }

    [Fact]
    public void Preserves_non_ascii_titles()
    {
        var song = MakeSong(new SongNote(60, 0, 1, 0.8)) with { Title = "Ciocârlia – Hora Mărțișor" };

        Assert.Equal("Ciocârlia – Hora Mărțișor", RoundTrip(song).Title);
    }

    [Fact]
    public void Preserves_tempo_changes()
    {
        var song = MakeSong(new SongNote(60, 0, 1, 0.8)) with
        {
            TempoChanges = [new TempoChange(0, 120), new TempoChange(8, 100), new TempoChange(12.5, 72)],
        };

        Assert.Equal(song.TempoChanges, RoundTrip(song).TempoChanges);
    }

    [Fact]
    public void Uses_bpm_when_tempo_changes_are_missing()
    {
        var song = MakeSong(new SongNote(60, 0, 1, 0.8)) with { TempoChanges = [] };

        Assert.Equal([new TempoChange(0, 90)], RoundTrip(song).TempoChanges);
    }

    [Fact]
    public void Keeps_repeated_notes_separate()
    {
        var back = RoundTrip(MakeSong(new SongNote(62, 0, 1, 0.8), new SongNote(62, 1, 1, 0.8)));

        Assert.Equal([(0.0, 1.0), (1.0, 1.0)], back.Notes.Select(n => (n.Start, n.Duration)));
    }

    [Fact]
    public void Keeps_chords()
    {
        var back = RoundTrip(MakeSong(new SongNote(60, 0, 2, 0.8), new SongNote(64, 0, 2, 0.8), new SongNote(67, 0, 2, 0.8)));

        Assert.Equal([60, 64, 67], back.Notes.Select(n => n.Pitch));
    }

    [Fact]
    public void Rounds_to_ticks_and_never_drops_tiny_notes()
    {
        var back = RoundTrip(MakeSong(new SongNote(60, 1.0001, 0.0001, 0.8)));

        var note = Assert.Single(back.Notes);
        Assert.Equal(1, note.Start);
        Assert.Equal(1.0 / MidiSongConverter.TicksPerBeat, note.Duration, 6);
    }

    [Theory]
    [InlineData("ode-to-joy")]
    [InlineData("waltz-ritardando")]
    public void Seed_songs_survive_a_round_trip(string id)
    {
        var seed = MidiSongConverter.FromMidi(MidiIo.Read(Path.Combine(AppContext.BaseDirectory, "songs", id + ".mid")), id);

        var back = RoundTrip(seed);

        Assert.Equal(seed.Notes, back.Notes);
        Assert.Equal(seed.TempoChanges, back.TempoChanges);
        Assert.Equal(seed.TimeSignature, back.TimeSignature);
        Assert.Equal(seed.Title, back.Title);
    }
}
