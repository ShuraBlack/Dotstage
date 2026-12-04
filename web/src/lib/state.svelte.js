// Shared app state (Svelte 5 runes in a module).
export const session = $state({ loggedIn: false, setupNeeded: false, status: null })
export const toast = $state({ text: '', error: false })

let timer
export function notify(text, error = false) {
  toast.text = text
  toast.error = error
  clearTimeout(timer)
  timer = setTimeout(() => (toast.text = ''), error ? 6000 : 2500)
}

// run an async action and report its result
export async function attempt(fn, okText) {
  try {
    const r = await fn()
    if (okText) notify(okText)
    return r
  } catch (e) {
    notify(e.message, true)
  }
}

// Node/service schemas and asset names, loaded after login
export const catalog = $state({ types: { nodes: {}, services: {} }, fonts: [], fontNames: [], images: [], videos: [] })

export async function loadCatalog(api) {
  const [types, fonts, images, videos, fontNames] = await Promise.all([
    api('/types'), api('/assets/fonts'), api('/assets/images'), api('/assets/videos'), api('/assets/fonts?builtin=true'),
  ])
  catalog.videos = videos
  catalog.fontNames = fontNames
  catalog.types = types
  catalog.fonts = fonts
  catalog.images = images
}
