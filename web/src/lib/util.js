// Small helpers several pages share.
import { t } from './i18n.js'

/** "Größe & Zeit" -> "groesse-zeit": a file-safe id for a name. */
export const slug = (s) =>
  s.toLowerCase().replace(/ä/g, 'ae').replace(/ö/g, 'oe').replace(/ü/g, 'ue').replace(/ß/g, 'ss')
    .replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 64)

/** File name without its extension, the name scenes use for images and fonts. */
export const stem = (file) => file.replace(/\.\w+$/, '')

/** {@attach focus} - autofocus does not fire inside a modal or a popover (it moves into <body> first). */
export const focus = (el) => { requestAnimationFrame(() => el.focus()) }

/** Ids of the built-in screens (= scenes.SCREENS), shown at their own occasions. */
export const SYSTEM_SCENES = ['boot', 'notification', 'update', 'wifi-setup', 'ip-address', 'idle']

/** Scrolled to the bottom, so new lines should keep it there. */
export const atEnd = (el) => el.scrollTop + el.clientHeight >= el.scrollHeight - 8

/** Offers data as a JSON file. */
export function downloadJson(name, data) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }))
  a.download = name
  a.click()
  URL.revokeObjectURL(a.href)
}

/** Operators of a condition, as Select options. */
export const OPS = [
  { value: 'set', label: t('is set') }, { value: 'unset', label: t('is not set') },
  { value: '==', label: '=' }, { value: '!=', label: '≠' }, { value: '>', label: '>' }, { value: '<', label: '<' },
]
