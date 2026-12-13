// Calls for the hum-off lobby (api/Hackstage.Api/Lobby). Rooms live in the API's memory.
import { API_URL } from '../config'
import type { CoachMode, CoachResult } from './api'

export interface LobbyPlayer {
  name: string
  /** Best score so far; null until the first take. */
  best: number | null
  takes: number
  /** 1 = winning; equal scores share a rank. Null until the first take. */
  rank: number | null
}

export interface Lobby {
  code: string
  songId: string
  mode: CoachMode
  players: LobbyPlayer[]
}

async function call<T>(method: string, path: string, body?: BodyInit, json = false): Promise<T> {
  let response: Response
  try {
    response = await fetch(API_URL + path, { method, body, headers: json ? { 'Content-Type': 'application/json' } : undefined })
  } catch {
    throw new Error(`Can't reach the API at ${API_URL}. Is it running?`)
  }
  if (response.status === 404) throw new Error('No lobby with that code. Check the letters.')
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}))
    throw new Error(
      problem.errors ? Object.values(problem.errors as Record<string, string[]>).flat().join(' ') : problem.error ?? problem.title ?? `Request failed (${response.status}).`,
    )
  }
  return (await response.json()) as T
}

export const createLobby = (songId: string, mode: CoachMode = 'hum') =>
  call<Lobby>('POST', '/lobbies', JSON.stringify({ songId, mode }), true)

export const getLobby = (code: string) => call<Lobby>('GET', `/lobbies/${encodeURIComponent(code)}`)

export const joinLobby = (code: string, name: string) =>
  call<{ playerId: string; name: string; lobby: Lobby }>('POST', `/lobbies/${encodeURIComponent(code)}/players`, JSON.stringify({ name }), true)

export function submitLobbyTake(
  code: string,
  audio: Blob,
  fileName: string,
  options: { playerId: string; startSeconds: number; rate: number; latencyMs: number },
) {
  const form = new FormData()
  form.append('file', audio, fileName)
  form.append('playerId', options.playerId)
  form.append('startSeconds', String(options.startSeconds))
  form.append('rate', String(options.rate))
  form.append('latencyMs', String(options.latencyMs))
  return call<{ result: CoachResult; lobby: Lobby }>('POST', `/lobbies/${encodeURIComponent(code)}/takes`, form)
}
