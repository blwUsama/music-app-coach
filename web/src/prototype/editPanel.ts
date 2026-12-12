// Layer 3 toolbar: snap, zoom, undo/redo, revert, save.
import type { PianoRoll } from './pianoRoll'

export interface EditPanelActions {
  undo(): void
  redo(): void
  revert(): void
  save(): Promise<void>
  saveAsNew(title: string): Promise<void>
  /** Returns a message to show, e.g. that the original came back. */
  deleteSong(): Promise<string>
}

export function createEditPanel(roll: PianoRoll, actions: EditPanelActions) {
  const root = document.createElement('div')
  root.className = 'proto-panel edit-panel'
  root.innerHTML = `
    <div class="proto-row">
      <label class="control"><span>Snap</span>
        <select class="snap">
          <option value="1">1 beat</option>
          <option value="0.5" selected>½ beat</option>
          <option value="0.25">¼ beat</option>
          <option value="0.125">⅛ beat</option>
        </select>
      </label>
      <div class="proto-group" role="group" aria-label="Zoom">
        <button class="zoom-out" title="Zoom out">−</button>
        <button class="zoom-in" title="Zoom in">+</button>
      </div>
      <div class="proto-group">
        <button class="undo" title="Undo (Ctrl+Z)">↶ Undo</button>
        <button class="redo" title="Redo (Ctrl+Y)">↷ Redo</button>
        <button class="revert">Revert</button>
      </div>
      <span class="dirty muted"></span>
      <span class="spacer"></span>
      <button class="save primary">Save</button>
      <button class="save-as">Save as new…</button>
      <button class="delete danger" title="Delete this song">Delete…</button>
    </div>
    <form class="proto-row save-as-form" hidden>
      <label class="control"><span>Title</span><input name="title" maxlength="100" required /></label>
      <button class="primary" type="submit">Save copy</button>
      <button type="button" class="cancel">Cancel</button>
    </form>
    <p class="proto-message" role="status"></p>
  `
  const $ = <T extends Element>(s: string) => root.querySelector<T>(s)!
  const snap = $<HTMLSelectElement>('.snap')
  const message = $<HTMLParagraphElement>('.proto-message')
  const form = $<HTMLFormElement>('.save-as-form')
  const titleInput = form.querySelector('input')!
  let currentTitle = ''

  snap.addEventListener('change', () => roll.setSnap(Number(snap.value)))
  $('.zoom-in').addEventListener('click', () => roll.zoom(1.25))
  $('.zoom-out').addEventListener('click', () => roll.zoom(0.8))
  $('.undo').addEventListener('click', actions.undo)
  $('.redo').addEventListener('click', actions.redo)
  $('.revert').addEventListener('click', actions.revert)

  async function run(button: HTMLButtonElement, task: () => Promise<void>, done: string) {
    button.disabled = true
    showMessage('Saving…')
    try {
      await task()
      showMessage(done)
    } catch (error) {
      showMessage((error as Error).message, true)
    } finally {
      button.disabled = false
    }
  }

  $<HTMLButtonElement>('.save').addEventListener('click', (e) =>
    run(e.currentTarget as HTMLButtonElement, actions.save, 'Saved.'),
  )
  $('.save-as').addEventListener('click', () => {
    form.hidden = false
    titleInput.focus()
    titleInput.select()
  })
  $('.cancel').addEventListener('click', () => (form.hidden = true))
  $<HTMLButtonElement>('.delete').addEventListener('click', async (e) => {
    const button = e.currentTarget as HTMLButtonElement
    if (!confirm(`Delete “${currentTitle}”? This can't be undone.`)) return
    button.disabled = true
    showMessage('Deleting…')
    try {
      showMessage(await actions.deleteSong())
    } catch (error) {
      showMessage((error as Error).message, true)
    } finally {
      button.disabled = false
    }
  })
  form.addEventListener('submit', (event) => {
    event.preventDefault()
    const button = form.querySelector<HTMLButtonElement>('button[type=submit]')!
    void run(button, () => actions.saveAsNew(titleInput.value.trim()), 'Saved as a new song.').then(() => {
      if (!message.classList.contains('error')) form.hidden = true
    })
  })

  function showMessage(text: string, isError = false) {
    message.textContent = text
    message.classList.toggle('error', isError)
  }

  return {
    element: root,
    update(state: { canUndo: boolean; canRedo: boolean; dirty: boolean; title: string }) {
      $<HTMLButtonElement>('.undo').disabled = !state.canUndo
      $<HTMLButtonElement>('.redo').disabled = !state.canRedo
      $<HTMLButtonElement>('.revert').disabled = !state.dirty
      $<HTMLButtonElement>('.save').disabled = !state.dirty
      $('.dirty').textContent = state.dirty ? '● Unsaved changes' : ''
      currentTitle = state.title
      if (form.hidden) titleInput.value = `${state.title} (edit)`
    },
    clearMessage: () => showMessage(''),
  }
}
