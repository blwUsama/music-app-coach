// Canvas piano roll: draws a song, a playhead, the coach overlay, and lets you edit notes.
import type { Song, SongNote } from '../api/types'
import type { Player } from '../audio/player'
import { bpmAt } from '../audio/tempo'
import type { CoachEvent, CoachResult } from './api'
import { barBeat, beatsPerBar, intonation, isBlackKey, noteName, pitchRange, snapTo, sortNotes } from './notes'

const KEYS_W = 52
const RULER_H = 22
const HEIGHT = 340
const EDGE_PX = 7

export interface Overlay {
  result: CoachResult
  rate: number
}

interface Drag {
  kind: 'move' | 'resize'
  note: SongNote
  orig: SongNote
  x: number
  y: number
  changed: boolean
}

export interface PianoRollOptions {
  player: Player
  /** Called when an edit is finished, with the new (sorted) notes. */
  onCommit(notes: SongNote[]): void
  /** Short sound when a note is picked or placed. */
  preview(pitch: number): void
  /** Sustained sound while a note or piano key is held down; release() ends it. */
  hold(pitch: number): void
  release(): void
}

export function createPianoRoll({ player, onCommit, preview, hold, release }: PianoRollOptions) {
  const root = document.createElement('section')
  root.className = 'piano-roll'
  root.innerHTML = `
    <div class="pr-frame">
      <canvas class="pr-keys"></canvas>
      <div class="pr-scroll"><canvas class="pr-grid" tabindex="0" aria-label="Piano roll"></canvas></div>
    </div>
    <p class="pr-status muted"></p>
  `
  const keysCanvas = root.querySelector<HTMLCanvasElement>('.pr-keys')!
  const scroller = root.querySelector<HTMLDivElement>('.pr-scroll')!
  const canvas = root.querySelector<HTMLCanvasElement>('.pr-grid')!
  const status = root.querySelector<HTMLParagraphElement>('.pr-status')!

  let song: Song | null = null
  let notes: SongNote[] = []
  let selected: SongNote | null = null
  let overlay: Overlay | null = null
  let targetEvents = new Map<number, CoachEvent>()
  let playedEvents = new Map<number, CoachEvent>()
  let editable = true
  let snap = 0.5
  let pxPerBeat = 48
  let range = { lo: 55, hi: 79 }
  let drag: Drag | null = null
  /** While recording: the beat the singer should be on now (negative during the count-in). */
  let guide: (() => number) | null = null
  let guideBeat = -Infinity
  let lastDuration = 1
  let hint = ''

  const css = getComputedStyle(document.documentElement)
  const color = (name: string) => css.getPropertyValue(name).trim()
  const C = {
    bg: color('--bg'),
    panel: color('--panel'),
    panel2: color('--panel-2'),
    line: color('--line'),
    text: color('--text'),
    muted: color('--muted'),
    accent: color('--accent'),
    good: color('--good'),
    bad: color('--bad'),
    warn: color('--warn'),
    extra: '#a78bfa',
  }

  // ---------- geometry ----------
  const rows = () => range.hi - range.lo + 1
  const rowH = () => (HEIGHT - RULER_H) / rows()
  const xOf = (beat: number) => beat * pxPerBeat
  const yOf = (pitch: number) => RULER_H + (range.hi - pitch) * rowH()
  const beatOf = (x: number) => x / pxPerBeat
  const pitchOf = (y: number) => range.hi - Math.floor((y - RULER_H) / rowH()) // row under the cursor
  const perBar = () => (song ? beatsPerBar(song.timeSignature) : 4)

  function totalBeats(): number {
    let end = notes.reduce((m, n) => Math.max(m, n.start + n.duration), 0)
    if (overlay) for (const p of overlay.result.played) end = Math.max(end, p.beat + 1)
    const bars = Math.ceil(end / perBar() + 1e-6) + 2 // room to add notes
    return Math.max(bars * perBar(), Math.ceil(scroller.clientWidth / pxPerBeat))
  }

  function recomputeRange() {
    const pitches = notes.map((n) => n.pitch)
    if (overlay) pitches.push(...overlay.result.played.map((p) => p.pitch))
    range = pitchRange(pitches)
  }

  function sizeCanvas(c: HTMLCanvasElement, width: number) {
    const dpr = window.devicePixelRatio || 1
    if (c.width !== Math.round(width * dpr) || c.height !== Math.round(HEIGHT * dpr)) {
      c.width = Math.round(width * dpr)
      c.height = Math.round(HEIGHT * dpr)
      c.style.width = `${width}px`
      c.style.height = `${HEIGHT}px`
    }
    const ctx = c.getContext('2d')!
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    return ctx
  }

  // ---------- drawing ----------
  function draw() {
    drawKeys()
    const width = xOf(totalBeats())
    const ctx = sizeCanvas(canvas, width)
    ctx.fillStyle = C.panel
    ctx.fillRect(0, 0, width, HEIGHT)

    // Pitch rows
    for (let p = range.lo; p <= range.hi; p++) {
      if (isBlackKey(p)) {
        ctx.fillStyle = C.bg
        ctx.fillRect(0, yOf(p), width, rowH())
      }
      if (p % 12 === 0) {
        ctx.fillStyle = C.line
        ctx.fillRect(0, yOf(p) + rowH() - 1, width, 1)
      }
    }

    // Beat and bar lines + ruler
    ctx.fillStyle = C.panel2
    ctx.fillRect(0, 0, width, RULER_H)
    ctx.font = '11px system-ui, sans-serif'
    ctx.textBaseline = 'middle'
    for (let b = 0; b <= totalBeats(); b++) {
      const isBar = Math.abs(b / perBar() - Math.round(b / perBar())) < 1e-6
      ctx.fillStyle = isBar ? C.muted : C.line
      ctx.globalAlpha = isBar ? 0.55 : 0.6
      ctx.fillRect(Math.round(xOf(b)), isBar ? 0 : RULER_H, 1, HEIGHT)
      ctx.globalAlpha = 1
      if (isBar) {
        ctx.fillStyle = C.muted
        ctx.fillText(String(Math.round(b / perBar()) + 1), xOf(b) + 4, RULER_H / 2)
      }
    }

    // Tempo dips from the coach, as soft bands
    if (overlay) {
      for (const dip of overlay.result.tempo.dips) {
        ctx.fillStyle = dip.cause === 'hesitation' ? C.warn : C.muted
        ctx.globalAlpha = 0.12
        ctx.fillRect(xOf(dip.beat - 0.5), RULER_H, pxPerBeat, HEIGHT - RULER_H)
        ctx.globalAlpha = 1
      }
    }

    // Target notes; while recording, the one to sing now lights up.
    notes.forEach((note, i) => {
      const now = guideBeat >= note.start && guideBeat < note.start + note.duration
      drawNote(ctx, note, now ? C.good : targetColor(i), note === selected || now, overlay ? targetEvents.get(i) : undefined, now)
    })

    // Played notes (coach overlay): thin bars in the middle of the row
    if (overlay) {
      const { result, rate } = overlay
      result.played.forEach((p, i) => {
        const beats = (p.duration * bpmAt(p.beat, song?.tempoChanges ?? []) * rate) / 60
        const event = playedEvents.get(i)
        const tune = intonation(p.centsOff)
        ctx.fillStyle = event?.type === 'extra' ? C.extra : tune ? (tune.inTune ? C.good : C.warn) : C.text
        // Notes the transcriber is unsure of are drawn fainter.
        ctx.globalAlpha = p.confidence === undefined ? 0.85 : 0.35 + 0.6 * Math.min(1, Math.max(0, p.confidence))
        const h = Math.max(3, rowH() * 0.32)
        ctx.fillRect(xOf(p.beat), yOf(p.pitch) + (rowH() - h) / 2, Math.max(3, xOf(beats)), h)
        ctx.globalAlpha = 1
      })
    }

    drawPlayhead(ctx)
  }

  function targetColor(i: number): string {
    if (!overlay) return C.accent
    const e = targetEvents.get(i)
    if (!e || e.type === 'missed') return C.bad
    if (e.type !== 'match') return C.accent
    if (e.pitch === 'wrong') return C.bad
    if (e.pitch === 'octave' || e.pitch === 'close' || e.timing !== 'on-time') return C.warn
    return C.good
  }

  function drawNote(ctx: CanvasRenderingContext2D, note: SongNote, fill: string, isSelected: boolean, event?: CoachEvent, active = false) {
    const x = xOf(note.start) + 1
    const y = yOf(note.pitch) + 1
    const w = Math.max(4, xOf(note.duration) - 2)
    const h = Math.max(3, rowH() - 2)
    const missed = event?.type === 'missed'
    ctx.globalAlpha = active ? 1 : overlay ? 0.55 : 0.35 + note.velocity * 0.65
    ctx.fillStyle = fill
    if (!missed) roundRect(ctx, x, y, w, h, 3, true)
    ctx.globalAlpha = 1
    ctx.strokeStyle = isSelected ? C.text : fill
    ctx.lineWidth = isSelected ? 2 : 1
    if (missed) ctx.setLineDash([4, 3])
    roundRect(ctx, x, y, w, h, 3, false)
    ctx.setLineDash([])
    if (w > 26 && h >= 11) {
      ctx.fillStyle = overlay ? C.text : C.bg
      ctx.font = `${Math.min(11, h - 2)}px system-ui, sans-serif`
      ctx.textBaseline = 'middle'
      ctx.fillText(noteName(note.pitch), x + 4, y + h / 2 + 0.5)
    }
  }

  function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number, fill: boolean) {
    ctx.beginPath()
    ctx.roundRect(x, y, w, h, Math.min(r, h / 2))
    if (fill) ctx.fill()
    else ctx.stroke()
  }

  function drawPlayhead(ctx: CanvasRenderingContext2D) {
    if (guide) {
      // Guide line while recording: parked at the start during the count-in, then it moves.
      const x = xOf(Math.max(0, guideBeat))
      ctx.fillStyle = guideBeat < 0 ? C.warn : C.good
      ctx.fillRect(Math.round(x) - 1, 0, 3, HEIGHT)
      return
    }
    if (player.state !== 'playing') return
    const x = xOf(player.currentBeat())
    ctx.fillStyle = C.text
    ctx.fillRect(Math.round(x), 0, 2, HEIGHT)
  }

  function drawKeys() {
    const ctx = sizeCanvas(keysCanvas, KEYS_W)
    ctx.fillStyle = C.panel2
    ctx.fillRect(0, 0, KEYS_W, HEIGHT)
    ctx.font = '10px system-ui, sans-serif'
    ctx.textBaseline = 'middle'
    for (let p = range.lo; p <= range.hi; p++) {
      const black = isBlackKey(p)
      ctx.fillStyle = black ? '#2a2a36' : '#d8d8e0'
      ctx.fillRect(black ? 0 : 0, yOf(p) + 0.5, black ? KEYS_W * 0.62 : KEYS_W, rowH() - 1)
      if (p % 12 === 0 || rowH() >= 14) {
        if (!black) {
          ctx.fillStyle = '#333'
          ctx.fillText(noteName(p), KEYS_W - 26, yOf(p) + rowH() / 2)
        }
      }
    }
  }

  // The piano keys play while pressed, in every tab.
  keysCanvas.addEventListener('pointerdown', (event) => {
    const y = event.clientY - keysCanvas.getBoundingClientRect().top
    if (y < RULER_H) return
    hold(Math.max(range.lo, Math.min(range.hi, pitchOf(y))))
    keysCanvas.setPointerCapture(event.pointerId)
  })
  for (const type of ['pointerup', 'pointercancel'] as const) {
    keysCanvas.addEventListener(type, release)
    canvas.addEventListener(type, release)
  }
  keysCanvas.style.cursor = 'pointer'

  // ---------- playhead animation ----------
  let frame = 0
  function animate() {
    draw()
    const x = xOf(player.currentBeat())
    if (x > scroller.scrollLeft + scroller.clientWidth * 0.8 || x < scroller.scrollLeft) {
      scroller.scrollLeft = Math.max(0, x - scroller.clientWidth * 0.2)
    }
    if (player.state === 'playing') frame = requestAnimationFrame(animate)
  }
  function animateGuide() {
    if (!guide) return
    guideBeat = guide()
    draw()
    const x = xOf(Math.max(0, guideBeat))
    if (x > scroller.scrollLeft + scroller.clientWidth * 0.8 || x < scroller.scrollLeft) {
      scroller.scrollLeft = Math.max(0, x - scroller.clientWidth * 0.2)
    }
    frame = requestAnimationFrame(animateGuide)
  }

  player.onStateChange((state) => {
    cancelAnimationFrame(frame)
    if (state === 'playing') frame = requestAnimationFrame(animate)
    else draw()
  })

  // ---------- hit testing and status line ----------
  function noteAt(x: number, y: number): { note: SongNote; edge: boolean } | null {
    for (let i = notes.length - 1; i >= 0; i--) {
      const n = notes[i]
      const x0 = xOf(n.start)
      const x1 = xOf(n.start + n.duration)
      if (x >= x0 && x <= x1 + 2 && y >= yOf(n.pitch) && y <= yOf(n.pitch) + rowH()) {
        return { note: n, edge: x >= x1 - EDGE_PX && x1 - x0 > EDGE_PX * 2 }
      }
    }
    return null
  }

  function describe(note: SongNote): string {
    if (!song) return ''
    const where = `${noteName(note.pitch)} · ${barBeat(note.start, song.timeSignature)}`
    if (!overlay) return where
    const e = targetEvents.get(notes.indexOf(note))
    if (!e) return where
    if (e.type === 'missed') return `${where} — missed`
    if (e.type !== 'match') return where
    const parts: string[] = []
    if (e.pitch === 'correct') parts.push('right note')
    else if (e.pitch === 'octave') parts.push('right note, wrong octave')
    else if (e.pitch === 'close') parts.push(`a semitone off: you sang ${noteName(overlay.result.played[e.played].pitch)} (half credit)`)
    else parts.push(`you played ${noteName(overlay.result.played[e.played].pitch)}`)
    const tune = intonation(overlay.result.played[e.played].centsOff)
    if (tune && e.pitch !== 'wrong') parts.push(tune.text)
    if (e.timing !== 'on-time') parts.push(`${Math.abs(Math.round(e.offsetMs))} ms ${e.timing}`)
    else parts.push('on time')
    if (e.length === 'short') parts.push('too short')
    if (e.length === 'long') parts.push('held too long')
    return `${where} — ${parts.join(', ')}`
  }

  function setStatus(text: string) {
    status.textContent = text || hint
  }

  // ---------- editing ----------
  const localPoint = (event: PointerEvent) => {
    const rect = canvas.getBoundingClientRect()
    return { x: event.clientX - rect.left, y: event.clientY - rect.top }
  }

  canvas.addEventListener('pointerdown', (event) => {
    if (!song) return
    canvas.focus()
    const { x, y } = localPoint(event)

    // Ruler: play from here
    if (y < RULER_H) {
      const beat = Math.max(0, Math.floor(beatOf(x) / perBar()) * perBar())
      void player.play(beat)
      return
    }
    if (!editable) {
      // Practising: hold a note to hear it for as long as you like, then sing it back.
      const hit = noteAt(x, y)
      if (hit) {
        hold(hit.note.pitch)
        canvas.setPointerCapture(event.pointerId)
      }
      return
    }

    const hit = noteAt(x, y)
    if (hit) {
      selected = hit.note
      lastDuration = hit.note.duration
      drag = { kind: hit.edge ? 'resize' : 'move', note: hit.note, orig: { ...hit.note }, x, y, changed: false }
      if (!hit.edge) preview(hit.note.pitch)
    } else {
      const pitch = Math.max(range.lo, Math.min(range.hi, pitchOf(y)))
      const start = Math.max(0, Math.floor(beatOf(x) / snap) * snap)
      const note: SongNote = { pitch, start, duration: lastDuration, velocity: 0.8 }
      notes = [...notes, note]
      selected = note
      preview(pitch)
      // Dragging right after placing a note sets its length.
      drag = { kind: 'resize', note, orig: { ...note }, x, y, changed: true }
    }
    canvas.setPointerCapture(event.pointerId)
    draw()
    setStatus(describe(selected))
  })

  canvas.addEventListener('pointermove', (event) => {
    const { x, y } = localPoint(event)
    if (!drag) {
      const hit = song && y >= RULER_H ? noteAt(x, y) : null
      canvas.style.cursor = y < RULER_H ? 'pointer' : hit?.edge && editable ? 'ew-resize' : hit ? (editable ? 'grab' : 'pointer') : editable ? 'crosshair' : 'default'
      setStatus(hit ? describe(hit.note) : '')
      return
    }
    const { note, orig } = drag
    const dBeats = beatOf(x - drag.x)
    if (drag.kind === 'move') {
      const start = Math.max(0, orig.start + snapTo(dBeats, snap))
      const pitch = Math.max(range.lo, Math.min(range.hi, orig.pitch + Math.round((drag.y - y) / rowH())))
      if (pitch !== note.pitch) preview(pitch)
      note.start = start
      note.pitch = pitch
    } else {
      const end = snapTo(orig.start + orig.duration + dBeats, snap)
      note.duration = Math.max(snap, end - orig.start)
      lastDuration = note.duration
    }
    drag.changed ||= note.start !== orig.start || note.pitch !== orig.pitch || note.duration !== orig.duration
    draw()
    setStatus(describe(note))
  })

  const endDrag = () => {
    if (!drag) return
    const changed = drag.changed
    drag = null
    if (changed) commit()
  }
  canvas.addEventListener('pointerup', endDrag)
  canvas.addEventListener('pointercancel', endDrag)

  canvas.addEventListener('keydown', (event) => {
    if (!editable || !selected) return
    const n = selected
    let handled = true
    switch (event.key) {
      case 'Delete':
      case 'Backspace':
        notes = notes.filter((x) => x !== n)
        selected = null
        break
      case 'ArrowUp':
        n.pitch = Math.min(127, n.pitch + (event.shiftKey ? 12 : 1))
        preview(n.pitch)
        break
      case 'ArrowDown':
        n.pitch = Math.max(0, n.pitch - (event.shiftKey ? 12 : 1))
        preview(n.pitch)
        break
      case 'ArrowLeft':
        n.start = Math.max(0, n.start - snap)
        break
      case 'ArrowRight':
        n.start += snap
        break
      case 'Escape':
        selected = null
        draw()
        return
      default:
        handled = false
    }
    if (handled) {
      event.preventDefault()
      commit()
    }
  })

  function commit() {
    notes = sortNotes(notes)
    onCommit(notes.map((n) => ({ ...n })))
  }

  window.addEventListener('resize', () => draw())

  return {
    element: root,

    /** Shows a song. Pass keepView to keep scroll and selection (after an edit). */
    setSong(next: Song, keepView = false) {
      const selectedIndex = selected ? notes.indexOf(selected) : -1
      song = next
      notes = next.notes.map((n) => ({ ...n }))
      selected = keepView && selectedIndex >= 0 ? (notes[selectedIndex] ?? null) : null
      if (!keepView) {
        overlay = null
        targetEvents.clear()
        playedEvents.clear()
        scroller.scrollLeft = 0
        recomputeRange()
      } else {
        const outside = notes.some((n) => n.pitch < range.lo || n.pitch > range.hi)
        if (outside) recomputeRange()
      }
      draw()
      setStatus('')
    },

    /** Coach result on top of the score; null to clear. */
    setOverlay(next: Overlay | null) {
      overlay = next
      targetEvents = new Map()
      playedEvents = new Map()
      if (next) {
        for (const e of next.result.events) {
          if (e.type !== 'extra') targetEvents.set(e.target, e)
          if (e.type !== 'missed') playedEvents.set(e.played, e)
        }
      }
      recomputeRange()
      draw()
    },

    /** Shows where to sing while recording: a moving line and the current note lit up. Null to stop. */
    setGuide(beatNow: (() => number) | null) {
      cancelAnimationFrame(frame)
      guide = beatNow
      guideBeat = -Infinity
      if (guide) {
        scroller.scrollLeft = 0
        frame = requestAnimationFrame(animateGuide)
      } else draw()
    },

    get hasOverlay() {
      return overlay !== null
    },

    setEditable(value: boolean) {
      editable = value
      canvas.classList.toggle('editable', value)
      if (!value) selected = null
      hint = value
        ? 'Click empty space to add a note (drag to set its length) · drag a note to move it, its right edge to resize · arrows nudge · Delete removes · click the bar numbers to play from there'
        : 'Hover a note to see how you played it · click the bar numbers to play from there'
      draw()
      setStatus('')
    },

    setSnap(value: number) {
      snap = value
    },

    zoom(factor: number) {
      const centreBeat = beatOf(scroller.scrollLeft + scroller.clientWidth / 2)
      pxPerBeat = Math.max(16, Math.min(160, pxPerBeat * factor))
      draw()
      scroller.scrollLeft = xOf(centreBeat) - scroller.clientWidth / 2
    },

    redraw: draw,
  }
}

export type PianoRoll = ReturnType<typeof createPianoRoll>
