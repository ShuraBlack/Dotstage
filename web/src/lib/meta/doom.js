// UI metadata for the built-in "doom" mod (format: see the end of lib/meta.js)
import { Skull } from '@lucide/svelte'

export default {
  label: 'Doom', icon: Skull, page: 'Doom shareware in the browser, shown on the matrix',
  cat: 'Media & news',
  nodes: {
    doom_screen: { label: 'Doom game', icon: Skull, cat: 'Media', desc: 'Picture of the game running on the Doom page' },
  },
}
