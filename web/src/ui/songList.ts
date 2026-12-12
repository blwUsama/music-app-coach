import type { SongSummary } from '../api/types'

/** Sidebar list of songs. Calls onSelect with the song id when one is clicked. */
export function createSongList(onSelect: (id: string) => void) {
  const root = document.createElement('nav')
  root.className = 'song-list'

  let selectedId: string | null = null

  function render(songs: SongSummary[]) {
    root.innerHTML = '<h2>Songs</h2>'
    const list = document.createElement('ul')
    for (const song of songs) {
      const item = document.createElement('li')
      const button = document.createElement('button')
      button.textContent = song.title
      button.dataset.id = song.id
      button.classList.toggle('selected', song.id === selectedId)
      button.addEventListener('click', () => {
        select(song.id)
        onSelect(song.id)
      })
      item.append(button)
      list.append(item)
    }
    root.append(list)
  }

  function select(id: string) {
    selectedId = id
    root.querySelectorAll<HTMLButtonElement>('button[data-id]').forEach((b) =>
      b.classList.toggle('selected', b.dataset.id === id),
    )
  }

  function showError(message: string) {
    root.innerHTML = `<h2>Songs</h2><p class="error"></p>`
    root.querySelector('.error')!.textContent = message
  }

  return { element: root, render, select, showError }
}
