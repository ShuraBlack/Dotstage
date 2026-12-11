// UI metadata for the built-in "gridmix" mod (format: see the end of lib/meta.js)
import { Leaf } from '@lucide/svelte'

export default {
  cat: 'Finance & energy',
  services: {
    gridmix: { label: 'Green power (grid mix)', icon: Leaf, desc: 'How green the German power is now, traffic light and greenest hour from Energy-Charts, no API key' },
  },
}
