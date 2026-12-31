// UI translations. Source strings in the code are English; other languages map them in
// lib/i18n/<lang>/*.js (one object per file, merged); backend.json has the texts that come from Python. The language follows the browser unless
// the user picked one with the toggle (stored in localStorage).
const dictionaries = import.meta.glob('./i18n/*/*.{js,json}', { eager: true, import: 'default' })

export const LANGS = ['en', 'de']
const KEY = 'dotstage.lang'

function detect() {
  const saved = globalThis.localStorage?.getItem(KEY)
  if (LANGS.includes(saved)) return saved
  for (const l of globalThis.navigator?.languages ?? [globalThis.navigator?.language ?? 'en']) {
    const short = String(l).slice(0, 2).toLowerCase()
    if (LANGS.includes(short)) return short
  }
  return 'en'
}

export const lang = detect()
if (globalThis.document) document.documentElement.lang = lang

// texts are resolved once at load (also at module level in meta.js), so switching reloads the page
export function setLang(next) {
  localStorage.setItem(KEY, next)
  location.reload()
}

const table = Object.assign(
  {},
  ...Object.entries(dictionaries).filter(([path]) => path.startsWith(`./i18n/${lang}/`)).map(([, d]) => d),
)

// t('Delete "{name}"?', { name }) -> translated text with {placeholders} filled in
export function t(text, params) {
  let out = table[text] ?? text
  if (params) out = out.replace(/\{(\w+)\}/g, (m, k) => (k in params ? params[k] : m))
  return out
}
