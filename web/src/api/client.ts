import { API_URL } from '../config'
import type { Song, SongSummary } from './types'

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function getJson<T>(path: string): Promise<T> {
  let response: Response
  try {
    response = await fetch(API_URL + path)
  } catch {
    throw new ApiError(0, `Can't reach the API at ${API_URL}. Is it running?`)
  }
  if (!response.ok) throw new ApiError(response.status, `${path} failed: ${response.status}`)
  return (await response.json()) as T
}

export const fetchSongs = () => getJson<SongSummary[]>('/songs')

export const fetchSong = (id: string) => getJson<Song>(`/songs/${encodeURIComponent(id)}`)

export const songMidiUrl = (id: string) => `${API_URL}/songs/${encodeURIComponent(id)}/midi`
