// API calls and types for layers 3–5 (editing, transcription, coach).
// Mirrors docs/note-format.md and docs/coach-result.md.
import { API_URL } from '../config'
import { ApiError } from '../api/client'
import type { Song, SongNote, TempoChange, TimeSignature } from '../api/types'

export interface PlayedNote {
  pitch: number
  /** Seconds from the start of the recording. */
  time: number
  duration: number
  velocity: number
  /** Cents from `pitch` after the singer's overall tuning offset (−30 = flat). pyin engine only. */
  centsOff?: number
  /** 0–1: how sure the transcriber is this is a real, steady note. pyin engine only. */
  confidence?: number
}

export interface TranscribeResponse {
  played: PlayedNote[]
  durationSeconds: number
  song: Song | null
}

export type CoachMode = 'strict' | 'jam' | 'hum'

export interface CoachCounts {
  correct: number
  wrongPitch: number
  wrongOctave: number
  missed: number
  extra: number
  early: number
  late: number
  tooShort: number
  tooLong: number
  /** Hum mode only: a semitone off, half credit. */
  close?: number
}

export type CoachEvent =
  | {
      type: 'match'
      target: number
      played: number
      pitch: 'correct' | 'wrong' | 'octave' | 'close'
      timing: 'on-time' | 'early' | 'late'
      offsetMs: number
      length: 'ok' | 'short' | 'long'
    }
  | { type: 'missed'; target: number }
  | { type: 'extra'; played: number }

export interface TempoPoint {
  beat: number
  bpm: number
  targetBpm: number
}

export interface CoachResult {
  songId: string
  mode: CoachMode
  summary: { score: number; noteAccuracy: number; timingAccuracy: number; counts: CoachCounts }
  events: CoachEvent[]
  played: (PlayedNote & { beat: number })[]
  /** Semitones added to the take before judging (hum mode sings in your own key). */
  keyShift?: number
  tempo: {
    points: TempoPoint[]
    bars: (TempoPoint & { bar: number })[]
    steadiness: number
    drift: { beat: number; bpmPerBar: number }[]
    dips: { beat: number; bpm: number; targetBpm: number; cause: 'missed-note' | 'hesitation' }[]
  }
  tips: string[]
}

/** What POST/PUT /songs accept. */
export interface SongInput {
  title: string
  bpm: number
  timeSignature: TimeSignature
  tempoChanges: TempoChange[]
  notes: SongNote[]
}

async function send<T>(method: string, path: string, body: BodyInit, json = false): Promise<T> {
  let response: Response
  try {
    response = await fetch(API_URL + path, {
      method,
      body,
      headers: json ? { 'Content-Type': 'application/json' } : undefined,
    })
  } catch {
    throw new ApiError(0, `Can't reach the API at ${API_URL}. Is it running?`)
  }
  if (!response.ok) throw new ApiError(response.status, await problemMessage(response, path))
  return (await response.json()) as T
}

/** Turns an ASP.NET ProblemDetails / ValidationProblem body into one readable line. */
async function problemMessage(response: Response, path: string): Promise<string> {
  try {
    const problem = (await response.json()) as { title?: string; detail?: string; errors?: Record<string, string[]> }
    if (problem.errors) return Object.values(problem.errors).flat().join(' ')
    if (problem.detail) return problem.detail
    if (problem.title) return problem.title
  } catch {
    /* not JSON */
  }
  if (response.status === 503) return 'The transcriber is not running (or still warming up).'
  return `${path} failed: ${response.status}`
}

function toInput(song: Song): SongInput {
  const { title, bpm, timeSignature, tempoChanges, notes } = song
  return { title, bpm, timeSignature, tempoChanges, notes }
}

/** Overwrites a song. Returns the song as stored (positions rounded to MIDI ticks). */
export const saveSong = (song: Song) =>
  send<Song>('PUT', `/songs/${encodeURIComponent(song.id)}`, JSON.stringify(toInput(song)), true)

/** Saves a copy under a new id made from the title. */
export const saveSongAsNew = (song: Song) => send<Song>('POST', '/songs', JSON.stringify(toInput(song)), true)

/**
 * Deletes a saved song. Returns the original when the deleted song was an edited
 * copy of a built-in one (which then shows again), otherwise null.
 */
export async function deleteSong(id: string): Promise<Song | null> {
  let response: Response
  try {
    response = await fetch(`${API_URL}/songs/${encodeURIComponent(id)}`, { method: 'DELETE' })
  } catch {
    throw new ApiError(0, `Can't reach the API at ${API_URL}. Is it running?`)
  }
  if (response.status === 405) throw new ApiError(405, 'The API is too old to delete songs. Restart it.')
  if (!response.ok) throw new ApiError(response.status, await problemMessage(response, `/songs/${id}`))
  return response.status === 204 ? null : ((await response.json()) as Song)
}

export function transcribe(wav: Blob, options: { save: boolean; title: string; bpm: number }) {
  const form = new FormData()
  form.append('file', wav, 'take.wav')
  form.append('save', String(options.save))
  form.append('title', options.title)
  form.append('bpm', String(options.bpm))
  return send<TranscribeResponse>('POST', '/transcribe', form)
}

export interface CoachTakeOptions {
  songId: string
  startSeconds: number
  rate: number
  mode: CoachMode
  latencyMs: number
}

export function coachTake(audio: Blob, fileName: string, options: CoachTakeOptions) {
  const form = new FormData()
  form.append('file', audio, fileName)
  form.append('songId', options.songId)
  form.append('startSeconds', String(options.startSeconds))
  form.append('rate', String(options.rate))
  form.append('mode', options.mode)
  form.append('latencyMs', String(options.latencyMs))
  return send<CoachResult>('POST', '/coach/take', form)
}
