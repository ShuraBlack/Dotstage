// UI metadata for the built-in "nowcast" mod (format: see the end of lib/meta.js)
import { CloudRain } from '@lucide/svelte'

export default {
  cat: 'Weather & environment',
  services: {
    nowcast: { label: 'Rain in the next 2 hours', icon: CloudRain, desc: 'When rain starts or stops, in 15-minute steps from open-meteo.com, no API key' },
  },
}
