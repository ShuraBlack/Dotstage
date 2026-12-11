// UI metadata for the built-in "launches" mod (format: see the end of lib/meta.js)
import { Rocket } from '@lucide/svelte'

export default {
  cat: 'Weather & environment',
  services: {
    launches: { label: 'Rocket launches', icon: Rocket, desc: 'Next rocket launches worldwide with countdown, no API key' },
  },
  fields: {
    max_launches: ['Max. launches', 'Fetching'],
  },
}
