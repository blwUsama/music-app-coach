import { describe, expect, it } from 'vitest'
import { barBeat, beatsPerBar, intonation, isBlackKey, noteName, pitchRange, snapTo, sortNotes } from './notes'
import { encodeWav } from './wav'

describe('encodeWav', () => {
  it('writes a 44-byte PCM header and 16-bit mono samples', () => {
    const wav = encodeWav(new Float32Array([0, 1, -1, 0.5, 2]), 22050)
    const view = new DataView(wav)
    const ascii = (at: number) => String.fromCharCode(...new Uint8Array(wav, at, 4))
    expect(wav.byteLength).toBe(44 + 5 * 2)
    expect(ascii(0)).toBe('RIFF')
    expect(ascii(8)).toBe('WAVE')
    expect(ascii(36)).toBe('data')
    expect(view.getUint32(4, true)).toBe(36 + 10)
    expect(view.getUint16(22, true)).toBe(1) // mono
    expect(view.getUint32(24, true)).toBe(22050)
    expect(view.getUint16(34, true)).toBe(16)
    expect(view.getUint32(40, true)).toBe(10)
    expect(view.getInt16(44, true)).toBe(0)
    expect(view.getInt16(46, true)).toBe(32767)
    expect(view.getInt16(48, true)).toBe(-32768)
    expect(view.getInt16(52, true)).toBe(32767) // clipped
  })
})

describe('note helpers', () => {
  it('names pitches', () => {
    expect(noteName(60)).toBe('C4')
    expect(noteName(69)).toBe('A4')
    expect(noteName(61)).toBe('C♯4')
    expect(isBlackKey(61)).toBe(true)
    expect(isBlackKey(64)).toBe(false)
  })

  it('counts bars in quarter notes', () => {
    expect(beatsPerBar({ numerator: 4, denominator: 4 })).toBe(4)
    expect(beatsPerBar({ numerator: 6, denominator: 8 })).toBe(3)
    expect(barBeat(0, { numerator: 4, denominator: 4 })).toBe('bar 1, beat 1')
    expect(barBeat(5.5, { numerator: 4, denominator: 4 })).toBe('bar 2, beat 2')
    expect(barBeat(3, { numerator: 3, denominator: 4 })).toBe('bar 2, beat 1')
  })

  it('shows at least two octaves around the notes', () => {
    const { lo, hi } = pitchRange([60, 64])
    expect(hi - lo + 1).toBeGreaterThanOrEqual(24)
    expect(lo).toBeLessThanOrEqual(58)
    expect(hi).toBeGreaterThanOrEqual(66)
    expect(pitchRange([])).toEqual({ lo: 55, hi: 79 })
    expect(pitchRange([21]).lo).toBe(21)
  })

  it('sorts by start then pitch and snaps', () => {
    const n = (pitch: number, start: number) => ({ pitch, start, duration: 1, velocity: 1 })
    expect(sortNotes([n(64, 1), n(62, 0), n(60, 1)]).map((x) => x.pitch)).toEqual([62, 60, 64])
    expect(snapTo(1.3, 0.5)).toBe(1.5)
    expect(snapTo(-0.2, 0.25)).toBe(-0.25)
  })
})

describe('intonation', () => {
  it('is in tune within 20 cents, otherwise says which way', () => {
    expect(intonation(-12)).toEqual({ inTune: true, text: 'in tune' })
    expect(intonation(-34.6)).toEqual({ inTune: false, text: '35 cents flat' })
    expect(intonation(27)).toEqual({ inTune: false, text: '27 cents sharp' })
  })
  it('is unknown when the transcriber did not measure it', () => {
    expect(intonation(undefined)).toBeNull()
  })
})
