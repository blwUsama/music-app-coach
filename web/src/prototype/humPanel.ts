// Layer 4: hum, sing or play a melody (or upload audio) → transcribed into a new song.
import type { Song } from '../api/types'
import { transcribe } from './api'
import { startRecording, type Recording } from './recorder'
import { prepareUpload, toWav } from './wav'

const MAX_SECONDS = 60

export function createHumPanel(onSongCreated: (song: Song) => void | Promise<void>) {
  const root = document.createElement('div')
  root.className = 'proto-panel hum-panel'
  root.innerHTML = `
    <p class="muted intro">Hum, sing, whistle or play a melody – one note at a time works best. It becomes a new song you can play, edit and practise.</p>
    <div class="proto-row">
      <label class="control"><span>Title</span><input class="title" value="My melody" maxlength="100" /></label>
      <label class="control"><span>Tempo</span><input class="bpm" type="number" min="20" max="400" value="100" /> <span>BPM</span></label>
    </div>
    <div class="proto-row">
      <button class="record primary">● Record</button>
      <div class="meter" aria-hidden="true"><div></div></div>
      <span class="timer muted">0:00</span>
      <span class="spacer"></span>
      <label class="file-button"><input type="file" accept="audio/*" hidden /><span>Upload audio…</span></label>
    </div>
    <p class="proto-message" role="status"></p>
  `
  const $ = <T extends Element>(s: string) => root.querySelector<T>(s)!
  const recordButton = $<HTMLButtonElement>('.record')
  const meter = $<HTMLDivElement>('.meter div')
  const timer = $<HTMLSpanElement>('.timer')
  const fileInput = $<HTMLInputElement>('input[type=file]')
  const message = $<HTMLParagraphElement>('.proto-message')

  let recording: Recording | null = null
  let frame = 0

  function showMessage(text: string, isError = false) {
    message.textContent = text
    message.classList.toggle('error', isError)
  }

  function tick() {
    if (!recording) return
    const seconds = (performance.now() - recording.startedAt) / 1000
    timer.textContent = `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`
    meter.style.width = `${Math.round(recording.level() * 100)}%`
    if (seconds >= MAX_SECONDS) void stop()
    else frame = requestAnimationFrame(tick)
  }

  async function start() {
    showMessage('')
    try {
      recording = await startRecording()
    } catch (error) {
      showMessage((error as Error).message, true)
      return
    }
    recordButton.textContent = '■ Stop'
    recordButton.classList.add('recording')
    showMessage(`Recording… (up to ${MAX_SECONDS} s)`)
    frame = requestAnimationFrame(tick)
  }

  async function stop() {
    if (!recording) return
    cancelAnimationFrame(frame)
    const current = recording
    recording = null
    meter.style.width = '0'
    recordButton.textContent = '● Record'
    recordButton.classList.remove('recording')
    const blob = await current.stop()
    await send(async () => toWav(blob))
  }

  async function send(getAudio: () => Promise<Blob>) {
    const bpm = Number($<HTMLInputElement>('.bpm').value) || 100
    const title = $<HTMLInputElement>('.title').value.trim() || 'My melody'
    setBusy(true)
    showMessage('Listening to your take…')
    try {
      const audio = await getAudio()
      const result = await transcribe(audio, { save: true, title, bpm })
      if (!result.song || result.played.length === 0) {
        showMessage('No notes were heard. Try again a bit louder or closer to the mic.', true)
        return
      }
      showMessage(`Heard ${result.played.length} notes in ${result.durationSeconds.toFixed(1)} s – saved as “${result.song.title}”.`)
      await onSongCreated(result.song)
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

  recordButton.addEventListener('click', () => void (recording ? stop() : start()))
  fileInput.addEventListener('change', () => {
    const file = fileInput.files?.[0]
    fileInput.value = ''
    if (!file) return
    const titleInput = $<HTMLInputElement>('.title')
    if (titleInput.value === 'My melody') titleInput.value = file.name.replace(/\.[^.]*$/, '').slice(0, 100)
    void send(async () => (await prepareUpload(file)).blob)
  })

  return {
    element: root,
    /** Stops a running recording without sending it (e.g. when switching tabs). */
    cancel() {
      if (!recording) return
      cancelAnimationFrame(frame)
      recording.cancel()
      recording = null
      meter.style.width = '0'
      recordButton.textContent = '● Record'
      recordButton.classList.remove('recording')
      showMessage('Recording cancelled.')
    },
  }
}
