import type { Player } from '../audio/player'

/** Play / stop controls. Extra controls (tempo, sound…) are appended into `element`. */
export function createTransportBar(player: Player) {
  const root = document.createElement('div')
  root.className = 'transport-bar'

  const playButton = document.createElement('button')
  playButton.className = 'primary play'
  playButton.disabled = true
  root.append(playButton)

  function render() {
    const playing = player.state === 'playing'
    playButton.textContent = playing ? '■ Stop' : '▶ Play'
    playButton.setAttribute('aria-label', playing ? 'Stop' : 'Play')
  }

  playButton.addEventListener('click', () => {
    if (player.state === 'playing') player.stop()
    else void player.play()
  })
  player.onStateChange(render)
  render()

  return {
    element: root,
    setEnabled(enabled: boolean) {
      playButton.disabled = !enabled
    },
  }
}
