using Hackstage.Api.Coach;
using Hackstage.Api.Transcription;

namespace Hackstage.Api.Tests.Transcription;

/// <summary>Returns canned notes, or throws, instead of calling Python.</summary>
public sealed class FakeTranscriber : ITranscriber
{
    public List<PlayedNote> Notes { get; set; } = [];
    public Exception? Failure { get; set; }
    public double? TuningOffsetCents { get; set; }
    public int Calls { get; private set; }

    public Task<Hackstage.Api.Transcription.Transcription> TranscribeAsync(Stream audio, string fileName, CancellationToken cancellationToken)
    {
        Calls++;
        if (Failure is not null) throw Failure;
        var end = Notes.Count == 0 ? 0 : Notes.Max(n => n.Time + n.Duration);
        return Task.FromResult(new Hackstage.Api.Transcription.Transcription(Notes, end + 0.5, TuningOffsetCents));
    }
}
