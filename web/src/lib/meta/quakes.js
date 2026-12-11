// UI metadata for the built-in "quakes" mod (format: see the end of lib/meta.js)
import { Activity } from '@lucide/svelte'

export default {
  cat: 'Weather & environment',
  services: {
    quakes: { label: 'Earthquakes', icon: Activity, desc: 'Recent earthquakes from the USGS, worldwide or around your place, no API key' },
  },
  fields: {
    min_magnitude: ['Min. magnitude', 'Content', 'Smaller quakes are left out'],
    radius: ['Radius (km)', 'Location', 'Only quakes within this distance of the place; 0 = worldwide'],
    days: ['Days', 'Fetching', 'How far back to look'],
  },
}
