// UI metadata for the built-in "spaceweather" mod (format: see the end of lib/meta.js)
import { Sparkles } from '@lucide/svelte'

export default {
  cat: 'Weather & environment',
  services: {
    spaceweather: { label: 'Aurora alert', icon: Sparkles, desc: 'Kp index from NOAA and whether northern lights are likely at your place, no API key' },
  },
  fields: {
    threshold: ['Threshold (Kp)', 'Content', 'Kp from which aurora is likely; empty = from your latitude (about 6 in northern Germany, 7 in the south)'],
  },
}
