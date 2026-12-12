import type { Player, Waveform } from '../audio/player'

const WAVEFORMS: { value: Waveform; label: string }[] = [
  { value: 'triangle', label: 'Triangle' },
  { value: 'sine', label: 'Sine' },
  { value: 'square', label: 'Square' },
  { value: 'sawtooth', label: 'Sawtooth' },
]

/** Oscillator waveform picker. */
export function createSoundControl(player: Player) {
  const root = document.createElement('label')
  root.className = 'control'
  root.innerHTML = `<span>Sound</span><select></select>`
  const select = root.querySelector('select')!
  for (const { value, label } of WAVEFORMS) select.add(new Option(label, value))
  select.addEventListener('change', () => player.setWaveform(select.value as Waveform))
  return { element: root }
}
