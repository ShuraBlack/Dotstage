// UI metadata for the built-in "live" mod (format: see the end of lib/meta.js)
import { Cast } from '@lucide/svelte'

export default {
  label: 'Live', icon: Cast, page: 'Mirror, draw, visualizer and games on the matrix',
  cat: 'Media & news',
  nodes: {
    live_screen: { label: 'Live picture', icon: Cast, cat: 'Media', desc: 'Picture from a Live page: mirror, drawing or visualizer' },
  },
}
