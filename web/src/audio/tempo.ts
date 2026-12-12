import type { TempoChange } from '../api/types'

/**
 * Beat <-> seconds conversion over a tempo map.
 *
 * `rate` scales playback speed: 0.5 = half speed, every tempo halved.
 * Tempo changes must be sorted by beat and start at beat 0.
 */

interface Segment {
  beat: number
  seconds: number
  secondsPerBeat: number
}

function segments(tempoChanges: TempoChange[], rate: number): Segment[] {
  const changes = tempoChanges.length > 0 ? tempoChanges : [{ beat: 0, bpm: 120 }]
  const result: Segment[] = []
  let seconds = 0
  for (let i = 0; i < changes.length; i++) {
    const secondsPerBeat = 60 / (changes[i].bpm * rate)
    if (i > 0) seconds += (changes[i].beat - changes[i - 1].beat) * result[i - 1].secondsPerBeat
    result.push({ beat: changes[i].beat, seconds, secondsPerBeat })
  }
  return result
}

export function beatToSeconds(beat: number, tempoChanges: TempoChange[], rate = 1): number {
  const segs = segments(tempoChanges, rate)
  let seg = segs[0]
  for (const s of segs) if (s.beat <= beat) seg = s
  return seg.seconds + (beat - seg.beat) * seg.secondsPerBeat
}

export function secondsToBeat(seconds: number, tempoChanges: TempoChange[], rate = 1): number {
  const segs = segments(tempoChanges, rate)
  let seg = segs[0]
  for (const s of segs) if (s.seconds <= seconds) seg = s
  return seg.beat + (seconds - seg.seconds) / seg.secondsPerBeat
}

/** Tempo in effect at a beat (before applying rate). */
export function bpmAt(beat: number, tempoChanges: TempoChange[]): number {
  let bpm = tempoChanges[0]?.bpm ?? 120
  for (const change of tempoChanges) if (change.beat <= beat) bpm = change.bpm
  return bpm
}
