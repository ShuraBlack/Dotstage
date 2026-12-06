// UI metadata for the built-in "pegel" mod (format: see the end of lib/meta.js)
import { WavesHorizontal } from '@lucide/svelte'

export default {
  cat: 'Weather & environment',
  services: {
    pegel: { label: 'Water level', icon: WavesHorizontal, desc: 'Level, trend and 24-hour curve of a German river gauge from PEGELONLINE, no API key' },
  },
}
