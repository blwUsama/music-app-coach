import { describe, expect, it } from 'vitest'
import { beatToSeconds, bpmAt, secondsToBeat } from './tempo'

const steady = [{ beat: 0, bpm: 120 }]
// Waltz seed: 120 BPM, 100 from beat 9, 80 from beat 12.
const ritardando = [
  { beat: 0, bpm: 120 },
  { beat: 9, bpm: 100 },
  { beat: 12, bpm: 80 },
]

describe('beatToSeconds', () => {
  it('uses a single tempo', () => {
    expect(beatToSeconds(0, steady)).toBe(0)
    expect(beatToSeconds(4, steady)).toBe(2)
  })

  it('accumulates across tempo changes', () => {
    // 9 beats at 0.5 s, 3 beats at 0.6 s, then 0.75 s per beat
    expect(beatToSeconds(9, ritardando)).toBeCloseTo(4.5)
    expect(beatToSeconds(12, ritardando)).toBeCloseTo(6.3)
    expect(beatToSeconds(14, ritardando)).toBeCloseTo(7.8)
  })

  it('scales with rate', () => {
    expect(beatToSeconds(4, steady, 0.5)).toBe(4)
  })

  it('defaults to 120 BPM with an empty tempo map', () => {
    expect(beatToSeconds(2, [])).toBe(1)
  })
})

describe('secondsToBeat', () => {
  it('inverts beatToSeconds', () => {
    for (const beat of [0, 3.25, 9, 10.5, 12, 17]) {
      expect(secondsToBeat(beatToSeconds(beat, ritardando, 0.8), ritardando, 0.8)).toBeCloseTo(beat)
    }
  })
})

describe('bpmAt', () => {
  it('returns the tempo in effect', () => {
    expect(bpmAt(0, ritardando)).toBe(120)
    expect(bpmAt(9, ritardando)).toBe(100)
    expect(bpmAt(20, ritardando)).toBe(80)
  })
})
