using Melanchall.DryWetMidi.Common;
using Melanchall.DryWetMidi.Core;
using Melanchall.DryWetMidi.Interaction;

namespace Hackstage.Api.Songs;

/// <summary>Converts between MIDI files and the beat-based JSON song model.</summary>
public static class MidiSongConverter
{
    /// <summary>Beat values are rounded to this many decimals to keep JSON readable.</summary>
    private const int BeatDecimals = 6;

    /// <summary>Resolution of files we write.</summary>
    public const short TicksPerBeat = 480;

    /// <summary>
    /// Writes a single-track (format 0) MIDI file. Positions are rounded to ticks;
    /// every note lasts at least one tick.
    /// </summary>
    public static MidiFile ToMidi(Song song)
    {
        static long ToTicks(double beats) => (long)Math.Round(beats * TicksPerBeat, MidpointRounding.AwayFromZero);

        // (absolute tick, order at that tick, event). Meta first, then note-offs, then note-ons,
        // so a repeated note is released before it is struck again.
        var timeline = new List<(long Tick, int Order, MidiEvent Event)>
        {
            (0, 0, new SequenceTrackNameEvent(song.Title)),
            (0, 0, new TimeSignatureEvent((byte)song.TimeSignature.Numerator, (byte)song.TimeSignature.Denominator)),
        };

        var tempoChanges = song.TempoChanges.Count > 0 ? song.TempoChanges : [new TempoChange(0, song.Bpm)];
        foreach (var change in tempoChanges)
        {
            var microsecondsPerBeat = (long)Math.Round(60_000_000 / change.Bpm);
            timeline.Add((ToTicks(change.Beat), 0, new SetTempoEvent(microsecondsPerBeat)));
        }

        foreach (var note in song.Notes)
        {
            var start = ToTicks(note.Start);
            var end = Math.Max(start + 1, ToTicks(note.Start + note.Duration));
            var pitch = (SevenBitNumber)(byte)note.Pitch;
            // Velocity 0 would mean note-off, so the quietest note is 1.
            var velocity = (SevenBitNumber)(byte)Math.Clamp((int)Math.Round(note.Velocity * 127), 1, 127);
            timeline.Add((start, 2, new NoteOnEvent(pitch, velocity)));
            timeline.Add((end, 1, new NoteOffEvent(pitch, (SevenBitNumber)(byte)0)));
        }

        var chunk = new TrackChunk();
        long previous = 0;
        foreach (var (tick, _, midiEvent) in timeline.OrderBy(e => e.Tick).ThenBy(e => e.Order))
        {
            midiEvent.DeltaTime = tick - previous;
            previous = tick;
            chunk.Events.Add(midiEvent);
        }

        return new MidiFile(chunk) { TimeDivision = new TicksPerQuarterNoteTimeDivision(TicksPerBeat) };
    }

    public static Song FromMidi(MidiFile midi, string id, string? fallbackTitle = null)
    {
        if (midi.TimeDivision is not TicksPerQuarterNoteTimeDivision division)
            throw new NotSupportedException("Only ticks-per-quarter-note MIDI files are supported (not SMPTE).");

        double ticksPerBeat = division.TicksPerQuarterNote;
        double ToBeats(long ticks) => Math.Round(ticks / ticksPerBeat, BeatDecimals);

        var tempoMap = midi.GetTempoMap();

        var tempoChanges = tempoMap.GetTempoChanges()
            .Select(change => new TempoChange(ToBeats(change.Time), RoundBpm(change.Value.BeatsPerMinute)))
            .ToList();
        // The tempo map always needs an entry at beat 0 (MIDI default is 120 BPM).
        if (tempoChanges.Count == 0 || tempoChanges[0].Beat > 0)
        {
            var initial = tempoMap.GetTempoAtTime(new MidiTimeSpan(0));
            tempoChanges.Insert(0, new TempoChange(0, RoundBpm(initial.BeatsPerMinute)));
        }
        tempoChanges = CollapseSameBeat(tempoChanges);

        var signature = tempoMap.GetTimeSignatureAtTime(new MidiTimeSpan(0));

        var notes = midi.GetNotes()
            .Where(n => n.Length > 0)
            .Select(n => new SongNote(
                Pitch: n.NoteNumber,
                Start: ToBeats(n.Time),
                Duration: ToBeats(n.Length),
                Velocity: Math.Round(n.Velocity / 127.0, 3)))
            .OrderBy(n => n.Start).ThenBy(n => n.Pitch)
            .ToList();

        return new Song(
            Id: id,
            Title: ReadTitle(midi) ?? fallbackTitle ?? id,
            Bpm: tempoChanges[0].Bpm,
            TimeSignature: new TimeSignature(signature.Numerator, signature.Denominator),
            TempoChanges: tempoChanges,
            Notes: notes);
    }

    /// <summary>The first track-name meta event, if any.</summary>
    public static string? ReadTitle(MidiFile midi) =>
        midi.GetTrackChunks()
            .SelectMany(chunk => chunk.Events)
            .OfType<SequenceTrackNameEvent>()
            .Select(e => e.Text?.Trim())
            .FirstOrDefault(text => !string.IsNullOrEmpty(text));

    private static double RoundBpm(double bpm) => Math.Round(bpm, 3);

    /// <summary>If several tempo events share a beat, the last one wins.</summary>
    private static List<TempoChange> CollapseSameBeat(List<TempoChange> changes) =>
        changes.GroupBy(c => c.Beat).Select(g => g.Last()).OrderBy(c => c.Beat).ToList();
}
