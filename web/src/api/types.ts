// Mirrors docs/note-format.md. Positions and lengths are in beats (quarter notes).

export interface SongSummary {
  id: string
  title: string
}

export interface TimeSignature {
  numerator: number
  denominator: number
}

export interface TempoChange {
  beat: number
  bpm: number
}

export interface SongNote {
  /** MIDI note number, 60 = C4. */
  pitch: number
  start: number
  duration: number
  /** 0–1 */
  velocity: number
}

export interface Song {
  id: string
  title: string
  bpm: number
  timeSignature: TimeSignature
  /** Sorted by beat; always starts at beat 0. */
  tempoChanges: TempoChange[]
  notes: SongNote[]
}
