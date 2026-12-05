import { lang } from './i18n.js'

// Defaults for a new node/service, taken from its JSON schema. Language-aware types start in
// the browser's language.
export function defaultsFor(schema) {
  const out = {}
  for (const [key, prop] of Object.entries(schema.properties || {})) {
    // JSON copy: schemas live in $state, and structuredClone throws on its proxies (object defaults)
    if ('default' in prop) out[key] = JSON.parse(JSON.stringify(prop.default))
  }
  if ('lang' in (schema.properties || {})) out.lang = lang
  return out
}
