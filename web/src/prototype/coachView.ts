// Turns a coach result into what the results card draws: one cell per bar and a list of mistakes in words.
import type { Song } from '../api/types'
import type { CoachEvent, CoachResult } from './api'
import { beatsPerBar, noteName } from './notes'

export type Severity = 'good' | 'warn' | 'bad' | 'empty'

export interface BarCell {
  bar: number
  severity: Severity
  /** Wrong, missed and extra notes in this bar: the number shown in the cell. */
  mistakes: number
}

export interface Mistake {
  bar: number
  severity: Exclude<Severity, 'good' | 'empty'>
  text: string
}

/** The longest mistake list the card shows; more than this reads as noise, the strip shows the rest. */
export const MAX_MISTAKES = 8

const RANK: Record<Severity, number> = { empty: 0, good: 1, warn: 2, bad: 3 }

function severityOf(event: CoachEvent, mode: CoachResult['mode']): Severity {
  if (event.type === 'missed') return 'bad'
  if (event.type === 'extra') return 'warn'
  if (event.pitch === 'wrong') return 'bad'
  // An octave off only counts in strict mode; elsewhere it's the same melody.
  if (event.pitch === 'octave') return mode === 'strict' ? 'bad' : 'good'
  if (event.pitch === 'close' || event.timing !== 'on-time' || event.length !== 'ok') return 'warn'
  return 'good'
}

/** Bar (1-based) of the event: the score note's bar, or where an extra note fell. */
function barOf(event: CoachEvent, result: CoachResult, song: Song): number {
  const perBar = beatsPerBar(song.timeSignature)
  const beat = event.type === 'extra' ? result.played[event.played]?.beat ?? 0 : song.notes[event.target].start
  return Math.max(1, Math.floor(beat / perBar) + 1)
}

export function barCells(result: CoachResult, song: Song): BarCell[] {
  const perBar = beatsPerBar(song.timeSignature)
  const lastBeat = song.notes.reduce((m, n) => Math.max(m, n.start + n.duration), 0)
  const bars = Math.max(1, Math.ceil(lastBeat / perBar - 1e-9))
  const cells: BarCell[] = Array.from({ length: bars }, (_, i) => ({ bar: i + 1, severity: 'empty', mistakes: 0 }))
  for (const event of result.events) {
    const cell = cells[Math.min(bars, barOf(event, result, song)) - 1]
    const severity = severityOf(event, result.mode)
    if (RANK[severity] > RANK[cell.severity]) cell.severity = severity
    if (severity === 'bad' || event.type === 'extra') cell.mistakes++
  }
  return cells
}

function describe(event: CoachEvent, result: CoachResult, song: Song): string | null {
  const shift = result.keyShift ?? 0
  // Name what the singer actually produced, before the hum-mode key shift.
  const sung = (played: number) => noteName((result.played[played]?.pitch ?? 0) - shift)
  if (event.type === 'missed') return `missed ${noteName(song.notes[event.target].pitch)}`
  if (event.type === 'extra') return `extra ${sung(event.played)} the song doesn't have`
  const want = noteName(song.notes[event.target].pitch)
  const parts: string[] = []
  if (event.pitch === 'wrong') parts.push(`sang ${sung(event.played)} instead of ${want}`)
  else if (event.pitch === 'close') parts.push(`${want} was a semitone off`)
  else if (event.pitch === 'octave' && result.mode === 'strict') parts.push(`${want} in the wrong octave`)
  if (event.timing !== 'on-time') parts.push(`${want} ${Math.abs(Math.round(event.offsetMs))} ms ${event.timing}`)
  else if (event.length !== 'ok' && parts.length === 0) parts.push(`${want} held too ${event.length}`)
  return parts.length ? parts.join(', ') : null
}

/** Mistakes in words, worst first and then in song order. */
export function mistakes(result: CoachResult, song: Song, max = MAX_MISTAKES): Mistake[] {
  const list: Mistake[] = []
  for (const event of result.events) {
    const severity = severityOf(event, result.mode)
    if (severity === 'good' || severity === 'empty') continue
    const text = describe(event, result, song)
    if (text) list.push({ bar: barOf(event, result, song), severity, text })
  }
  return list
    .map((m, i) => ({ m, i }))
    .sort((a, b) => RANK[b.m.severity] - RANK[a.m.severity] || a.i - b.i)
    .slice(0, max)
    .map(({ m }) => m)
}
