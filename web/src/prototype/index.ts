// Layers 2–5 UI (piano roll, editing, hum-to-notes, practice coach).
//
// Self-contained prototype: everything lives in src/prototype/, and main.ts
// only calls mountPrototype() and setSong(). Delete this folder and those
// lines (marked PROTOTYPE in main.ts) to go back to the Layer 1 client.
import * as Tone from 'tone'
import { fetchSongs } from '../api/client'
import type { Song, SongNote } from '../api/types'
import type { Player } from '../audio/player'
import type { createSongList } from '../ui/songList'
import { deleteSong, saveSong, saveSongAsNew } from './api'
import { createEditPanel } from './editPanel'
import { createHumPanel } from './humPanel'
import { createLobbyPanel } from './lobbyPanel'
import { createPianoRoll } from './pianoRoll'
import { createPracticePanel } from './practicePanel'
import './prototype.css'

type Tab = 'edit' | 'practice' | 'hum' | 'lobby'

export interface PrototypeOptions {
  player: Player
  /** Where to put the piano roll and panels. */
  container: HTMLElement
  songList: ReturnType<typeof createSongList>
  /** main.ts's loader: fetches a song, loads it into the player, calls setSong(). */
  loadSong(id: string): Promise<void>
}

export function mountPrototype({ player, container, songList, loadSong }: PrototypeOptions) {
  // ---------- song state with undo ----------
  let saved: Song | null = null // as stored on the server
  let current: Song | null = null // working copy shown and played
  let undoStack: SongNote[][] = []
  let redoStack: SongNote[][] = []

  const isDirty = () => !!saved && !!current && JSON.stringify(saved.notes) !== JSON.stringify(current.notes)

  // Short preview sound for editing, separate from the song player.
  const previewSynth = new Tone.Synth({
    oscillator: { type: 'triangle' },
    envelope: { attack: 0.005, decay: 0.1, sustain: 0.3, release: 0.2 },
  }).toDestination()
  previewSynth.volume.value = -12
  function preview(pitch: number) {
    void Tone.start().then(() => previewSynth.triggerAttackRelease(Tone.Frequency(pitch, 'midi').toFrequency(), 0.18))
  }

  // Held notes get their own synth with a full sustain, so a long press really sounds long.
  const holdSynth = new Tone.Synth({
    oscillator: { type: 'triangle' },
    envelope: { attack: 0.01, decay: 0.1, sustain: 0.8, release: 0.3 },
  }).toDestination()
  holdSynth.volume.value = -10
  function hold(pitch: number) {
    void Tone.start().then(() => holdSynth.triggerAttack(Tone.Frequency(pitch, 'midi').toFrequency()))
  }
  function release() {
    holdSynth.triggerRelease()
  }

  const roll = createPianoRoll({
    player,
    preview,
    hold,
    release,
    onCommit(notes) {
      if (!current) return
      undoStack.push(current.notes)
      redoStack = []
      applyNotes(notes)
    },
  })

  function applyNotes(notes: SongNote[]) {
    if (!current) return
    current = { ...current, notes }
    player.load(current)
    roll.setSong(current, true)
    if (roll.hasOverlay) practice.reset() // verdicts point at old note indexes
    updateEditPanel()
  }

  const edit = createEditPanel(roll, {
    undo() {
      const previous = undoStack.pop()
      if (!previous || !current) return
      redoStack.push(current.notes)
      applyNotes(previous)
    },
    redo() {
      const next = redoStack.pop()
      if (!next || !current) return
      undoStack.push(current.notes)
      applyNotes(next)
    },
    revert() {
      if (!saved) return
      undoStack.push(current!.notes)
      redoStack = []
      applyNotes(saved.notes.map((n) => ({ ...n })))
    },
    async save() {
      if (!current) return
      const stored = await saveSong(current)
      setSaved(stored, true)
    },
    async saveAsNew(title) {
      if (!current) return
      const stored = await saveSongAsNew({ ...current, title })
      await refreshSongList(stored.id)
      await loadSong(stored.id)
    },
    async deleteSong() {
      if (!current) return ''
      const { id, title } = current
      const restored = await deleteSong(id)
      const songs = await fetchSongs()
      const next = restored ? id : songs[0]?.id
      songList.render(songs)
      if (next) {
        songList.select(next)
        await loadSong(next)
      }
      return restored ? `Your edits to “${title}” were deleted; the original is back.` : `Deleted “${title}”.`
    },
  })

  function updateEditPanel() {
    edit.update({
      canUndo: undoStack.length > 0,
      canRedo: redoStack.length > 0,
      dirty: isDirty(),
      title: current?.title ?? '',
    })
  }

  /** Adopts the server's copy. keepHistory keeps undo after a save of the same song. */
  function setSaved(song: Song, keepHistory: boolean) {
    saved = song
    current = { ...song, notes: song.notes.map((n) => ({ ...n })) }
    if (!keepHistory) {
      undoStack = []
      redoStack = []
    }
    player.load(current)
    roll.setSong(current, keepHistory)
    updateEditPanel()
  }

  const practice = createPracticePanel({
    player,
    savedSong: () => (isDirty() ? null : saved),
    onResult(result, rate) {
      roll.setOverlay(result ? { result, rate } : null)
    },
    // The lobby panel is created below; these run only after a take, long after both exist.
    lobbySession: () => lobby.session(),
    onLobby: (next) => lobby.update(next),
    onGuide: (beatNow) => roll.setGuide(beatNow),
  })

  const hum = createHumPanel(async (song) => {
    await refreshSongList(song.id)
    await loadSong(song.id)
    selectTab('edit')
  })

  const lobby = createLobbyPanel({
    currentSongId: () => current?.id ?? null,
    loadSong: async (id) => {
      songList.select(id)
      await loadSong(id)
    },
    goRecord: () => selectTab('practice'),
  })

  async function refreshSongList(selectId: string) {
    songList.render(await fetchSongs())
    songList.select(selectId)
  }

  // ---------- layout ----------
  const root = document.createElement('div')
  root.className = 'prototype'
  root.innerHTML = `
    <div class="proto-tabs" role="tablist">
      <button role="tab" data-tab="edit">Edit notes</button>
      <button role="tab" data-tab="practice">Practice &amp; coach</button>
      <button role="tab" data-tab="hum">Hum a melody</button>
      <button role="tab" data-tab="lobby">Hum-off lobby</button>
    </div>
  `
  root.append(roll.element, edit.element, practice.element, hum.element, lobby.element)
  container.append(root)

  const panels: Record<Tab, HTMLElement> = { edit: edit.element, practice: practice.element, hum: hum.element, lobby: lobby.element }
  let tab: Tab = 'edit'
  function selectTab(next: Tab) {
    if (tab === 'hum' && next !== 'hum') hum.cancel()
    tab = next
    root.querySelectorAll<HTMLButtonElement>('[data-tab]').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.tab === next)))
    for (const [name, panel] of Object.entries(panels)) panel.hidden = name !== next
    roll.setEditable(next === 'edit')
    if (next === 'practice') practice.refresh()
  }
  root.querySelectorAll<HTMLButtonElement>('[data-tab]').forEach((b) =>
    b.addEventListener('click', () => selectTab(b.dataset.tab as Tab)),
  )
  selectTab('edit')

  // Undo/redo shortcuts while editing (not while typing in a field).
  window.addEventListener('keydown', (event) => {
    if (tab !== 'edit' || !(event.ctrlKey || event.metaKey)) return
    if ((event.target as HTMLElement).closest('input, select, textarea')) return
    const key = event.key.toLowerCase()
    if (key === 'z' && !event.shiftKey) {
      event.preventDefault()
      root.querySelector<HTMLButtonElement>('.undo')!.click()
    } else if (key === 'y' || (key === 'z' && event.shiftKey)) {
      event.preventDefault()
      root.querySelector<HTMLButtonElement>('.redo')!.click()
    }
  })

  window.addEventListener('beforeunload', (event) => {
    if (isDirty()) event.preventDefault()
  })

  return {
    /** Call whenever main.ts loads a song. */
    setSong(song: Song) {
      practice.reset()
      edit.clearMessage()
      setSaved(song, false)
    },
  }
}
