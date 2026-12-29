// Open dialogs and menus, the topmost one last: Escape closes only that one.
const layers = []

/** True while a dialog or menu is open: page shortcuts must not act behind it. */
export const layerOpen = () => layers.length > 0

/** Call in an $effect while open; returns its cleanup. */
export function layer(close) {
  const key = (e) => {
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
