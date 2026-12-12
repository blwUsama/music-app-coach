import type { Player } from '../audio/player'

/** Practice-speed slider: 50–120 % of the written tempo. */
export function createTempoControl(player: Player) {
  const root = document.createElement('label')
  root.className = 'control tempo-control'
  root.innerHTML = `
    <span>Speed</span>
    <input type="range" min="50" max="120" step="5" value="100" />
    <output></output>
  `
  const input = root.querySelector('input')!
  const output = root.querySelector('output')!
  let baseBpm = 120

  function render() {
    const percent = Number(input.value)
    output.textContent = `${percent}% · ${Math.round((baseBpm * percent) / 100)} BPM`
  }

  // Apply on release so dragging doesn't restart playback on every step.
  input.addEventListener('input', render)
  input.addEventListener('change', () => player.setRate(Number(input.value) / 100))
  render()

  return {
    element: root,
    setBaseBpm(bpm: number) {
      baseBpm = bpm
      render()
    },
  }
}
