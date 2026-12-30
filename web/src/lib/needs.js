// Which services a scene reads from: {id.key} placeholders, `service` fields (the element's default
// when the field is missing, as in templates) and list keys like "calendar._events".
const BUILTIN = new Set(['var', 'notify', 'pomodoro', 'global']) // data that does not come from a service
const PLACEHOLDER = /\{([A-Za-z0-9_-]+)\.[^{}]*\}/g
const TYPE_OF_ID = { waste: 'ical' } // template service IDs that differ from the service type

export function neededServices(scene, nodeSchemas = {}) {
  const ids = new Set()
  const walk = (v, key) => {
    if (typeof v === 'string') {
      for (const m of v.matchAll(PLACEHOLDER)) ids.add(m[1])
      if (key === 'service' && v) ids.add(v)
      else if (key === 'key' && /^[\w-]+\.[\w.]+$/.test(v)) ids.add(v.split('.')[0])
    } else if (Array.isArray(v)) {
      for (const x of v) walk(x)
    } else if (v && typeof v === 'object') {
      const def = nodeSchemas[v.type]?.properties?.service?.default
      if (typeof def === 'string' && def && v.service === undefined) ids.add(def)
      for (const [k, x] of Object.entries(v)) if (k !== 'i18n') walk(x, k)
    }
  }
  walk(scene)
  return [...ids].filter((id) => !BUILTIN.has(id)).sort()
}

/** Does the scene show this uploaded file? kind: images, videos or fonts; names may lack the extension. */
export function usesAsset(scene, kind, file) {
  const names = [file, file.replace(/\.\w+$/, '')]
  const walk = (v) => {
    if (Array.isArray(v)) return v.some(walk)
    if (!v || typeof v !== 'object') return false
    if (kind === 'images' && v.type === 'slideshow' && !v.assets?.length) return true // empty = every image
    return Object.entries(v).some(([k, x]) => {
      if (kind === 'fonts') { if (/font$/.test(k) && typeof x === 'string') return names.includes(x.split(':')[0]) } // "name:size"
      else if ((k === 'asset' || k === 'assets') && (v.type === 'video') === (kind === 'videos')) return [x].flat().some((n) => names.includes(n))
      return walk(x)
    })
  }
  return walk(scene)
}

/** Service type to create for a missing ID; '' = unknown, the type picker opens with the ID preset. */
export function typeForId(id, serviceTypes) {
  if (serviceTypes[id]) return id
  return serviceTypes[TYPE_OF_ID[id]] ? TYPE_OF_ID[id] : ''
}
