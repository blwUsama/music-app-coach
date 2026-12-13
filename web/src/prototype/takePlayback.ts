// Listen back after a take: the recording, the notes the app heard, or both at once.
// The point is to check the app by ear instead of trusting it.
import * as Tone from 'tone'

export interface HeardNote {
  pitch: number
  /** Seconds from the start of the recording. */
  time: number
  duration: number
}

/** The app's notes play a little quieter than the voice, so both stay audible together. */
const HEARD_VOLUME_DB = -8

export function createTakePlayback() {
  const audio = new Audio()
  let url = ''
  let heard: HeardNote[] = []
  let synth: Tone.PolySynth | null = null
  let onEnd: (() => void) | null = null
  let endTimer = 0

  function stopNotes() {
    synth?.releaseAll()
    synth?.dispose()
    synth = null
  }

  function stop() {
    audio.pause()
    stopNotes()
    window.clearTimeout(endTimer)
    onEnd?.()
  }

  async function playNotes() {
    await Tone.start()
    stopNotes()
    synth = new Tone.PolySynth(Tone.Synth, {
      oscillator: { type: 'triangle' },
      envelope: { attack: 0.01, decay: 0.1, sustain: 0.7, release: 0.1 },
    }).toDestination()
    synth.volume.value = HEARD_VOLUME_DB
    const t0 = Tone.now() + 0.05
    for (const n of heard) {
      synth.triggerAttackRelease(Tone.Frequency(n.pitch, 'midi').toFrequency(), Math.max(0.05, n.duration), t0 + n.time)
    }
    const end = heard.reduce((m, n) => Math.max(m, n.time + n.duration), 0)
    endTimer = window.setTimeout(stop, (end + 0.5) * 1000)
  }

  audio.addEventListener('ended', () => {
    if (!synth) stop()
  })

  return {
    /** Keeps the take for playback; replaces the previous one. */
    setTake(recording: Blob, notes: HeardNote[]) {
      stop()
      if (url) URL.revokeObjectURL(url)
      url = URL.createObjectURL(recording)
      audio.src = url
      heard = notes
    },
    async play(what: 'recording' | 'heard' | 'both') {
      stop()
      if (what !== 'heard') {
        audio.currentTime = 0
        await audio.play()
      }
      if (what !== 'recording') await playNotes()
    },
    stop,
    /** Called when playback stops, by itself or by stop(). */
    onEnd(callback: () => void) {
      onEnd = callback
    },
  }
}
