using Hackstage.Api.Tests.Transcription;
using Hackstage.Api.Transcription;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.DependencyInjection;

namespace Hackstage.Api.Tests;

/// <summary>Runs the real API in memory against a throwaway copy of the seed songs.</summary>
public sealed class ApiFactory : WebApplicationFactory<Program>
{
    /// <summary>Stands in for the Python sidecar in every API test.</summary>
    public FakeTranscriber Transcriber { get; } = new();

    public string Root { get; } = Directory.CreateTempSubdirectory("hackstage-api-").FullName;

    public ApiFactory()
    {
        var seed = Directory.CreateDirectory(Path.Combine(Root, "seed")).FullName;
        foreach (var file in Directory.GetFiles(Path.Combine(AppContext.BaseDirectory, "songs"), "*.mid"))
            File.Copy(file, Path.Combine(seed, Path.GetFileName(file)));
    }

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        builder.UseSetting("Songs:SeedDirectory", Path.Combine(Root, "seed"));
        builder.UseSetting("Songs:UserDirectory", Path.Combine(Root, "user"));
        builder.ConfigureTestServices(services => services.AddSingleton<ITranscriber>(Transcriber));
    }

    protected override void Dispose(bool disposing)
    {
        base.Dispose(disposing);
        try { Directory.Delete(Root, recursive: true); } catch (IOException) { }
    }
}
