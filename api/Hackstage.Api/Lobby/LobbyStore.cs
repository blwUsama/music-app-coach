using System.Collections.Concurrent;
using System.Security.Cryptography;
using Hackstage.Api.Coach;

namespace Hackstage.Api.Lobby;

/// <summary>A player's standing. Best is null until their first take.</summary>
public sealed record LobbyPlayer(string Name, int? Best, int Takes, int? Rank);

public sealed record LobbyView(string Code, string SongId, CoachMode Mode, IReadOnlyList<LobbyPlayer> Players);

/// <summary>
/// Hum-off lobbies, kept in memory: a demo room lives for one session, and a restart
/// clearing them is fine. Every method locks the lobby it touches.
/// </summary>
public sealed class LobbyStore
{
    /// <summary>Letters that can't be confused when read aloud or off a screen (no I, O, 0, 1).</summary>
    public const string CodeAlphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ";
    public const int CodeLength = 4;
    public const int MaxNameLength = 24;
    /// <summary>Keeps one room from growing without bound if a script joins in a loop.</summary>
    public const int MaxPlayers = 50;

    private sealed class Player(string id, string name, long joinOrder)
    {
        public string Id { get; } = id;
        public string Name { get; } = name;
        public long JoinOrder { get; } = joinOrder;
        public int? Best { get; set; }
        /// <summary>When the best score was first reached: on a tie, whoever got there first ranks higher.</summary>
        public long BestOrder { get; set; } = long.MaxValue;
        public int Takes { get; set; }
    }

    private sealed class Room(string code, string songId, CoachMode mode)
    {
        public string Code { get; } = code;
        public string SongId { get; } = songId;
        public CoachMode Mode { get; } = mode;
        public Dictionary<string, Player> Players { get; } = [];
        public long Clock { get; set; }
    }

    private readonly ConcurrentDictionary<string, Room> _rooms = new();

    public LobbyView Create(string songId, CoachMode mode)
    {
        while (true)
        {
            var code = new string(Enumerable.Range(0, CodeLength)
                .Select(_ => CodeAlphabet[RandomNumberGenerator.GetInt32(CodeAlphabet.Length)]).ToArray());
            var room = new Room(code, songId, mode);
            if (_rooms.TryAdd(code, room)) return View(room);
        }
    }

    public LobbyView? Get(string code) => Find(code) is { } room ? Locked(room, () => View(room)) : null;

    /// <summary>Returns the new player's id, or null when the lobby doesn't exist or is full.</summary>
    public (string? PlayerId, string? Error) Join(string code, string name)
    {
        if (Find(code) is not { } room) return (null, null);
        return Locked(room, () =>
        {
            if (room.Players.Count >= MaxPlayers) return ((string?)null, (string?)$"This lobby is full ({MaxPlayers} players).");
            var id = Convert.ToHexString(RandomNumberGenerator.GetBytes(8)).ToLowerInvariant();
            room.Players[id] = new Player(id, name, room.Clock++);
            return (id, null);
        });
    }

    /// <summary>Records a take's score; only the player's best counts. False if the lobby or player is unknown.</summary>
    public bool Submit(string code, string playerId, int score)
    {
        if (Find(code) is not { } room) return false;
        return Locked(room, () =>
        {
            if (!room.Players.TryGetValue(playerId, out var player)) return false;
            player.Takes++;
            if (player.Best is null || score > player.Best)
            {
                player.Best = score;
                player.BestOrder = room.Clock++;
            }
            return true;
        });
    }

    public (string SongId, CoachMode Mode)? Settings(string code) =>
        Find(code) is { } room ? (room.SongId, room.Mode) : null;

    public bool HasPlayer(string code, string playerId) =>
        Find(code) is { } room && Locked(room, () => room.Players.ContainsKey(playerId));

    private Room? Find(string code) => _rooms.GetValueOrDefault(code.Trim().ToUpperInvariant());

    private static T Locked<T>(Room room, Func<T> action)
    {
        lock (room) return action();
    }

    private static LobbyView View(Room room)
    {
        var ranked = room.Players.Values
            .OrderBy(p => p.Best is null)
            .ThenByDescending(p => p.Best)
            .ThenBy(p => p.BestOrder)
            .ThenBy(p => p.JoinOrder)
            .ToList();
        var players = new List<LobbyPlayer>();
        for (var i = 0; i < ranked.Count; i++)
        {
            var p = ranked[i];
            // Equal scores share a rank, so a tie for first shows two crowns' worth of glory.
            var rank = p.Best is null ? (int?)null
                : i > 0 && ranked[i - 1].Best == p.Best ? players[i - 1].Rank : i + 1;
            players.Add(new LobbyPlayer(p.Name, p.Best, p.Takes, rank));
        }
        return new LobbyView(room.Code, room.SongId, room.Mode, players);
    }
}
