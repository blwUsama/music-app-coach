// Layer 5: record (or upload) a take against the current song and show the coach result.
import * as Tone from 'tone'
import type { Song } from '../api/types'
import type { Player } from '../audio/player'
import { beatToSeconds, secondsToBeat } from '../audio/tempo'
import { coachTake, type CoachMode, type CoachResult } from './api'
import { barCells, mistakes } from './coachView'
import { submitLobbyTake, type Lobby } from './lobbyApi'
import type { LobbySession } from './lobbyPanel'
import { createMetronome } from './metronome'
import { beatsPerBar } from './notes'
import { startRecording, type Recording } from './recorder'
import { drawTempoChart } from './tempoChart'
import { createTakePlayback } from './takePlayback'
import { prepareUpload, toWav } from './wav'

const MAX_SECONDS = 60
const SETTINGS_KEY = 'hackstage.practice'

interface Settings {
  mode: CoachMode
  countInBars: number
  clickTrack: boolean
  playAlong: boolean
  latencyMs: number
}

function loadSettings(): Settings {
  const defaults: Settings = { mode: 'strict', countInBars: 1, clickTrack: true, playAlong: false, latencyMs: 0 }
  try {
    return { ...defaults, ...JSON.parse(localStorage.getItem(SETTINGS_KEY) ?? '{}') }
  } catch {
    return defaults
  }
}

export interface PracticePanelOptions {
  player: Player
  /** The song as saved on the server, or null if there are unsaved edits. */
  savedSong(): Song | null
  onResult(result: CoachResult | null, rate: number): void
  /** The hum-off lobby takes count in, if the player joined one. */
  lobbySession?(): LobbySession | null
  onLobby?(lobby: Lobby): void
  /** While recording: a function giving the beat to sing now; null when the take ends. */
  onGuide?(beatNow: (() => number) | null): void
}

export function createPracticePanel({ player, savedSong, onResult, lobbySession, onLobby, onGuide }: PracticePanelOptions) {
  const settings = loadSettings()
  const root = document.createElement('div')
  root.className = 'proto-panel practice-panel'
  root.innerHTML = `
    <div class="proto-row">
      <label class="control"><span>Mode</span>
        <select class="mode">
          <option value="strict">Strict – steady beat</option>
          <option value="jam">Jam – rubato and octaves OK</option>
          <option value="hum">Hum – like jam; a semitone off gets half credit</option>
        </select>
      </label>
      <label class="control"><span>Count-in</span>
        <select class="count-in"><option value="1">1 bar</option><option value="2">2 bars</option></select>
      </label>
      <label class="control check"><input type="checkbox" class="click-track" /> <span>Click during take</span></label>
      <label class="control check" title="Plays the song while you record. Use headphones, or the mic will hear it."><input type="checkbox" class="play-along" /> <span>Play along (headphones)</span></label>
      <label class="control" title="Delay between making a sound and the browser recording it. Raise it if every note is reported late."><span>Latency</span><input class="latency" type="number" min="0" max="500" step="10" /> <span>ms</span></label>
    </div>
    <div class="proto-row">
      <button class="record primary">● Record a take</button>
      <div class="meter" aria-hidden="true"><div></div></div>
      <span class="countdown"></span>
      <span class="spacer"></span>
      <label class="control" title="Where beat 1 of the song starts in the uploaded file"><span>Song starts at</span><input class="start-at" type="number" min="0" step="0.1" value="0" /> <span>s</span></label>
      <label class="file-button"><input type="file" accept="audio/*" hidden /><span>Upload a take…</span></label>
    </div>
    <p class="proto-message" role="status"></p>
    <div class="results" hidden></div>
  `
  const $ = <T extends Element>(s: string) => root.querySelector<T>(s)!
  const mode = $<HTMLSelectElement>('.mode')
  const countIn = $<HTMLSelectElement>('.count-in')
  const clickTrack = $<HTMLInputElement>('.click-track')
  const playAlong = $<HTMLInputElement>('.play-along')
  const latency = $<HTMLInputElement>('.latency')
  const recordButton = $<HTMLButtonElement>('.record')
  const meter = $<HTMLDivElement>('.meter div')
  const countdown = $<HTMLSpanElement>('.countdown')
  const startAt = $<HTMLInputElement>('.start-at')
  const fileInput = $<HTMLInputElement>('input[type=file]')
  const message = $<HTMLParagraphElement>('.proto-message')
  const results = $<HTMLDivElement>('.results')

  mode.value = settings.mode
  countIn.value = String(settings.countInBars)
  clickTrack.checked = settings.clickTrack
  playAlong.checked = settings.playAlong
  latency.value = String(settings.latencyMs)

  function saveSettings() {
    const next: Settings = {
      mode: mode.value as CoachMode,
      countInBars: Number(countIn.value),
      clickTrack: clickTrack.checked,
      playAlong: playAlong.checked,
      latencyMs: Number(latency.value) || 0,
    }
    try {
      localStorage.setItem(SETTINGS_KEY, JSON.stringify(next))
    } catch {
      /* private window: settings just aren't remembered */
    }
    return next
  }
  root.querySelectorAll('select, input:not([type=file])').forEach((el) => el.addEventListener('change', saveSettings))

  const metronome = createMetronome()
  const playback = createTakePlayback()
  playback.onEnd(() => results.querySelectorAll('.listen button').forEach((b) => b.classList.remove('playing')))
  let take: { recording: Recording; beat0: number; stopAt: number; song: Song; rate: number; playTimer: number } | null = null
  let frame = 0
  let lastResult: CoachResult | null = null

  function showMessage(text: string, isError = false) {
    message.textContent = text
    message.classList.toggle('error', isError)
  }

  function requireSong(): Song | null {
    const song = savedSong()
    if (!song) showMessage('Save your edits first – the coach compares your take with the saved song.', true)
    return song
  }

  async function start() {
    const song = requireSong()
    if (!song) return
    const s = saveSettings()
    showMessage('')
    let recording: Recording
    try {
      await Tone.start()
      recording = await startRecording()
    } catch (error) {
      showMessage((error as Error).message, true)
      return
    }
    player.stop()
    const rate = player.rate
    const secondsPerBeat = 60 / (song.bpm * rate)
    const perBar = Math.max(1, Math.round(beatsPerBar(song.timeSignature)))
    const countInBeats = perBar * s.countInBars
    const firstClick = metronome.start(secondsPerBeat, perBar, countInBeats, s.clickTrack)
    const beat0 = firstClick + countInBeats * secondsPerBeat * 1000
    const endBeat = song.notes.reduce((m, n) => Math.max(m, n.start + n.duration), 0)
    const songMs = beatToSeconds(endBeat, song.tempoChanges, rate) * 1000
    const stopAt = Math.min(recording.startedAt + MAX_SECONDS * 1000, beat0 + songMs + 1500)

    let playTimer = 0
    if (s.playAlong) {
      const lookAheadMs = Tone.getContext().lookAhead * 1000
      playTimer = window.setTimeout(() => void player.play(0), Math.max(0, beat0 - performance.now() - lookAheadMs))
    }
    take = { recording, beat0, stopAt, song, rate, playTimer }
    onGuide?.(() => {
      const seconds = (performance.now() - beat0) / 1000
      // Count-in: beats still to go, as a negative number; then the song's own tempo map.
      return seconds < 0 ? seconds / secondsPerBeat : secondsToBeat(seconds, song.tempoChanges, rate)
    })
    if (beat0 + songMs > recording.startedAt + MAX_SECONDS * 1000) {
      showMessage(`Takes are limited to ${MAX_SECONDS} s – the recording will stop before the end of the song.`)
    }
    recordButton.textContent = '■ Stop'
    recordButton.classList.add('recording')
    frame = requestAnimationFrame(tick)
  }

  function tick() {
    if (!take) return
    const now = performance.now()
    meter.style.width = `${Math.round(take.recording.level() * 100)}%`
    if (now < take.beat0) {
      const secondsPerBeat = 60 / (take.song.bpm * take.rate)
      countdown.textContent = String(Math.ceil((take.beat0 - now) / 1000 / secondsPerBeat))
      countdown.className = 'countdown counting'
    } else {
      countdown.textContent = 'Play!'
      countdown.className = 'countdown go'
    }
    if (now >= take.stopAt) void stop()
    else frame = requestAnimationFrame(tick)
  }

  function reset() {
    cancelAnimationFrame(frame)
    onGuide?.(null)
    metronome.stop()
    if (take) window.clearTimeout(take.playTimer)
    player.stop()
    meter.style.width = '0'
    countdown.textContent = ''
    recordButton.textContent = '● Record a take'
    recordButton.classList.remove('recording')
  }

  async function stop() {
    if (!take) return
    const current = take
    take = null
    reset()
    const startSeconds = Math.max(0, (current.beat0 - current.recording.startedAt) / 1000)
    const blob = await current.recording.stop()
    await analyse(current.song, current.rate, async () => ({ blob: await toWav(blob), name: 'take.wav' }), startSeconds)
  }

  async function analyse(song: Song, rate: number, getAudio: () => Promise<{ blob: Blob; name: string }>, startSeconds: number) {
    const s = saveSettings()
    setBusy(true)
    showMessage('Listening to your take…')
    try {
      const { blob, name } = await getAudio()
      const session = lobbySession?.() ?? null
      let result: CoachResult
      let standing = ''
      if (session) {
        // In a lobby the server judges with the lobby's song and mode, and keeps the best score.
        const sent = await submitLobbyTake(session.code, blob, name, { playerId: session.playerId, startSeconds, rate, latencyMs: s.latencyMs })
        result = sent.result
        onLobby?.(sent.lobby)
        const me = sent.lobby.players.find((p) => p.name === session.name)
        standing = me?.rank ? ` Lobby ${session.code}: you're #${me.rank} of ${sent.lobby.players.length} (best ${me.best}).` : ''
      } else {
        result = await coachTake(blob, name, { songId: song.id, startSeconds, rate, mode: s.mode, latencyMs: s.latencyMs })
      }
      showMessage((result.played.length === 0 ? 'No notes were heard in that take. Try again closer to the mic.' : '') + standing)
      lastResult = result
      // What the app heard, as sung: undo the hum-mode key shift and put latency back,
      // so the notes line up with the recording.
      const shift = result.keyShift ?? 0
      playback.setTake(blob, result.played.map((p) => ({ pitch: p.pitch - shift, time: p.time + s.latencyMs / 1000, duration: p.duration })))
      renderResult(result, song)
      onResult(result, rate)
    } catch (error) {
      showMessage((error as Error).message, true)
    } finally {
      setBusy(false)
    }
  }

  function setBusy(busy: boolean) {
    recordButton.disabled = busy
    fileInput.disabled = busy
    root.classList.toggle('busy', busy)
  }

  function renderResult(result: CoachResult, song: Song) {
    const { summary, tips, tempo } = result
    const c = summary.counts
    const pct = (x: number) => `${Math.round(x * 100)}%`
    const chips: [string, number, string][] = [
      ['correct', c.correct, 'good'],
      ['wrong note', c.wrongPitch, 'bad'],
      ['wrong octave', c.wrongOctave, 'warn'],
      ['a semitone off (half credit)', c.close ?? 0, 'warn'],
      ['missed', c.missed, 'bad'],
      ['extra', c.extra, 'extra'],
      ['early', c.early, 'warn'],
      ['late', c.late, 'warn'],
      ['too short', c.tooShort, 'warn'],
      ['too long', c.tooLong, 'warn'],
    ]
    const scoreClass = summary.score >= 80 ? 'good' : summary.score >= 50 ? 'warn' : 'bad'
    results.hidden = false
    results.innerHTML = `
      <div class="result-head">
        <div class="score ${scoreClass}"><strong>${Math.round(summary.score)}</strong><span>score</span></div>
        <div class="result-stats">
          <p><strong>${pct(summary.noteAccuracy)}</strong> notes right · <strong>${pct(summary.timingAccuracy)}</strong> on time
             · ${{ strict: 'Strict', jam: 'Jam', hum: 'Hum' }[result.mode]} mode${tempo.bars.length > 1 ? ` · steadiness ±${tempo.steadiness.toFixed(1)} BPM` : ''}${keyBadge(result.keyShift ?? 0)}</p>
          <ul class="chips"></ul>
        </div>
        <button class="clear-result">Clear</button>
      </div>
      <div class="listen proto-row">
        <span class="muted">Check it by ear:</span>
        <button data-listen="recording">▶ My recording</button>
        <button data-listen="heard">▶ What the app heard</button>
        <button data-listen="both">▶ Both together</button>
        <button data-listen="song">▶ The song</button>
        <button data-listen="stop">■ Stop</button>
      </div>
      <h3>Bar by bar <span class="muted">— where it went wrong</span></h3>
      <ol class="bar-strip"></ol>
      <ul class="mistakes"></ul>
      <ol class="tips"></ol>
      <h3>Tempo per bar <span class="muted">— <span class="legend-played">you</span> vs <span class="legend-target">written</span>${tempo.dips.some((d) => d.cause === 'hesitation') ? ' · <span class="legend-dip">▼ you hesitated</span>' : ''}</span></h3>
      <div class="chart"><canvas></canvas></div>
      <p class="muted legend">On the piano roll: <span class="sw good"></span> right <span class="sw warn"></span> a semitone off / octave / timing / length <span class="sw bad"></span> wrong or missed (dashed) <span class="sw extra"></span> extra notes. Thin bars are what you sang: <span class="sw good"></span> in tune, <span class="sw warn"></span> 20+ cents off, <span class="sw played"></span> not measured; fainter = less sure. Hover a note for details.</p>
    `
    const chipList = results.querySelector('.chips')!
    for (const [label, count, kind] of chips) {
      if (count === 0 && label !== 'correct') continue
      const li = document.createElement('li')
      li.className = `chip ${kind}`
      li.textContent = `${count} ${label}`
      chipList.append(li)
    }
    const strip = results.querySelector('.bar-strip')!
    for (const cell of barCells(result, song)) {
      const li = document.createElement('li')
      li.className = `bar-cell ${cell.severity}`
      li.textContent = cell.mistakes > 0 ? String(cell.mistakes) : ''
      li.title = `Bar ${cell.bar}: ${cell.severity === 'empty' ? 'nothing to judge' : cell.mistakes === 0 ? (cell.severity === 'good' ? 'clean' : 'small slips') : `${cell.mistakes} mistake${cell.mistakes === 1 ? '' : 's'}`}`
      li.dataset.bar = String(cell.bar)
      strip.append(li)
    }
    const mistakeList = results.querySelector('.mistakes')!
    for (const m of mistakes(result, song)) {
      const li = document.createElement('li')
      li.className = `mistake ${m.severity}`
      li.innerHTML = `<span class="mistake-bar">Bar ${m.bar}</span> `
      li.append(m.text)
      mistakeList.append(li)
    }
    if (mistakeList.childElementCount === 0) mistakeList.remove()
    const tipList = results.querySelector('.tips')!
    for (const tip of tips) {
      const li = document.createElement('li')
      li.textContent = tip
      tipList.append(li)
    }
    if (tips.length === 0) tipList.remove()
    results.querySelector('.clear-result')!.addEventListener('click', clear)
    results.querySelectorAll<HTMLButtonElement>('[data-listen]').forEach((button) =>
      button.addEventListener('click', async () => {
        const what = button.dataset.listen!
        playback.stop()
        player.stop()
        if (what === 'stop') return
        if (what === 'song') return void player.play(0)
        button.classList.add('playing')
        try {
          await playback.play(what as 'recording' | 'heard' | 'both')
        } catch (error) {
          showMessage((error as Error).message, true)
        }
      }),
    )
    drawTempoChart(results.querySelector('canvas')!, tempo)
  }

  function keyBadge(shift: number) {
    if (shift === 0) return ''
    const steps = Math.abs(shift)
    return ` · <span class="key-badge" title="Hum mode judges the melody in the key you hummed">sung ${steps} semitone${steps === 1 ? '' : 's'} ${shift > 0 ? 'lower' : 'higher'}, judged in your key</span>`
  }

  function clear() {
    playback.stop()
    lastResult = null
    results.hidden = true
    results.innerHTML = ''
    onResult(null, 1)
  }

  recordButton.addEventListener('click', () => void (take ? stop() : start()))
  fileInput.addEventListener('change', () => {
    const file = fileInput.files?.[0]
    fileInput.value = ''
    const song = file ? requireSong() : null
    if (!file || !song) return
    void analyse(song, player.rate, () => prepareUpload(file), Number(startAt.value) || 0)
  })
  window.addEventListener('resize', () => {
    const canvas = results.querySelector('canvas')
    if (lastResult && canvas) drawTempoChart(canvas, lastResult.tempo)
  })

  return {
    element: root,
    /** Called when the song changes: old results no longer apply. */
    reset() {
      if (take) {
        take.recording.cancel()
        take = null
      }
      reset()
      showMessage('')
      if (lastResult) clear()
    },
    /** Redraws the chart after the panel becomes visible (it has no width while hidden). */
    refresh() {
      const canvas = results.querySelector('canvas')
      if (lastResult && canvas) drawTempoChart(canvas, lastResult.tempo)
    },
  }
}
