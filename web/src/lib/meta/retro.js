// UI metadata for the built-in "retro" mod (format: see the end of lib/meta.js)
import { Gamepad2 } from '@lucide/svelte'

export default {
  label: 'Retro games', icon: Gamepad2, page: 'NES, Game Boy and GBA in the browser, shown on the matrix',
  cat: 'Media & news',
  nodes: {
    retro_screen: { label: 'Retro game', icon: Gamepad2, cat: 'Media', desc: 'Picture of the game running on the Retro page' },
  },
}
