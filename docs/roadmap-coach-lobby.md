# Roadmap: coach results and lobby

Assumption for both epics: the transcriber is right, so any difference from the song is the singer's.
One idea per commit; tests pass after each one. Nothing is pushed.

## Epic 1: the coach

| # | Commit | Files | What changes | Verify |
|---|---|---|---|---|
| C1 | `feat(api): hum mode scores the take in the singer's own key` | `Coach/CoachService.cs`, `Coach/CoachResult.cs`, `Coach/Tips.cs`, tests | Hum mode tries every key shift (−6…+5 semitones), keeps the best score and reports `keyShift`. Strict and jam stay exact. A tip says which key you hummed in. | `dotnet test` |
| C2 | `feat(web): results card with score ring and stat tiles` | `practicePanel.ts`, `prototype.css`, `api.ts` | Replaces the chip line with a big score, tiles (right, close, wrong, missed, extra, on time, in tune) and a "sung in your key" badge. | `npm test`, record a take |
| C3 | `feat(web): bar-by-bar mistake strip` | `coachView.ts` (new), `practicePanel.ts`, CSS, tests | One cell per bar coloured by its worst mistake, so you see *where* it went wrong at a glance. | `npm test`, record a take |
| C4 | `feat(web): mistake list in plain words` | `coachView.ts`, `practicePanel.ts`, tests | "Bar 3: you sang E4, the song has F4", "Bar 5: missed G4". Worst first, capped at 8. | `npm test` |

## Epic 2: the lobby (hum-off)

| # | Commit | Files | What changes | Verify |
|---|---|---|---|---|
| L1 | `feat(api): in-memory lobbies with a leaderboard` | `Lobby/LobbyStore.cs`, `Lobby/LobbyEndpoints.cs`, `Program.cs`, tests | `POST /lobbies` (song, mode) → 4-letter code; `POST /lobbies/{code}/players` (name); `POST /lobbies/{code}/takes` (audio) → coach result, best score per player counts; `GET /lobbies/{code}` → ranked players. Lost on restart, by design. | `dotnet test` |
| L2 | `feat(web): lobby API client` | `lobbyApi.ts` (new) | Typed calls for the four endpoints. | `tsc` |
| L3 | `feat(web): lobby tab to create or join and see the ranking` | `lobbyPanel.ts` (new), `index.ts`, CSS | New tab: create a lobby for the current song or join by code with your name; leaderboard polls every 2 s; crown on first place. | open two browser tabs |
| L4 | `feat(web): takes recorded in a lobby count for the leaderboard` | `practicePanel.ts`, `lobbyPanel.ts` | While you're in a lobby, the practice panel sends takes to the lobby and shows your rank. | record in two tabs |
| L5 | `feat: reach the lobby from other devices on the LAN` | `scripts/dev.ps1`, `vite.config.ts`, API CORS | Web and API listen on the network so the jury can join from their phones. | open the LAN URL on a phone |

## Not in scope tonight
- Lobbies that survive a restart (database).
- Live pitch while singing.
- Accounts; a player is just a name in a lobby.
