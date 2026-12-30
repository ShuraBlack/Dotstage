// UI metadata for the built-in "gridmix" mod (format: see the end of lib/meta.js)
import { Leaf, Wind } from '@lucide/svelte'

export default {
  cat: 'Finance & energy',
  nodes: {
    power_landscape: { label: 'Power landscape', icon: Wind, cat: 'Time & data', desc: 'Wind turbines, sun and a power station move with the power mix' },
  },
  services: {
    gridmix: { label: 'Green power (grid mix)', icon: Leaf, desc: 'How green the German power is now, traffic light and greenest hour from Energy-Charts, no API key' },
  },
}
