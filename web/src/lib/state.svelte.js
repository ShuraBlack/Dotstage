// Shared app state (Svelte 5 runes in a module).
export const session = $state({ loggedIn: false, setupNeeded: false, status: null })
export const toasts = $state([])

let toastId = 0
export function notify(text, error = false) {
  const id = ++toastId
  toasts.push({ id, text, error })
  setTimeout(() => {
    const i = toasts.findIndex((t) => t.id === id)
    if (i >= 0) toasts.splice(i, 1)
  }, error ? 6000 : 2600)
}

// run an async action and report its result
export async function attempt(fn, okText) {
  try {
    const r = await fn()
    if (okText) notify(okText)
    return r ?? true
  } catch (e) {
    notify(e.message, true)
  }
}

// Node/service schemas and asset names, loaded after login
export const catalog = $state({
  types: { nodes: {}, services: {} },
  fonts: [], fontNames: [], images: [], videos: [],
})

export async function loadCatalog(api) {
  const [types, fonts, images, videos, fontNames] = await Promise.all([
    api('/types'), api('/assets/fonts'), api('/assets/images'), api('/assets/videos'),
    api('/assets/fonts?builtin=true'),
  ])
  Object.assign(catalog, { types, fonts, images, videos, fontNames })
}

// modal dialogs instead of the browser's confirm()/prompt()
export const dialog = $state({ open: false })

export function confirmDialog({ title, text = '', confirm = 'OK', danger = false }) {
  return new Promise((resolve) => Object.assign(dialog, {
    open: true, kind: 'confirm', title, text, confirm, danger, value: '', resolve,
  }))
}

export function promptDialog({ title, text = '', value = '', placeholder = '', confirm = 'OK', pattern = '' }) {
  return new Promise((resolve) => Object.assign(dialog, {
    open: true, kind: 'prompt', title, text, value, placeholder, confirm, pattern, danger: false, resolve,
  }))
}
