// Shared app state (Svelte 5 runes in a module).
import { t } from './i18n.js'

// addService: { id, type, back } – a page asks the Services page to open its create dialog
// offline: the server does not answer; restarting: '' | 'busy' | 'failed', shown over the whole app
export const session = $state({ loggedIn: false, setupNeeded: false, status: null, addService: null, offline: false, restarting: '' })
export const toasts = $state([])

let toastId = 0
/** action: { label, run } – a button in the message, e.g. Undo. Returns a function that closes the message. */
export function notify(text, error = false, action = null) {
  const id = ++toastId
  const close = () => {
    const i = toasts.findIndex((x) => x.id === id)
    if (i >= 0) toasts.splice(i, 1)
  }
  toasts.push({ id, text, error, action: action && { label: action.label, run: () => { close(); action.run() } } })
  setTimeout(close, action ? 8000 : error ? 6000 : 2600)
  return close
}

// copy to the clipboard; the Clipboard API only exists on https/localhost, so plain http
// (the Pi in the LAN) falls back to the old execCommand route. what: its name in the message.
export async function copyText(text, what) {
  let ok = true
  try {
    await navigator.clipboard.writeText(text)
  } catch {
    const ta = Object.assign(document.createElement('textarea'), { value: text, readOnly: true })
    ta.style.cssText = 'position:fixed;opacity:0'
    document.body.append(ta)
    ta.select()
    ok = document.execCommand('copy')
    ta.remove()
  }
  notify(ok ? t('{name} copied', { name: what }) : t('Copy failed'), !ok)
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
  fonts: [], fontNames: [], images: [], videos: [], mods: [], globals: {},
})

export async function loadCatalog(api) {
  const [types, fonts, images, videos, fontNames, mods, globals] = await Promise.all([
    api('/types'), api('/assets/fonts'), api('/assets/images'), api('/assets/videos'),
    api('/assets/fonts?builtin=true'), api('/mods'), api('/globals'),
  ])
  Object.assign(catalog, { types, fonts, images, videos, fontNames, mods, globals })
}

/** After an upload or delete: only the list that changed. */
export async function loadAssets(api, kind) {
  catalog[kind] = await api(`/assets/${kind}`)
  if (kind === 'fonts') catalog.fontNames = await api('/assets/fonts?builtin=true')
}

// modal dialogs instead of the browser's confirm()/prompt()
export const dialog = $state({ open: false })

export function confirmDialog({ title, text = '', confirm = 'OK', danger = false }) {
  return new Promise((resolve) => Object.assign(dialog, {
    open: true, kind: 'confirm', title, text, confirm, danger, value: '', resolve,
  }))
}

export function promptDialog({ title, text = '', value = '', placeholder = '', confirm = 'OK' }) {
  return new Promise((resolve) => Object.assign(dialog, {
    open: true, kind: 'prompt', title, text, value, placeholder, confirm, danger: false, resolve,
  }))
}

// the open page sets dirty() while it has unsaved changes; App asks before leaving it
export const leave = { dirty: null }

/** Call while a page is set up: asks before unsaved changes are lost, in the app and when the tab closes. */
export function guardLeave(dirty) {
  $effect(() => {
    const warn = (e) => { if (dirty()) e.preventDefault() }
    leave.dirty = dirty
    addEventListener('beforeunload', warn)
    return () => {
      if (leave.dirty === dirty) leave.dirty = null // the next page may have set its own
      removeEventListener('beforeunload', warn)
    }
  })
}

// api passed in like loadCatalog (api.js imports this module)
export async function restartDotstage(api) {
  if (!(await attempt(() => api('/restart', { method: 'POST' })))) return
  session.status = { ...session.status, restart_required: false }
  await waitForRestart()
}

/** Reloads the page once the server answers again; gives up after about 80 seconds. */
export async function waitForRestart() {
  session.restarting = 'busy'
  const end = Date.now() + 80000
  while (Date.now() < end) {
    await new Promise((r) => setTimeout(r, 2000))
    try {
      if ((await fetch('/api/status', { signal: AbortSignal.timeout(5000) })).ok) return location.reload()
    } catch {
      /* still down */
    }
  }
  session.restarting = 'failed'
}

/** Follow the schedule (brightness and playlists by time of day) or not; saved right away. */
export async function setSchedule(api, on) {
  await attempt(() => api('/schedule', { method: 'POST', body: { on } }), on ? t('Schedule on') : t('Schedule off'))
  session.status = await api('/status')
}
