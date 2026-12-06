// UI metadata for the built-in "onthisday" mod (format: see the end of lib/meta.js)
import { History } from '@lucide/svelte'

export default {
  cat: 'Media & news',
  services: {
    onthisday: { label: 'On this day', icon: History, desc: "Historic events of today's date from Wikipedia, no API key" },
  },
}
