import { describe, expect, it } from 'vitest'
import type { Song } from '../api/types'
import type { CoachResult } from './api'
import { barCells, mistakes } from './coachView'

// Two bars of 4/4, quarter notes C D E F | G A B C.
const song = {
  id: 's', title: 'S', bpm: 120,
  timeSignature: { numerator: 4, denominator: 4 },
  tempoChanges: [{ beat: 0, bpm: 120 }],
  notes: [60, 62, 64, 65, 67, 69, 71, 72].map((pitch, i) => ({ pitch, start: i, duration: 1, velocity: 0.8 })),
} as unknown as Song

function result(events: CoachResult['events'], played: CoachResult['played'], keyShift = 0): CoachResult {
  return {
    songId: 's', mode: 'hum', keyShift, events, played,
    summary: { score: 50, noteAccuracy: 0.5, timingAccuracy: 1, counts: {} as never },
    tempo: { points: [], bars: [], steadiness: 0, drift: [], dips: [] },
    tips: [],
  }
}

const ok = (target: number, played = target) =>
  ({ type: 'match', target, played, pitch: 'correct', timing: 'on-time', offsetMs: 0, length: 'ok' }) as const

describe('coach view', () => {
  const played = song.notes.map((n, i) => ({ pitch: n.pitch, time: i / 2, duration: 0.4, velocity: 0.8, beat: n.start }))

  it('colours each bar by its worst mistake', () => {
    const events: CoachResult['events'] = [ok(0), ok(1), ok(2), ok(3), { type: 'missed', target: 4 }, ok(5), ok(6), ok(7)]
    expect(barCells(result(events, played), song).map((c) => [c.severity, c.mistakes])).toEqual([['good', 0], ['bad', 1]])
  })

  it('names the note sung, before the hum-mode key shift', () => {
    const shifted = played.map((p) => ({ ...p }))
    shifted[1] = { ...shifted[1], pitch: 63 } // heard 61 (C♯4), shifted +2 → D♯4
    const events: CoachResult['events'] = [ok(0), { ...ok(1), pitch: 'wrong' }, { type: 'missed', target: 5 }]
    const list = mistakes(result(events, shifted, 2), song)
    expect(list.map((m) => [m.bar, m.text])).toEqual([[1, 'sang C♯4 instead of D4'], [2, 'missed A4']])
  })
})
