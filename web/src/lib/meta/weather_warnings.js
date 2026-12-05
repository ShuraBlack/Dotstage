// UI metadata for the built-in "weather_warnings" mod (format: see the end of lib/meta.js)
import { TriangleAlert } from '@lucide/svelte'

export default {
  cat: 'Weather & environment',
  services: {
    weather_warnings: { label: 'Weather warnings (DWD)', icon: TriangleAlert, desc: 'Official warnings of the German Weather Service for your place via Bright Sky; no API key' },
  },
}
