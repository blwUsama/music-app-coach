# Roadmap: coach results and lobby

Assumption for both epics: the transcriber is right, so any difference from the song is the singer's.
One idea per commit; tests pass after each one. Nothing is pushed.

## Epic 1: the coach

| # | Commit | Files | What changes | Verify |
|---|---|---|---|---|
| C1 | `feat(api): hum mode scores the take in the singer's own key` | `Coach/CoachService.cs`, `Coach/CoachResult.cs`, `Coach/Tips.cs`, tests | Hum mode tries every key shift (−6…+5 semitones), keeps the best score and reports `keyShift`. Strict and jam stay exact. A tip says which key you hummed in. | `dotnet test` |
| C2–C4 | done as `feat(web): coach view helpers…` + `feat(web): results card shows a bar strip, mistake list and key badge` | | Kept the existing score ring and chips; added the bar strip, the mistake list and the key badge. | `npm test`, record a take |

## Epic 2: the lobby (hum-off)

| # | Commit | Files | What changes | Verify |
|---|---|---|---|---|
| L1 | `feat(api): in-memory lobbies with a leaderboard` | `Lobby/LobbyStore.cs`, `Lobby/LobbyEndpoints.cs`, `Program.cs`, tests | `POST /lobbies` (song, mode) → 4-letter code; `POST /lobbies/{code}/players` (name); `POST /lobbies/{code}/takes` (audio) → coach result, best score per player counts; `GET /lobbies/{code}` → ranked players. Lost on restart, by design. | `dotnet test` |
| L2 | `feat(web): lobby API client` | `lobbyApi.ts` (new) | Typed calls for the four endpoints. | `tsc` |
| L3 | `feat(web): lobby tab to create or join and see the ranking` | `lobbyPanel.ts` (new), `index.ts`, CSS | New tab: create a lobby for the current song or join by code with your name; leaderboard polls every 2 s; crown on first place. | open two browser tabs |
| L4 | `feat(web): takes recorded in a lobby count for the leaderboard` | `practicePanel.ts`, `lobbyPanel.ts` | While you're in a lobby, the practice panel sends takes to the lobby and shows your rank. | record in two tabs |
| L5 | `feat(web): LAN mode so phones can join a lobby` | `vite.config.ts`, `.env.lan`, `package.json` | `npm run dev:lan`: HTTPS on the network (phones need it for the mic) and /api proxied to the API, so no CORS change. | open the Network URL on a phone |

## Not in scope tonight
- Lobbies that survive a restart (database).
- Live pitch while singing.
- Accounts; a player is just a name in a lobby.
