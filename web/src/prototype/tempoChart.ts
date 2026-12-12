// Tempo per bar (played vs. written), with hesitation dips. Draws coach `tempo.bars`.
import type { CoachResult } from './api'

const HEIGHT = 170
const PAD = { left: 40, right: 12, top: 14, bottom: 24 }

export function drawTempoChart(canvas: HTMLCanvasElement, tempo: CoachResult['tempo']) {
  const css = getComputedStyle(document.documentElement)
  const v = (name: string) => css.getPropertyValue(name).trim()
  const width = canvas.parentElement?.clientWidth || 600
  const dpr = window.devicePixelRatio || 1
  canvas.width = width * dpr
  canvas.height = HEIGHT * dpr
  canvas.style.width = `${width}px`
  canvas.style.height = `${HEIGHT}px`
  const ctx = canvas.getContext('2d')!
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  ctx.clearRect(0, 0, width, HEIGHT)

  const bars = tempo.bars
  ctx.font = '11px system-ui, sans-serif'
  ctx.fillStyle = v('--muted')
  if (bars.length < 2) {
    ctx.fillText('Not enough matched notes to draw a tempo curve.', PAD.left, HEIGHT / 2)
    return
  }

  const all = bars.flatMap((b) => [b.bpm, b.targetBpm])
  let lo = Math.min(...all)
  let hi = Math.max(...all)
  const pad = Math.max(5, (hi - lo) * 0.15)
  lo = Math.floor(lo - pad)
  hi = Math.ceil(hi + pad)
  const firstBar = bars[0].bar
  const lastBar = bars[bars.length - 1].bar
  const x = (bar: number) => PAD.left + ((bar - firstBar) / Math.max(1, lastBar - firstBar)) * (width - PAD.left - PAD.right)
  const y = (bpm: number) => PAD.top + ((hi - bpm) / (hi - lo)) * (HEIGHT - PAD.top - PAD.bottom)

  // Axes
  ctx.strokeStyle = v('--line')
  ctx.lineWidth = 1
  ctx.textBaseline = 'middle'
  for (const bpm of [lo, Math.round((lo + hi) / 2), hi]) {
    ctx.beginPath()
    ctx.moveTo(PAD.left, y(bpm))
    ctx.lineTo(width - PAD.right, y(bpm))
    ctx.stroke()
    ctx.fillText(String(bpm), 6, y(bpm))
  }
  ctx.textBaseline = 'top'
  const step = Math.max(1, Math.ceil(bars.length / 12))
  bars.forEach((b, i) => {
    if (i % step === 0) ctx.fillText(`${b.bar}`, x(b.bar) - 3, HEIGHT - PAD.bottom + 6)
  })

  // Target (dashed)
  ctx.strokeStyle = v('--muted')
  ctx.setLineDash([5, 4])
  ctx.beginPath()
  bars.forEach((b, i) => (i ? ctx.lineTo(x(b.bar), y(b.targetBpm)) : ctx.moveTo(x(b.bar), y(b.targetBpm))))
  ctx.stroke()
  ctx.setLineDash([])

  // Played
  ctx.strokeStyle = v('--accent')
  ctx.lineWidth = 2
  ctx.beginPath()
  bars.forEach((b, i) => (i ? ctx.lineTo(x(b.bar), y(b.bpm)) : ctx.moveTo(x(b.bar), y(b.bpm))))
  ctx.stroke()
  ctx.fillStyle = v('--accent')
  for (const b of bars) {
    ctx.beginPath()
    ctx.arc(x(b.bar), y(b.bpm), 3, 0, Math.PI * 2)
    ctx.fill()
  }

  // Hesitations: small markers at the bar they fall in
  const perBarBeats = bars.length > 1 ? (bars[1].beat - bars[0].beat) / (bars[1].bar - bars[0].bar) : 4
  ctx.fillStyle = v('--warn')
  for (const dip of tempo.dips) {
    if (dip.cause !== 'hesitation') continue
    const bar = Math.floor(dip.beat / perBarBeats) + 1
    if (bar < firstBar || bar > lastBar) continue
    ctx.beginPath()
    ctx.moveTo(x(bar), PAD.top - 2)
    ctx.lineTo(x(bar) - 5, PAD.top - 10)
    ctx.lineTo(x(bar) + 5, PAD.top - 10)
    ctx.fill()
  }
}
