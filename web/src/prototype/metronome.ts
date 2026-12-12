import * as Tone from 'tone'

/**
 * Count-in and click track, scheduled straight on the audio clock (not the
 * Transport, which the song player owns). A noise click, so the transcriber
 * doesn't hear it as a pitched note if it leaks into the mic.
 */
export function createMetronome() {
  const click = new Tone.NoiseSynth({
    noise: { type: 'white' },
    envelope: { attack: 0.001, decay: 0.03, sustain: 0 },
  }).toDestination()
  click.volume.value = -14
  const accent = new Tone.NoiseSynth({
    noise: { type: 'pink' },
    envelope: { attack: 0.001, decay: 0.05, sustain: 0 },
  }).toDestination()
  accent.volume.value = -8

  let timer = 0

  return {
    /**
     * Starts clicking `leadSeconds` from now. Returns the performance.now()
     * time of the first click. Keeps going until stop() if `forever`.
     */
    start(secondsPerBeat: number, beatsPerBar: number, countInBeats: number, forever: boolean, leadSeconds = 0.15) {
      this.stop()
      const firstAudio = Tone.immediate() + leadSeconds
      const firstPerf = performance.now() + leadSeconds * 1000
      let next = 0
      const scheduleAhead = () => {
        const horizon = Tone.immediate() + 0.3
        while (firstAudio + next * secondsPerBeat < horizon && (forever || next < countInBeats)) {
          const synth = next % beatsPerBar === 0 ? accent : click
          synth.triggerAttackRelease(0.03, firstAudio + next * secondsPerBeat)
          next++
        }
        if (!forever && next >= countInBeats) window.clearInterval(timer)
      }
      scheduleAhead()
      timer = window.setInterval(scheduleAhead, 80)
      return firstPerf
    },

    stop() {
      window.clearInterval(timer)
    },
  }
}
