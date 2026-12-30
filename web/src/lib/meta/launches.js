// UI metadata for the built-in "launches" mod (format: see the end of lib/meta.js)
import { Rocket } from '@lucide/svelte'

export default {
  cat: 'Weather & environment',
  nodes: {
    launch_pad: { label: 'Launch pad', icon: Rocket, cat: 'Time & data', desc: 'The next rocket on its pad; it lifts off at T-0' },
  },
  services: {
    launches: { label: 'Rocket launches', icon: Rocket, desc: 'Next rocket launches worldwide with countdown, no API key' },
  },
  fields: {
    rocket_color: ['Rocket color', 'Appearance'],
    stripe_color: ['Stripe color', 'Appearance'],
    max_launches: ['Max. launches', 'Fetching'],
  },
}
