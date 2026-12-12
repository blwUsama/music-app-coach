import './style.css'
import { fetchSong, fetchSongs } from './api/client'
import type { Song } from './api/types'
import { createPlayer } from './audio/player'
import { createSongList } from './ui/songList'
import { createSoundControl } from './ui/soundControl'
import { createTempoControl } from './ui/tempoControl'
import { createTransportBar } from './ui/transportBar'
import { mountPrototype } from './prototype' // PROTOTYPE (layers 2–5 UI)

const app = document.querySelector<HTMLDivElement>('#app')!
app.innerHTML = `
  <header class="topbar">
    <h1>Hackstage <span>Practice Coach</span></h1>
  </header>
  <div class="layout">
    <aside id="sidebar"></aside>
    <main id="main">
      <section class="song-header">
        <h2 id="song-title">Pick a song</h2>
        <p id="song-meta" class="muted"></p>
      </section>
      <section id="transport"></section>
    </main>
  </div>
`

let currentSong: Song | null = null

const player = createPlayer()
const transportBar = createTransportBar(player)
document.querySelector('#transport')!.append(transportBar.element)

const tempoControl = createTempoControl(player)
transportBar.element.append(tempoControl.element, createSoundControl(player).element)

const songList = createSongList(loadSong)
document.querySelector('#sidebar')!.append(songList.element)

// PROTOTYPE (layers 2–5 UI)
const prototype = mountPrototype({ player, container: document.querySelector('#main')!, songList, loadSong })

async function loadSong(id: string) {
  transportBar.setEnabled(false)
  currentSong = await fetchSong(id)
  player.load(currentSong)
  tempoControl.setBaseBpm(currentSong.bpm)
  transportBar.setEnabled(true)
  prototype.setSong(currentSong) // PROTOTYPE (layers 2–5 UI)
  const { title, bpm, timeSignature, notes } = currentSong
  document.querySelector('#song-title')!.textContent = title
  document.querySelector('#song-meta')!.textContent =
    `${bpm} BPM · ${timeSignature.numerator}/${timeSignature.denominator} · ${notes.length} notes`
}

fetchSongs()
  .then((songs) => {
    songList.render(songs)
    if (songs.length > 0) {
      songList.select(songs[0].id)
      return loadSong(songs[0].id)
    }
  })
  .catch((error: Error) => songList.showError(error.message))
