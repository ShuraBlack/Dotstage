// UI metadata for the built-in "iss" mod (format: see the end of lib/meta.js)
import { Satellite } from '@lucide/svelte'

export default {
  cat: 'Weather & environment',
  services: {
    iss: { label: 'ISS tracker', icon: Satellite, desc: 'Where the space station is, how far away and whether you might see it, no API key' },
  },
}
