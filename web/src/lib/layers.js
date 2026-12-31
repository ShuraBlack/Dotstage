// Open dialogs and menus, the topmost one last: Escape closes only that one,
// Tab stays inside it.
const layers = []

/** True while a dialog or menu is open: page shortcuts must not act behind it. */
export const layerOpen = () => layers.length > 0

const FOCUSABLE = 'a[href], button, input, select, textarea, summary, [tabindex]'

function keepInside(e, root) {
  const all = [...root.querySelectorAll(FOCUSABLE)].filter((el) => el.tabIndex >= 0 && !el.disabled && el.checkVisibility())
  if (!all.length) return
  const at = all.indexOf(document.activeElement)
  const to = e.shiftKey ? (at <= 0 ? all.at(-1) : null) : (at === all.length - 1 || !root.contains(document.activeElement) ? all[0] : null)
  if (!to) return // the browser goes on to the next one
  e.preventDefault()
  to.focus()
}

/** Call in an $effect while open, with a function that gives its element; returns its cleanup. */
export function layer(close, root) {
  const key = (e) => {
    if (e.key === 'Tab' && layers.at(-1) === close && root()) return keepInside(e, root())
    // the one above closes first and is gone already when the next listener runs: hence defaultPrevented
    if (e.key !== 'Escape' || e.defaultPrevented || layers.at(-1) !== close) return
    e.preventDefault()
    close()
  }
  layers.push(close)
  addEventListener('keydown', key)
  return () => {
    layers.splice(layers.indexOf(close), 1)
    removeEventListener('keydown', key)
  }
}
