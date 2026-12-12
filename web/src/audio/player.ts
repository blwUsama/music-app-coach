import * as Tone from 'tone'
import type { Song } from '../api/types'
import { beatToSeconds, secondsToBeat } from './tempo'

export type Waveform = 'sine' | 'triangle' | 'sawtooth' | 'square'
export type PlayerState = 'stopped' | 'playing'

/**
 * Plays a Song through Tone.js.
 *
 * Notes are scheduled in seconds on the Transport, computed from the song's
 * tempo map and the playback `rate`, so tempo changes inside a song just work.
 */
export function createPlayer() {
  const transport = Tone.getTransport()
  const synth = new Tone.PolySynth(Tone.Synth, {
    oscillator: { type: 'triangle' },
    envelope: { attack: 0.01, decay: 0.15, sustain: 0.55, release: 0.3 },
  }).toDestination()
  synth.volume.value = -10

  let song: Song | null = null
  let rate = 1
  let state: PlayerState = 'stopped'
  const listeners = new Set<(state: PlayerState) => void>()

  function setState(next: PlayerState) {
    state = next
    listeners.forEach((listener) => listener(state))
  }

  function endBeat(s: Song) {
    return s.notes.reduce((end, n) => Math.max(end, n.start + n.duration), 0)
  }

  function schedule(s: Song, fromBeat: number) {
    transport.cancel()
    const tempo = s.tempoChanges
    for (const note of s.notes) {
      if (note.start < fromBeat - 1e-9) continue
      const startSec = beatToSeconds(note.start, tempo, rate)
      const durationSec = beatToSeconds(note.start + note.duration, tempo, rate) - startSec
      const frequency = Tone.Frequency(note.pitch, 'midi').toFrequency()
      transport.schedule((time) => {
        synth.triggerAttackRelease(frequency, durationSec, time, note.velocity)
      }, startSec)
    }
    // Stop shortly after the last note's release.
    transport.schedule((time) => {
      Tone.getDraw().schedule(() => stop(), time)
    }, beatToSeconds(endBeat(s), tempo, rate) + 0.4)
    transport.seconds = beatToSeconds(fromBeat, tempo, rate)
  }

  return {
    get state() {
      return state
    },

    load(next: Song) {
      stop()
      song = next
    },

    /** Must be called from a user gesture the first time (browser autoplay rules). */
    async play(fromBeat = 0) {
      if (!song) return
      await Tone.start()
      transport.stop()
      schedule(song, fromBeat)
      transport.start()
      setState('playing')
    },

    stop,

    /** Current position in beats, as heard (excludes Tone's scheduling look-ahead). */
    currentBeat(): number {
      if (!song || state !== 'playing') return 0
      const seconds = transport.getSecondsAtTime(Tone.immediate())
      return secondsToBeat(Math.max(0, seconds), song.tempoChanges, rate)
    },

    get rate() {
      return rate
    },

    /** 1 = written tempo. Restarts from the current beat if playing. */
    setRate(next: number) {
      const beat = this.currentBeat()
      rate = next
      if (state === 'playing') void this.play(beat)
    },

    setWaveform(type: Waveform) {
      synth.set({ oscillator: { type } })
    },

    onStateChange(listener: (state: PlayerState) => void) {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
  }

  function stop() {
    transport.stop()
    transport.cancel()
    synth.releaseAll()
    if (state !== 'stopped') setState('stopped')
  }
}

export type Player = ReturnType<typeof createPlayer>
