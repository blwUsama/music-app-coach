using System.Text;
using Melanchall.DryWetMidi.Core;

namespace Hackstage.Api.Songs;

/// <summary>
/// All MIDI reads and writes go through here so text (titles) is UTF-8.
/// DryWetMIDI defaults to ASCII, which turns "Ciocârlia" into "Cioc?rlia".
/// </summary>
public static class MidiIo
{
    private static ReadingSettings ReadingSettings => new() { TextEncoding = Encoding.UTF8 };
    private static WritingSettings WritingSettings => new() { TextEncoding = Encoding.UTF8 };

    public static MidiFile Read(string path) => MidiFile.Read(path, ReadingSettings);

    public static MidiFile Read(Stream stream) => MidiFile.Read(stream, ReadingSettings);

    public static void Write(MidiFile midi, string path) => midi.Write(path, overwriteFile: true, settings: WritingSettings);

    public static void Write(MidiFile midi, Stream stream) => midi.Write(stream, settings: WritingSettings);
}
