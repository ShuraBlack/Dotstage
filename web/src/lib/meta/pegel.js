// UI metadata for the built-in "pegel" mod (format: see the end of lib/meta.js)
import { Waves, WavesHorizontal } from '@lucide/svelte'

export default {
  cat: 'Weather & environment',
  nodes: {
    water_level: { label: 'Moving water', icon: Waves, cat: 'Time & data', desc: 'Waves as high as the water level within its last 24 hours' },
  },
  services: {
    pegel: { label: 'Water level', icon: WavesHorizontal, desc: 'Level, trend and 24-hour curve of a German river gauge from PEGELONLINE, no API key' },
  },
  fields: {
    water_color: ['Water color', 'Appearance'],
    mark_color: ['Color of the 24 h marks', 'Appearance'],
  },
}
