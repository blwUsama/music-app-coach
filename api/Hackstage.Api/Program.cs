using Hackstage.Api.Lobby;
using Hackstage.Api.Coach;
using Hackstage.Api.Songs;
using Hackstage.Api.Transcription;
using Scalar.AspNetCore;

const string WebClientCors = "web-client";

var builder = WebApplication.CreateBuilder(args);

var allowedOrigins = builder.Configuration.GetSection("Cors:Origins").Get<string[]>() ?? [];
builder.Services.AddCors(options => options.AddPolicy(WebClientCors, policy =>
    policy.WithOrigins(allowedOrigins).AllowAnyHeader().AllowAnyMethod()));

builder.Services.AddOpenApi();

var storageOptions = builder.Configuration.GetSection("Songs").Get<SongStorageOptions>() ?? new SongStorageOptions();
builder.Services.AddSingleton<LobbyStore>();
builder.Services.AddSingleton(new SongRepository(storageOptions, builder.Environment.ContentRootPath));

var transcriberOptions = builder.Configuration.GetSection("Transcriber").Get<TranscriberOptions>() ?? new TranscriberOptions();
builder.Services.AddHttpClient<ITranscriber, TranscriberClient>(http =>
{
    http.BaseAddress = new Uri(transcriberOptions.Url);
    http.Timeout = TimeSpan.FromSeconds(transcriberOptions.TimeoutSeconds);
});

var app = builder.Build();

app.UseCors(WebClientCors);

if (app.Environment.IsDevelopment())
{
    app.MapOpenApi();               // /openapi/v1.json
    app.MapScalarApiReference();    // /scalar – interactive API test page
}

app.MapGet("/health", () => Results.Ok(new { status = "ok" }));
app.MapSongEndpoints();
app.MapCoachEndpoints();
app.MapTranscriptionEndpoints();
app.MapLobbyEndpoints();

app.Run();

// Lets integration tests start the app with WebApplicationFactory<Program>.
public partial class Program;
