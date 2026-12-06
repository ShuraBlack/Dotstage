// UI metadata for the built-in "f1" mod (format: see the end of lib/meta.js)
import { Flag } from '@lucide/svelte'

export default {
  cat: 'Media & news',
  services: {
    f1: { label: 'Formula 1', icon: Flag, desc: 'Next race with countdown, last podium and driver standings; no API key' },
  },
  fields: {
    top: ['Standings', 'Content', 'How many drivers the standings list holds'],
  },
}
