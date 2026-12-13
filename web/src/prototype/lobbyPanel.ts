// Hum-off lobby: create or join a room by code, then watch the leaderboard while everyone records.
import { createLobby, getLobby, joinLobby, type Lobby } from './lobbyApi'

/** How often the leaderboard refreshes; other players' takes show up within this time. */
export const POLL_MS = 2000
const SESSION_KEY = 'hackstage.lobby'

export interface LobbySession {
  code: string
  playerId: string
  name: string
}

export interface LobbyPanelOptions {
  /** The song open in the editor, offered as the lobby's song. */
  currentSongId(): string | null
  loadSong(id: string): Promise<void>
  /** Takes the player to the practice tab to record. */
  goRecord(): void
}

function loadSession(): LobbySession | null {
  try {
    return JSON.parse(sessionStorage.getItem(SESSION_KEY) ?? 'null')
  } catch {
    return null
  }
}

export function createLobbyPanel({ currentSongId, loadSong, goRecord }: LobbyPanelOptions) {
  let session = loadSession()
  let lobby: Lobby | null = null
  let timer = 0

  const root = document.createElement('div')
  root.className = 'proto-panel lobby-panel'
  root.innerHTML = `
    <div class="lobby-join">
      <p class="muted">A hum-off: everyone records the same song, the most accurate take wins. Hum, sing "da-da" or whistle, in any key.</p>
      <div class="proto-row">
        <label class="control"><span>Your name</span><input class="lobby-name" maxlength="24" placeholder="e.g. Ana" /></label>
        <button class="lobby-create primary">Start a lobby for this song</button>
        <span class="muted">or</span>
        <label class="control"><span>Code</span><input class="lobby-code" maxlength="4" placeholder="ABCD" /></label>
        <button class="lobby-enter">Join</button>
      </div>
    </div>
    <div class="lobby-room" hidden>
      <div class="lobby-head">
        <div><span class="muted">Lobby code</span><strong class="lobby-code-big"></strong></div>
        <div class="lobby-meta muted"></div>
        <span class="spacer"></span>
        <button class="lobby-record primary">● Record my take</button>
        <button class="lobby-leave">Leave</button>
      </div>
      <ol class="leaderboard"></ol>
    </div>
    <p class="proto-message" role="status"></p>
  `
  const $ = <T extends Element>(s: string) => root.querySelector<T>(s)!
  const nameInput = $<HTMLInputElement>('.lobby-name')
  const codeInput = $<HTMLInputElement>('.lobby-code')
  const message = $<HTMLParagraphElement>('.proto-message')
  nameInput.value = session?.name ?? ''

  function showMessage(text: string, isError = false) {
    message.textContent = text
    message.classList.toggle('error', isError)
  }

  function setSession(next: LobbySession | null) {
    session = next
    if (next) sessionStorage.setItem(SESSION_KEY, JSON.stringify(next))
    else sessionStorage.removeItem(SESSION_KEY)
  }

  function render() {
    $<HTMLDivElement>('.lobby-join').hidden = !!session
    $<HTMLDivElement>('.lobby-room').hidden = !session
    if (!session || !lobby) return
    $('.lobby-code-big').textContent = lobby.code
    $('.lobby-meta').textContent = `${lobby.songId} · ${lobby.mode} mode · ${lobby.players.length} player${lobby.players.length === 1 ? '' : 's'}`
    const board = $('.leaderboard')
    board.innerHTML = ''
    for (const p of lobby.players) {
      const li = document.createElement('li')
      li.className = `leader${p.rank === 1 ? ' winner' : ''}${p.name === session.name ? ' me' : ''}`
      const rank = document.createElement('span')
      rank.className = 'leader-rank'
      rank.textContent = p.rank === 1 ? '👑' : p.rank ? `#${p.rank}` : '–'
      const name = document.createElement('span')
      name.className = 'leader-name'
      name.textContent = p.name
      const score = document.createElement('span')
      score.className = 'leader-score'
      score.textContent = p.best === null ? 'no take yet' : String(p.best)
      const takes = document.createElement('span')
      takes.className = 'leader-takes muted'
      takes.textContent = p.takes ? `${p.takes} take${p.takes === 1 ? '' : 's'}` : ''
      li.append(rank, name, score, takes)
      board.append(li)
    }
  }

  async function refresh() {
    if (!session) return
    try {
      lobby = await getLobby(session.code)
      render()
    } catch (error) {
      showMessage((error as Error).message, true)
    }
  }

  function startPolling() {
    window.clearInterval(timer)
    timer = window.setInterval(() => void refresh(), POLL_MS)
  }

  async function enter(code: string) {
    const name = nameInput.value.trim()
    if (!name) return showMessage('Type your name first.', true)
    try {
      const joined = await joinLobby(code, name)
      setSession({ code: joined.lobby.code, playerId: joined.playerId, name })
      lobby = joined.lobby
      if (currentSongId() !== lobby.songId) await loadSong(lobby.songId)
      showMessage('')
      render()
      startPolling()
    } catch (error) {
      showMessage((error as Error).message, true)
    }
  }

  $('.lobby-create').addEventListener('click', async () => {
    const songId = currentSongId()
    if (!songId) return showMessage('Pick a song first.', true)
    try {
      const created = await createLobby(songId)
      await enter(created.code)
    } catch (error) {
      showMessage((error as Error).message, true)
    }
  })
  $('.lobby-enter').addEventListener('click', () => void enter(codeInput.value.trim().toUpperCase()))
  codeInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') void enter(codeInput.value.trim().toUpperCase())
  })
  $('.lobby-record').addEventListener('click', async () => {
    if (lobby && currentSongId() !== lobby.songId) await loadSong(lobby.songId)
    goRecord()
  })
  $('.lobby-leave').addEventListener('click', () => {
    window.clearInterval(timer)
    setSession(null)
    lobby = null
    render()
  })

  render()
  if (session) {
    void refresh()
    startPolling()
  }

  return {
    element: root,
    /** The lobby takes should count in, or null when not in one. */
    session: () => session,
    /** Shows a fresh leaderboard, e.g. the one returned with a take. */
    update(next: Lobby) {
      lobby = next
      render()
    },
  }
}
