// Small pure helpers shared by the prototype UI (unit-tested in notes.test.ts).
import type { SongNote, TimeSignature } from '../api/types'

const NAMES = ['C', 'C♯', 'D', 'D♯', 'E', 'F', 'F♯', 'G', 'G♯', 'A', 'A♯', 'B']

/** 60 → "C4" */
export function noteName(pitch: number): string {
  return NAMES[((pitch % 12) + 12) % 12] + (Math.floor(pitch / 12) - 1)
}

export const isBlackKey = (pitch: number) => [1, 3, 6, 8, 10].includes(((pitch % 12) + 12) % 12)

/** Beats per bar, in quarter notes (6/8 → 3). */
export const beatsPerBar = (ts: TimeSignature) => (ts.numerator * 4) / ts.denominator

/** "bar 3, beat 2" (both 1-based). */
export function barBeat(beat: number, ts: TimeSignature): string {
  const perBar = beatsPerBar(ts)
  const bar = Math.floor(beat / perBar + 1e-6)
  const inBar = Math.floor(beat - bar * perBar + 1e-6)
  return `bar ${bar + 1}, beat ${inBar + 1}`
}

/** Pitch range to show: the notes ±2 semitones, at least two octaves, within the piano. */
export function pitchRange(pitches: number[]): { lo: number; hi: number } {
  let lo = pitches.length ? Math.min(...pitches) - 2 : 55
  let hi = pitches.length ? Math.max(...pitches) + 2 : 79
  while (hi - lo + 1 < 24) {
    if (lo > 21) lo--
    if (hi - lo + 1 < 24 && hi < 108) hi++
  }
  return { lo: Math.max(21, lo), hi: Math.min(108, hi) }
}

/** Sorted by start, then pitch – the order the API stores. */
export function sortNotes(notes: SongNote[]): SongNote[] {
  return [...notes].sort((a, b) => a.start - b.start || a.pitch - b.pitch)
}

export const snapTo = (value: number, step: number) => Math.round(value / step) * step

/** Within this many cents of the note counts as in tune (a trained ear hears ~10–20). */
export const IN_TUNE_CENTS = 20

/** How a sung note sat against its pitch, for colour and the status line. */
export function intonation(centsOff: number | undefined): { inTune: boolean; text: string } | null {
  if (centsOff === undefined || centsOff === null || !Number.isFinite(centsOff)) return null
  const cents = Math.round(centsOff)
  if (Math.abs(cents) <= IN_TUNE_CENTS) return { inTune: true, text: 'in tune' }
  return { inTune: false, text: `${Math.abs(cents)} cents ${cents < 0 ? 'flat' : 'sharp'}` }
}
