// Defaults for a new node/service, taken from its JSON schema.
export function defaultsFor(schema) {
  const out = {}
  for (const [key, prop] of Object.entries(schema.properties || {})) {
    if ('default' in prop) out[key] = structuredClone(prop.default)
  }
  return out
}
